# Handoff: Xiaomi 15 Ultra (`xuanyuan`) AirDrop port

Last updated 2026-12-06. Read this first in a new chat. Owner: `shivamkadbhane`.

## Goal and status

Native AirDrop (AWDL, `owly`) on a Xiaomi 15 Ultra, ported from the Xiaomi 15 (`dada`) fork, built from source.

**Working on the phone:** iPhone ↔ Xiaomi photos both ways, videos, **Live Photos iPhone → Xiaomi** (arrive as Motion Photos), **Fast mode** (verified ≈620–635 KB/s), the notification name and the credits. Xiaomi → iPhone Live Photo not yet tested.

**Installed now:** `xuanyuan-airdrop-v2.0.0.zip` (SHA-256 `209b379b…`), CI-packaged from fork commit `dc72528` ([run 47619037306](https://github.com/shivamkadbhane/qualcomm-airdrop/actions/runs/47619037306)). The user was told on 2026-12-06 to reflash it over the exp80 test build; confirm it with `su -c "dmesg | grep 'AWDL: monitor width'"` (no output = v2.0.0 driver). The CI now builds the flashable zip itself, so the hand-packaging section below is historical. Repo `main` = `e8cb342`; build inputs identical to `dc72528`.

## START HERE: next step (decided 2026-12-06)

**Stage B closed as negative (2026-12-06); device on v2.0.0. 2026-12-07 capture: the iPhone sends ADDBA every ~1 s and nothing answers. ADDBA responder tested 2026-12-07: slower (retries 2.7 % → 32 %). Speed work closed; Fast ~600 kB/s is the ceiling. Device on the `addba` build with the switch off (same as v2.0.0).** Branch `stage-b` (`24667c1`, main untouched), [run 47636280149](https://github.com/shivamkadbhane/qualcomm-airdrop/actions/runs/47636280149), zip `xuanyuan-airdrop.zip` SHA-256 `add74c9d6575cd4bff3126c1fc564365e1acaacbdb17ba2b9e3eb184eec2989b`, AWDL `.ko` `9b4d1eb4…`, both ABI checks PASS. module.prop version `2.0.0-stageb-…`. Baseline `.ko` and owly are byte-identical to v2.0.0; the APK hash changes on every build (not reproducible, same source).
- Design (found by printing the pinned CLO source from a runner, since Claude's workspace can't reach CLO): ADDBA is **host-driven** on this driver (`lim_process_addba_req` → `cdp_addba_requestprocess` → `lim_send_addba_response_frame`), so a bare firmware peer can't show A-MPDUs. The knob therefore uses the NDP path `lim_add_ndi_peer_converged(vdev, mac)` (LIM dph entry `STA_ENTRY_NDI_PEER` → `wma_add_sta_ndi_mode` → firmware + DP peer), and LIM's ADDBA handling (which supports NDI peers) answers the iPhone. The ADDBA response TA is rewritten from the NDI MAC to the AWDL MAC. Code: `scripts/build/stage_b_fw_peer.py` (anchored edits, hooked in `build_dada_ko.sh`).
- Knob: `parameters/awdl_fw_peer` — write the iPhone AWDL MAC (from `/data/local/tmp/awdl/peers.txt`) to add, `0` to delete (AWDL off deletes too); read for `dp=` presence and `rx_ampdu` / `rx_non_ampdu` counters. dmesg tag `AWDLPEER:` at WMA mgmt RX (BA action on NDI), LIM ADDBA req, `addba_requestprocess` status, and the response TA rewrite.
- Reading the result: `fw/dp peer present` + no Wi-Fi firmware restart = check 1 pass. `LIM ADDBA req` + status 0 + `ADDBA rsp TA` lines, then `rx_ampdu` > 0 = check 2 pass. No `WMA mgmt rx BA` line at all = the ADDBA never reached the host on the NDI (or the iPhone sent none) — that's the expected weak point (AWDL BSSID vs NDI session lookup). Stop after one more cycle if negative.
- Scratch branch `stage-b-probe` held the source-probe workflow only.
- **Phone result 1 (2026-12-06 18:50):** zip verified against the run log and flashed. `awdl_fw_peer=4a:59:b4:0c:0d:cc` → `lim_add_ndi_peer status=0`, `fw/dp peer present after 100 ms`, ndi_vdev 3, no firmware crash: **check 1 passes**. With the peer present the iPhone stuck at "Waiting" (owly never saw the Ask). No `WMA mgmt rx BA` / `LIM ADDBA` lines, and the peer's DP counters stayed at `rx_rcvd=0`: the iPhone's frames go neither to owly nor to the host data path. The iPhone never gets past the Ask, so it never starts bulk data and never sends ADDBA, so **check 2 had nothing to measure**. After `echo 0`, receiving worked again. Next (no build): add the peer mid-transfer, read dmesg after ~30 s, then remove it.
- **Phone result 2 (18:53), Stage B closed as negative:** peer added during an active transfer, 30 s: still no `WMA mgmt rx BA` / `LIM ADDBA` lines and `rx_rcvd=0`. Per the one-or-two-cycles rule, stopped here. Told the user to flash `xuanyuan-airdrop-v2.0.0.zip` back (verified `209b379b…` in `D:\AirDropPort`). Unresolved (don't chase unless the user asks): whether the iPhone ever sends ADDBA to us at all, even without the peer. Only a monitor capture of BA action frames (category 3) on `awdlmon0` during a normal transfer would tell. If it never does, the blocker is owly's HT capability advertisement (`docs/NOTES.md` §1 item 4), not the driver. Branch `stage-b` is kept for reference; `main` never had it.
- **Capture result (2026-12-07 14:40, v2.0.0, tcpdump from Termux root-repo on awdlmon0, 90 s, `-s 128`, no filter: libpcap rejected `type mgt subtype action`):** 3310 AWDL action frames (cat 127) and 103 Block-Ack frames (cat 3). Of those, ~100 are **ADDBA Requests from the iPhone** (SA `fe:0e:37:c1:aa:51`, its rotated AWDL MAC) to our AWDL MAC `02:17:f2:60:00:02`, BSSID `00:25:00:ff:94:73`, at 12 Mb/s, about one per 1.05 s for the whole capture. Nothing answers them. One DELBA came from an unrelated network. So the iPhone *does* want Block-Ack, and the "owly advertises no HT caps" theory (NOTES §1.4) is ruled out. The blocker is that nobody answers ADDBA, plus (unknown) whether our hardware will send BlockAcks for the filtered address. In Stage B these requests never reached WMA on the NDI vdev, so the firmware routes them elsewhere (the monitor). Proposed next (awaiting user go): a default-off owly flag that injects an ADDBA Response via awdlmon0 (userspace only, no driver change), then capture again for A-MPDUs / BAR / DELBA and measure speed.
- **ADDBA-responder build (2026-12-07, user said go):** owly already had the responder (`owly_awdl::Config::accept_addba`, test `block_ack_sessions_are_accepted_only_when_asked_to`), but `owly standalone` never set it. Patch `0010-owly-standalone-accept-addba.patch` adds `--accept-addba`, and airdropctl adds `set-config --accept-addba 0|1` (`ACCEPT_ADDBA` in config.env, default 0; set-config restarts owly). Checked locally with cargo check plus all 56 owly-awdl tests. Branch `addba` (`2ed2256`), [run 47766476060](https://github.com/shivamkadbhane/qualcomm-airdrop/actions/runs/47766476060), both ABI PASS. Zip `d4c103dfd714b0b7af81422412677a9d58b114287a22011d44bd299e5e2f046f`, owly `7b019e06…`. Both `.ko` are byte-identical to the installed v2.0.0 (AWDL `63ee35f9…`, baseline `76a1674e…`; note run 47627275129 was exp80, not v2.0.0). Version `2.0.0-addba-…`. Next: the user downloads it to `D:\AirDropPort`, Claude verifies, then: flash → set-config 1 → capture + timed 99 MB transfer → count ADDBA rsp / BAR (fc 0x84) / DELBA.
- **ADDBA-responder result (2026-12-07 18:20–18:27), speed work closed:** zip verified and flashed. (The `ps | grep -c "[a]ccept-addba"` check was flawed: it also matches airdropctl's receive-FIFO holder subshell, line 682, which keeps the set-config argv. Check with `ps -ef | grep "[o]wly standalone" | grep -c accept-addba` instead. The responder's effect is shown by the capture itself: ADDBA requests 99 → 0.) 90 s capture `ba2.pcap` + a 99,317,149-byte .MOV: **266.6 s ≈ 372 kB/s** (≈395 kB/s allowing 15 s for setup), against ~600 kB/s / ~166 s normally. **Zero** Block-Ack action frames in the capture: owly accepted the session before capture start, so the iPhone stopped asking. iPhone data frames with the Retry bit: **2.7 %** (3720/138035) without the responder, **32.4 %** (29941/92275) with it. Caveat: the counts are tcpdump output lines and exceed the packet totals, so they're not packet counts; the ratio is the signal. Conclusion: our hardware doesn't send BlockAcks for the filtered AWDL MAC, so the iPhone's A-MPDUs go unconfirmed and are resent. Also: this monitor records no control frames (BAR=0 in both captures), and `rsp`=0 is expected since the monitor doesn't see our own TX. Combined with Stage B (an NDI peer swallows the iPhone's frames), there's no userspace or simple driver route to A-MPDU RX: **Fast mode ~600 kB/s is the ceiling for this design.** Same-day baseline with the responder off (airdropd.log: request 18:31:42 → done 18:33:34, so the time includes the user's tap on Accept): ≤112 s, **≥887 kB/s**, versus 262 s / 379 kB/s with it on (preparing 18:21:20 → done 18:25:42). Off is ≥2.3× faster. airdropd.log timestamps are the easy way to time transfers. The user was told to set `--accept-addba 0`; keeping the addba build installed is fine, since with the switch off it equals v2.0.0 (same drivers). Branch `addba` kept; `main` doesn't have it.


**Stage B feasibility test (speed).** User confirmed go and v2.0.0 flashed (2026-12-06); built, see above.
- Why: ~600 KB/s ceiling. AWDL data arrives on the monitor vdev and is bridged in userspace, so firmware never forms a Block-Ack session with the iPhone and the iPhone sends single MPDUs (`docs/NOTES.md` §1).
- Test (one or two build cycles, then stop if negative): add a minimal runtime knob (module param or sysfs, like `awdl_freq`) that creates a firmware peer for the iPhone's AWDL MAC on the existing NDI vdev `awdlndi0` (created in patch 0001 via `hdd_awdl_ndi_create`; bridge in `wma_awdl_bridge_start`, RX filter `wma_awdl_rx_filter_arm`). Check two things only: (1) firmware accepts the peer without an assert; (2) the iPhone forms a BA session and sends A-MPDUs (driver/firmware RX stats: ADDBA, A-MPDU counters). Keep the knob default-off and log every step to dmesg.
- Expected odds given to the user (guesses): firmware accepts ≈50–60 %; A-MPDUs flow ≈25 % overall. Payoff if yes: several MB/s (≈3–10×); double-digit MB/s not reachable. Build-out after a yes is large (data path off monitor, owly receive changes, several cycles).
- Risk told to the user: same no-brick guarantees (RAM-only, no partition writes, no load at boot, boot-loop guard, KernelSU safe mode). Realistic bad outcomes: Wi-Fi firmware crash/restart, occasional kernel-panic reboot, transfers failing during the test (owly may lose the frames once firmware owns the peer — expected, informative).
- **Not recommended:** the `policy_mgr` rewrite for Wi-Fi drops (higher in-use disruption, ≈30–40 % odds, no speed gain). Fast mode is the accepted workaround for drops.

Other offered items, not confirmed by the user: drop ch 44 from the app's channel picker; Fast mode check that mobile data actually has signal; Xiaomi → iPhone Live Photo test; check the progress ring moves during a transfer; official Quick Share/AirDrop interop check (module off, update Play services) since HyperOS 3 support may arrive.

## Device facts (from the phone, verified)

| Item | Value |
|---|---|
| Device / ROM | `xuanyuan`, global EEA `OS4.0.8.0.XOAEUXM`, Android 17 system on Android 15 vendor |
| Kernel | `6.6.118-android15-8-g0908354dac1b-ab16143355-4k` |
| Root | KernelSU Next (NoMount metamodule) |
| Stock Wi-Fi driver | `/vendor_dlkm/lib/modules/qca_cld3_peach_v2.ko`, host version `5.2.1.119O`, SHA-256 `d0772e452a880c22586c26684b9e14cda44f4b2acf2c35990bef06d4da252105` |
| Xiaomi `hwid` | `project=4` (platform), `hwid_value=0x190000` → country `1` (not CN) |

The stock driver's 584 imports match the Xiaomi 15 driver's, CRCs included, so the `dada` build ABI-matches this phone. The ABI is saved in `stock-artifacts/xuanyuan/stock_ko_abi.json`.

## Repo and build

- Fork chain: `Th0rgal/qualcomm-airdrop` (Razr 60 Ultra) → `DarkXonline/qualcomm-airdrop` (Xiaomi 15) → `shivamkadbhane/qualcomm-airdrop` (this).
- Build: `.github/workflows/main.yml`, manual (`workflow_dispatch`), about 21–27 min. It builds the baseline and AWDL drivers, ABI-checks them against the Xiaomi 15 **and** the 15 Ultra stock driver, then builds `owly` and the app, and uploads the `airdrop-build` artifact with `SHA256SUMS.txt`.
- **Claude's cloud workspace and the laptop VM can't reach** `git.codelinaro.org`, `android.googlesource.com` or the Actions artifact host. The flow is:
  1. The user downloads the artifact into `D:\AirDropPort` on the laptop (connected folder).
  2. Claude stages it and checks every file against the hashes printed in the run log.
  3. Claude packages the module zip.
- A googlesource download occasionally truncates (seen once). Rerunning the failed job fixed it.

### Fork commits (2026-12-06)

| Commit | What |
|---|---|
| `7cb1b33` | Workflow; xuanyuan stock ABI JSON; `build_owly.sh` pins omdrop-owl to `9d4b0fe` (Release 0.5.0) and applies 0007 (originally skipped) |
| `93154d3` | `patches/0008-owly-live-photo-capabilities-on-0007.patch`: original 0008 conflicted with 0006/0007; rebased, two conflict hunks take 0008's side |
| `9c8a8db` | AWDL driver: `enable_edca_params` forced to `false` (see EDCA below) |
| `a784bbb` | `magisk-module/bin/region_check.sh`: read-only region/band snapshot |
| `424d114` | `patches/0009-owly-live-photo-receive-advertisement.patch`: Live Photo advertisement missing from the published 0008 |
| `d60a818` | Credits (`shivamkadbhane`, crediting Th0rgal and DarkXonline), in-repo `magisk-module/` for xuanyuan, CI packages the flashable zip, README rewrite |
| `e297957` | App notification uses the configured device name |
| `dc72528` | Fast mode (v2.0.0) |
| `8ec0d2a` / `5564c43` | 80 MHz SCC experiment and its revert |

### Module packaging (historical — now in the repo and CI since `d60a818`)

The zip is assembled by hand from the **v1.9.0 Xiaomi 15 release zip**:
1. In `customize.sh` and `bin/airdropctl`: change the device check `dada` → `xuanyuan`, and the expected stock hash `592a1169…` → `d0772e45…`.
2. Replace `qca_cld3_peach_v2-awdl.ko`, `bin/owly` and `xiaomi15-airdrop.apk` with the CI outputs.
3. Add `bin/region_check.sh`.
4. Update `module.prop` name/version.
5. Regenerate `SHA256SUMS.txt` in the original file order, plus `bin/region_check.sh`.

The v1.9.0 scripts are byte-identical to repo commit `d674f67` `magisk-module/`. The repo's `magisk-module/` still has the `dada` checks. The installer banner text in `customize.sh` still says Xiaomi 15 / OS3.0.307.0, and the author is Th0rgal.

## Findings that matter

- **EDCA:** the vendor ini sets `gEnableEdcaParams=1` (China-only: ECW 2/3, so CW 3–7, AIFS 2 for all ACs). The stock driver clears it on non-CN builds (`get_hw_country_version() != 0`). The CLO build lacked that, so it's patched in `build_dada_ko.sh`. Disassembly confirms `strb wzr, [x20,#0x3d0]`.
- **6 GHz:** the stock driver restricts to 2.4 + 5 GHz only when `get_hw_version_platform() == 3`. This phone is 4, so nothing is needed. `region_check.sh` stock vs AWDL diff: country and band identical.
- **`p2phc`** (Xiaomi P2P header compression, netfilter hooks) is absent from the CLO build. No regulatory effect.
- **Live Photos:** iOS sends `.pvt` bundles only if the receiver advertises mDNS flags `0x3f9`, `ReceiverModelName iPhone16,1` and Apple `ReceiverMediaCapabilities` JSON. These were in the author's prebuilt owly but not in any patch; 0009 copies them byte-for-byte.
- **Tests:** `cargo test -p owly-airdrop` passes 84 + 5. The loopback tests need unprivileged user namespaces, unavailable in Claude's sandbox.

## Wi-Fi concurrency (root cause of most field issues)

The driver logs `policy_mgr_update_connection_info: can't find vdev_id 3 in pm_conc_connection_list` on every AWDL start. The AWDL monitor vdev isn't registered with the concurrency manager, so no DBS split happens, and STA and AWDL fight over one radio when their channels differ.

Measured on the phone (iPhone on 5 GHz home Wi-Fi):

| Xiaomi Wi-Fi | AWDL ch | Result |
|---|---|---|
| 5 GHz ch 149 (80 MHz) | 44 / 149 | Android drops and reconnects Wi-Fi within 15–35 s |
| 5 GHz ch 149 | 6 | Wi-Fi stable; ≈150–160 KB/s; visibility intermittent |
| disconnected | 6 | ≈100 KB/s |
| **disconnected** | **149** | **≈640 KB/s**, visible — best |
| 2.4 GHz (ch 8) | 149 | New Wi-Fi connections can't finish the WPA handshake (no `EAPOL-1` until AWDL stops); phone invisible |

Router: Huawei HG8145V5 (Time). It had "HUAWEI WIFI 2G" also as SSID index 2 on the 5 GHz radio. That was disabled for a test, then **restored**. AWDL channel was **149** at last check; the user may have switched back to 6.

## Results after v2.0.0 (2026-12-06, measured on the phone)

- **Only ch 149 is reliable and fast**, whether the iPhone's Wi-Fi is on 2.4 or 5 GHz (the user tried all combinations). Fast mode: 2 min 36–40 s for the 99 MB test video.
- **ch 44:** the Xiaomi sees the iPhone, but the iPhone never sees the Xiaomi (iPhones here rarely listen on 44). Proposed: drop 44 from the app's channel picker.
- **ch 6:** visibility is intermittent even with the Xiaomi's Wi-Fi off; it sometimes works at 100–160 KB/s.
- **"Incorrect Wi-Fi password" notifications** with AWDL on ch 149 and the STA on 5 GHz ch 149 (80 MHz, centre 5775) are false alarms. The router's EAPOL-1 is missed while the radio serves AWDL (20 MHz), and Android reports a handshake timeout as a wrong password.

## Next step: decision and analysis (2026-12-06)

The user asked for the owly "follow the iPhone's channel schedule" change. Claude recommended **against doing it first**:
- Runtime channel change is `awdl_freq` → `wlan_hdd_set_mon_chan`, a full monitor vdev restart via WMI. Its latency isn't measured, but it's likely ≫ the 16 TU AWDL slot, so only a slow rotation is feasible. That would give small discovery gains, no speed gain, and doesn't fix Wi-Fi coexistence.
- **Recommended instead: the "80 MHz SCC" driver experiment.** When AWDL's frequency matches the STA's primary channel, start the monitor vdev with the STA's bandwidth and centre (e.g. 149 / 80 MHz / centre 5775) instead of the hard-coded `CH_WIDTH_20MHZ` (patch 0001, `hdd_awdl_on_mon_start` and `hdd_awdl_freq_set`). Goal: ch 149 AWDL with 5 GHz Wi-Fi staying connected. Pass: the STA stays associated through a 99 MB transfer with no EAPOL failures. Risk: kernel crash → reboot to stock; nothing persistent.
- Speed beyond ~1 MB/s needs the NDI/firmware data path (Block-Ack/A-MPDU). Double-digit MB/s is not reachable with this design.

## 80 MHz SCC experiment: result (2026-12-06), reverted

Patch `patches/xuanyuan/0003-awdl-match-sta-width.patch` (commit 8ec0d2a, build run 47627275129, zip `xuanyuan-airdrop-v2.1.0-exp80.zip`), reverted after testing.
- The mechanism worked: with the STA associated on 5745 (router HG8145V5, VHT 80 MHz, max Tx 866 Mbps), dmesg showed `AWDL: monitor width 2 on freq=5745`.
- **Wi-Fi still dropped at 80 MHz.** The STA was stuck at `ASSOCIATED` (EAPOL handshake failing, the "incorrect password" alert) and then went `DISCONNECTED`. With AWDL idle at 20 MHz, the STA stayed `COMPLETED` for 30 s. So the drops follow AWDL activity, not the width mismatch.
- Speed unchanged: the 99 MB video (size to be confirmed) took 2:45 (≈600 KB/s), the same as Fast mode.
- Likely cause (unverified): `policy_mgr` doesn't know the monitor vdev, so firmware time-slices STA and AWDL even on an identical channel, and AWDL traffic starves the STA's EAPOL. The fix is item 5 below (register AWDL with `policy_mgr`).
- Gotcha: `awdl_freq` must be re-written after the STA associates for the width check to see it; the kill switch `awdl_match_sta_width=N` persists until reboot.

## Open items (user's priority order)

1. ~~**Credits.**~~ Done in `d60a818`. Was: Module author `shivamkadbhane`, crediting Th0rgal (Razr / upstream) and DarkXonline (Xiaomi 15). Fix `module.prop`, the `customize.sh` banner (device and target text), and **rewrite `README.md` for the 15 Ultra fork** (device table, build-from-source flow, findings above, known limitations, credits). Move the module edits into the repo's `magisk-module/`.
2. ~~**Notification shows the old name**~~ Fixed in `e297957` (it was hard-coded in `AirDropWakeService`). Was: ("Xiaomi 15") after renaming to "Xiaomi 15 Ultra" in the app. `airdropctl status` shows the new name, so it's app-side.
3. **About 30 s "lag": not a bug.** Measured 2.58 MB in 30 s and 3.45 MB in 27 s, which is channel-6 throughput; owly writes `done` at the last byte, and airdropd polls every 0.25 s. iOS shows "Sent" once its socket buffer has taken the data. Still open: check whether the Xiaomi progress ring moves during a transfer. Original note: `airdropd.log`: "receive preparing" → "receive done" is ~30 s even for small JPEGs, while the iPhone shows "sent" much sooner. Trace in owly (0007 progress / post-upload wait) and `airdropd`.
4. **Fast mode: implemented** (`airdropctl` `--fast-mode`, `service.sh` boot restore, app switch and note). Roaming = any `true` in `getprop gsm.operator.isroaming`. The phone test proved AWDL keeps working with Wi-Fi switched off. `cmd wifi` writing to a file fails with `Failed transaction`; pipe it through `grep` or `cat` instead. User spec: while AirDrop is on, **check whether roaming is on**. If roaming, don't switch, or ask first. Otherwise, **disconnect Wi-Fi, make sure mobile data is on, and use AWDL ch 149**; restore Wi-Fi and the previous channel when AirDrop turns off.
5. Later, a big job: register the AWDL vdev with `policy_mgr` / DBS (not recommended, see START HERE). Matching the STA width on 149 was tried and did not help (see the experiment result above). Speed roadmap per `docs/NOTES.md` (capability advertisement, follow peer channel schedule, NDI data path).

## Working rules with this user

- Direct, decisive answers; one next step at a time; give complete steps when asked; don't pile on tests.
- Never claim something ran or works without evidence; verify artifacts against the build-log hashes before packaging.
- The driver is RAM-only (reboot restores stock), and nothing is written to partitions. Keep OTA updates paused; after any OTA, recheck the stock driver hash and ABI.
- Backup **done and verified** (2026-12-06): `D:\backup_pre_airdrop.zip` on the laptop has persist, modemst1/2, fsg, fsc, `WifiConfigStore.xml`, `SHA256SUMS.txt`, `dada_collect.tar.gz` (boot/init_boot/vendor_boot images) and the `mca_hwid` files. Never upload these.
