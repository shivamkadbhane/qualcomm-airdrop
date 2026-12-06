#!/usr/bin/env python3
"""Stage B feasibility (speed): firmware NDI peer for the iPhone's AWDL MAC.

Runtime knob /sys/module/qca_cld3_peach_v2/parameters/awdl_fw_peer (default: none):
  echo <iphone-awdl-mac> > awdl_fw_peer   add the peer on awdlndi0 via the NDP path
                                          (LIM dph entry -> WMA -> firmware + DP peer)
  echo 0 > awdl_fw_peer                   delete it (AWDL off deletes it too)
  cat awdl_fw_peer                        peer, DP present, RX A-MPDU / non-A-MPDU counters
The driver's own LIM ADDBA handling then answers the iPhone; its ADDBA response
TA is rewritten to the AWDL MAC. Every step logs "AWDLPEER:" to dmesg.

Applied after patches 0001/0002. Usage: stage_b_fw_peer.py <qcacld-3.0 dir>
"""
import re
import sys

root = sys.argv[1]


def edit(rel, pattern, repl):
    path = f"{root}/{rel}"
    src = open(path).read()
    out, n = re.subn(pattern, repl, src, flags=re.M)
    assert n == 1, f"{rel}: anchor matched {n} times: {pattern!r}"
    open(path, "w").write(out)


HOOK_PROTO = "bool hdd_awdl_fw_peer_addba_ta(uint8_t vdev_id, uint8_t *ta);\n"

# 1. Prototype next to the other cross-TU AWDL hooks (file created by 0001).
edit("core/hdd/inc/wlan_awdl_api.h",
     r"(uint32_t hdd_awdl_get_ndi_freq\(void\);\n)",
     r"\1" + HOOK_PROTO.replace("\\", "\\\\"))

# 2. The knob, in the AWDL controller (file created by 0001), before teardown.
KNOB = r'''
/* Stage B feasibility (default off): firmware NDI peer for the iPhone's AWDL MAC. */
#include <linux/delay.h>
#include "cdp_txrx_peer_ops.h"
#include "cdp_txrx_host_stats.h"

QDF_STATUS lim_add_ndi_peer_converged(uint32_t vdev_id,
				      struct qdf_mac_addr peer_mac_addr);
void lim_ndp_delete_peers_by_addr_converged(uint8_t vdev_id,
					    struct qdf_mac_addr peer_ndi_mac_addr);

static struct qdf_mac_addr hdd_awdl_fw_peer_mac;
static int hdd_awdl_fw_peer_vdev = -1;

bool hdd_awdl_fw_peer_addba_ta(uint8_t vdev_id, uint8_t *ta)
{
	if (READ_ONCE(hdd_awdl_fw_peer_vdev) != (int)vdev_id)
		return false;
	pr_info("AWDLPEER: ADDBA rsp TA %pM -> %pM\n", ta, hdd_awdl_mac_addr);
	memcpy(ta, hdd_awdl_mac_addr, ETH_ALEN);
	return true;
}

/* Caller holds hdd_awdl_lock. Deletion is asynchronous (LIM -> WMA). */
static bool hdd_awdl_fw_peer_del_locked(void)
{
	int vdev = hdd_awdl_fw_peer_vdev;

	if (vdev < 0)
		return false;
	WRITE_ONCE(hdd_awdl_fw_peer_vdev, -1);
	pr_info("AWDLPEER: delete %pM vdev=%d\n", hdd_awdl_fw_peer_mac.bytes, vdev);
	lim_ndp_delete_peers_by_addr_converged((uint8_t)vdev, hdd_awdl_fw_peer_mac);
	return true;
}

static int hdd_awdl_fw_peer_set(const char *val, const struct kernel_param *kp)
{
	void *soc = cds_get_context(QDF_MODULE_ID_SOC);
	struct qdf_mac_addr mac;
	char tmp[32];
	QDF_STATUS st;
	int vdev, ms = 0;
	bool present = false;

	(void)kp;
	strscpy(tmp, val, sizeof(tmp));
	mutex_lock(&hdd_awdl_lock);
	if (hdd_awdl_fw_peer_del_locked())
		msleep(300);
	if (!mac_pton(strim(tmp), mac.bytes)) { /* "0" = off */
		mutex_unlock(&hdd_awdl_lock);
		return 0;
	}
	if (!is_valid_ether_addr(mac.bytes) || !hdd_awdl_ndi_adapter || !soc) {
		mutex_unlock(&hdd_awdl_lock);
		pr_err("AWDLPEER: need a unicast MAC and AWDL enabled\n");
		return -EINVAL;
	}
	vdev = hdd_awdl_ndi_adapter->deflink->vdev_id;
	pr_info("AWDLPEER: add %pM on ndi_vdev=%d\n", mac.bytes, vdev);
	/* ponytail: called from sysfs context, not the scheduler thread NAN uses;
	 * fine for a one-shot test knob, post via scheduler if this ships. */
	st = lim_add_ndi_peer_converged(vdev, mac);
	pr_info("AWDLPEER: lim_add_ndi_peer status=%d\n", st);
	if (QDF_IS_STATUS_ERROR(st)) {
		mutex_unlock(&hdd_awdl_lock);
		return -EIO;
	}
	hdd_awdl_fw_peer_mac = mac;
	WRITE_ONCE(hdd_awdl_fw_peer_vdev, vdev);
	while (ms < 2000 && !present) {
		msleep(100);
		ms += 100;
		present = cdp_find_peer_exist_on_vdev(soc, vdev, mac.bytes);
	}
	pr_info("AWDLPEER: fw/dp peer %s after %d ms\n",
		present ? "present" : "MISSING", ms);
	mutex_unlock(&hdd_awdl_lock);
	return 0;
}

static int hdd_awdl_fw_peer_get(char *buf, const struct kernel_param *kp)
{
	void *soc = cds_get_context(QDF_MODULE_ID_SOC);
	struct cdp_peer_stats *st;
	struct qdf_mac_addr mac = hdd_awdl_fw_peer_mac;
	int vdev = READ_ONCE(hdd_awdl_fw_peer_vdev), n;
	bool present;

	(void)kp;
	if (vdev < 0 || !soc)
		return scnprintf(buf, 32, "none\n");
	present = cdp_find_peer_exist_on_vdev(soc, vdev, mac.bytes);
	st = kzalloc(sizeof(*st), GFP_KERNEL);
	if (!st)
		return -ENOMEM;
	if (present)
		cdp_host_get_peer_stats(soc, vdev, mac.bytes, st);
	n = scnprintf(buf, 256,
		      "peer=%pM vdev=%d dp=%u rx_rcvd=%llu rx_to_stack=%llu rx_ampdu=%llu rx_non_ampdu=%llu\n",
		      mac.bytes, vdev, present,
		      (unsigned long long)st->rx.rcvd.num,
		      (unsigned long long)st->rx.to_stack.num,
		      (unsigned long long)st->rx.ampdu_cnt,
		      (unsigned long long)st->rx.non_ampdu_cnt);
	kfree(st);
	return n;
}
static const struct kernel_param_ops hdd_awdl_fw_peer_ops = {
	.set = hdd_awdl_fw_peer_set, .get = hdd_awdl_fw_peer_get,
};
module_param_cb(awdl_fw_peer, &hdd_awdl_fw_peer_ops, NULL, 0644);
MODULE_PARM_DESC(awdl_fw_peer, "Stage B test: firmware NDI peer MAC on awdlndi0 (0 = off)");

'''
edit("core/hdd/src/wlan_hdd_awdl.h",
     r"^(static int hdd_awdl_teardown_locked\(struct hdd_context \*hdd_ctx\)\n)",
     KNOB.replace("\\", "\\\\") + r"\1")
edit("core/hdd/src/wlan_hdd_awdl.h",
     r"(\n)(\thdd_awdl_restore_other_bss_flags\(hdd_ctx\);\n\n\tif \(ndi\) \{)",
     r"\1\tif (hdd_awdl_fw_peer_del_locked())\n\t\tmsleep(300);\n\2")

# 3. ADDBA response leaves from the AWDL MAC (the address the iPhone talks to).
F = "core/mac/src/pe/lim/lim_send_management_frames.c"
edit(F, r"^(QDF_STATUS lim_send_addba_response_frame\(struct mac_context \*mac_ctx,)",
     HOOK_PROTO + r"\1")
edit(F, r"^(\tlim_update_addba_resp_mlo_params\(session, peer_mac, self_mac, &action\);\n)",
     r"\1\thdd_awdl_fw_peer_addba_ta(vdev_id, self_mac);\n")

# 4. Logs: did the iPhone's ADDBA reach WMA / LIM on the NDI, and did DP accept it?
F = "core/mac/src/pe/lim/lim_process_action_frame.c"
edit(F, r"^(\tQDF_TRACE_HEX_DUMP_DEBUG_RL\(QDF_MODULE_ID_PE, body_ptr, frame_len\);\n)(\n\taddba_req = qdf_mem_malloc)",
     r'\1\tif (session->bssType == eSIR_NDI_MODE)\n'
     r'\t\tpr_info_ratelimited("AWDLPEER: LIM ADDBA req vdev=%u sa=%pM da=%pM\\n",\n'
     r'\t\t\t\t    session->vdev_id, mac_hdr->sa, mac_hdr->da);\n\2')
edit(F, r"^(\tif \(QDF_STATUS_SUCCESS == qdf_status\) \{\n\t\tqdf_status = lim_send_addba_response_frame\()",
     r'\tif (session->bssType == eSIR_NDI_MODE)\n'
     r'\t\tpr_info_ratelimited("AWDLPEER: addba_requestprocess tid=%u buf=%u status=%d\\n",\n'
     r'\t\t\t\t    addba_req->addba_param_set.tid, buff_size, qdf_status);\n\1')

edit("core/wma/src/wma_mgmt.c",
     r"^(\tiface = &\(wma_handle->interfaces\[vdev_id\]\);\n)(\tif \(\(iface->type != WMI_VDEV_TYPE_NDI &&\n)",
     r'\1\tif (iface->type == WMI_VDEV_TYPE_NDI && qdf_nbuf_len(buf) > 25 &&\n'
     r'\t    (hdr->i_fc[0] & 0xfc) == 0xd0 && ((uint8_t *)hdr)[24] == 3)\n'
     r'\t\tpr_info_ratelimited("AWDLPEER: WMA mgmt rx BA action=%u vdev=%u ta=%pM ra=%pM\\n",\n'
     r'\t\t\t\t    ((uint8_t *)hdr)[25], vdev_id, hdr->i_addr2, hdr->i_addr1);\n\2')

print("Stage B fw-peer knob applied")
