# qualcomm-airdrop: Xiaomi 15 Ultra (`xuanyuan`) port

**Native Apple AirDrop (AWDL) on a rooted Xiaomi 15 Ultra.** Stock Wi-Fi firmware, no `/boot` or `/vendor` changes, and the patched Wi-Fi driver lives in RAM only: a reboot always restores stock Wi-Fi.

Port by [`shivamkadbhane`](https://github.com/shivamkadbhane), built on [`DarkXonline/qualcomm-airdrop`](https://github.com/DarkXonline/qualcomm-airdrop) (Xiaomi 15 `dada` port), which builds on [`Th0rgal/qualcomm-airdrop`](https://github.com/Th0rgal/qualcomm-airdrop) (the original Motorola Razr 60 Ultra project).

---

## Supported device

| Device | SoC / Wi-Fi | ROM / kernel | Status |
|---|---|---|---|
| **Xiaomi 15 Ultra** (`xuanyuan`) | SM8750 / WCN7851 (`peach_v2`, `5.2.1.119O`) | HyperOS global EEA `OS4.0.8.0.XOAEUXM`, kernel `6.6.118-android15-8` | ✅ Working |

The module only installs and runs on that exact stock Wi-Fi driver (SHA-256 `d0772e45…`). After an OTA it refuses to load until it's re-verified against the new driver.

For the Xiaomi 15 (`dada`) and Razr 60 Ultra, use the upstream repos above.

## What works

- **iPhone ↔ Xiaomi** photos, videos and files, both directions.
- **iPhone → Xiaomi Live Photos**, saved as Xiaomi Gallery Motion Photos (`MVIMG_*.jpg`).
- **Xiaomi → iPhone:** Motion Photos can be sent as Live Photos (app setting); not yet verified on this phone.
- From the Xiaomi 15 port: HyperOS Super Island prompts and progress, transfer history, cancel, Quick Settings tile, root CLI (`airdropctl`).

## What's different from the Xiaomi 15 port

| Change | Why |
|---|---|
| **Built from source in GitHub Actions** ([workflow](.github/workflows/main.yml)) | Every binary (driver, `owly`, app) is built from this repo, with checksums in the build log |
| ABI check against the **15 Ultra's own stock driver** ([`stock-artifacts/xuanyuan/`](stock-artifacts/xuanyuan/)) | The build fails if the driver wouldn't match this phone's kernel ABI |
| **EDCA override off** (in [`build_dada_ko.sh`](scripts/build/build_dada_ko.sh)) | The vendor Wi-Fi config enables China-only EDCA timings. Xiaomi's stock driver switches them off on Global builds; the source-built driver didn't, so it now does the same |
| **Patch 0008 rebased** ([`0008-…-on-0007`](patches/0008-owly-live-photo-capabilities-on-0007.patch)) | The original conflicted with patches 0006/0007 |
| **Patch 0009** ([Live Photo advertisement](patches/0009-owly-live-photo-receive-advertisement.patch)) | iPhones only send real Live Photos to a receiver that advertises support. Those values were in the Xiaomi 15 prebuilt binary but never published as a patch |
| `owly` source pinned to omdrop-owl Release 0.5.0 | Reproducible builds instead of "latest upstream" |
| **Fast mode** | Works around the Wi-Fi/AWDL radio sharing on this phone (see below) |
| Notification uses your device name | It was hard-coded to "Xiaomi 15" |
| [`bin/region_check.sh`](magisk-module/bin/region_check.sh) | Read-only snapshot to compare Wi-Fi country and band support between the stock and AWDL drivers |

Region check on this phone: the stock driver's other Xiaomi-specific gate (6 GHz off on hardware variant 3) doesn't apply (this phone is variant 4). The stock vs AWDL snapshot shows identical country code and band support.

## Install

1. Download the `airdrop-build` artifact from the latest successful [Actions run](../../actions), and check `xuanyuan-airdrop.zip` against its `SHA256SUMS.txt` (also printed in the run log).
2. Flash `xuanyuan-airdrop.zip` in **KernelSU / KernelSU Next** or **Magisk** and reboot. The installer checks the device, kernel, stock driver hash and every file's checksum.
3. Open the **AirDrop** app (installed by the module) and grant root, notifications and Nearby devices.
4. First run, in a terminal:
   ```sh
   su -c "airdropctl preflight"
   su -c "airdropctl test-stock-cycle"   # must print RESULT: OK
   ```
5. Turn AirDrop on from the app or Quick Settings tile. That loads the AWDL driver into RAM. It isn't loaded at boot unless you enable that.

Useful commands:
```sh
su -c "airdropctl status"
su -c "airdropctl set-config --channel 6"     # or 149, see below
su -c "airdropctl unload"                     # back to the stock driver (or just reboot)
su -c "sh /data/adb/modules/xiaomi15-airdrop/bin/region_check.sh stock"
```

## Channels and speed (measured on this phone)

The AWDL interface isn't registered with Qualcomm's concurrency manager, so the chip doesn't split Wi-Fi and AWDL across its two radios. When the phone's own Wi-Fi is on a different channel, the two fight over one radio. Measured with a 99 MB video from an iPhone:

| Xiaomi's Wi-Fi | AirDrop channel | Result |
|---|---|---|
| Connected, 5 GHz | 6 | Wi-Fi stays up; **≈150 KB/s**; discovery sometimes intermittent |
| Connected, 5 GHz | 44 / 149 | ❌ Android drops and reconnects Wi-Fi |
| Connected, 2.4 GHz | 149 | ❌ Wi-Fi can't complete new connections; phone invisible |
| **Not connected** | **149** | **≈640 KB/s**, best result |

So: **channel 6** if you want to stay on Wi-Fi, or **channel 149 with Wi-Fi off** (mobile data on) for big transfers.

**Fast mode** (app setting, or `airdropctl set-config --fast-mode 1`) does the second one automatically. While AirDrop is on, it uses channel 149, switches Wi-Fi off and mobile data on. When AirDrop turns off, Wi-Fi and mobile data go back to how they were, including after a reboot mid-session. If any SIM reports roaming, Fast mode stays out of the way: Wi-Fi stays on, it uses channel 6, and the app shows a note.

Speed is also capped by the design: received frames come in through a monitor interface, so there's no Block-Ack/A-MPDU, plus a userspace data path and a fixed channel. See [`docs/NOTES.md`](docs/NOTES.md).

## Build from source

The [workflow](.github/workflows/main.yml) runs on demand (`workflow_dispatch`, about 25 min on a free runner):
1. Fetches the AOSP toolchain, Xiaomi kernel source and Qualcomm Wi-Fi source.
2. Builds the unmodified **baseline** driver and the **AWDL** driver, ABI-checking both against the Xiaomi 15 and the AWDL driver against the 15 Ultra stock driver.
3. Builds `owly` (omdrop-owl 0.5.0 + patches 0003–0009) and the Android app.
4. Packages `xuanyuan-airdrop.zip` and uploads everything with `SHA256SUMS.txt`.

Local equivalents: `scripts/build/build_dada_ko.sh` then `scripts/build/build_dada_userspace.sh`.

## Known limitations

- **Wi-Fi coexistence:** see the table above.
- **Fixed-channel discovery:** the phone stays on one channel rather than following the iPhone's AWDL schedule, so discovery can take a while.
- **No hotspot while AirDrop is on:** WCN7851 can't run SoftAP alongside the AWDL monitor interface.
- **Xiaomi-only driver features absent while loaded:** for example Xiaomi's P2P header compression (`p2phc`). There's no regulatory effect.
- **ROM coupling:** an OTA that changes the stock Wi-Fi driver needs a re-check (and possibly a rebuild) before AirDrop loads again.

## Project docs

- [`docs/HANDOFF-XUANYUAN.md`](docs/HANDOFF-XUANYUAN.md): full state of this port, findings and open items
- [`docs/NOTES.md`](docs/NOTES.md), [`docs/AWDL-SPEC.md`](docs/AWDL-SPEC.md): field notes and driver design (Razr / Xiaomi 15)
- [`CHANGELOG.md`](CHANGELOG.md): Xiaomi 15 port history

## Credits and license

- **Xiaomi 15 Ultra port:** [`shivamkadbhane`](https://github.com/shivamkadbhane).
- **Xiaomi 15 (`dada`) port**, including Super Island, Live Photo ↔ Motion Photo conversion, transfer history and cancel: [`DarkXonline/qualcomm-airdrop`](https://github.com/DarkXonline/qualcomm-airdrop).
- **Original project and SM8750 / WCN7851 driver work:** [`Th0rgal/qualcomm-airdrop`](https://github.com/Th0rgal/qualcomm-airdrop) (MIT).
- AirDrop userspace: [`t4t5/omdrop-owl`](https://github.com/t4t5/omdrop-owl) (MIT), building on [`seemoo-lab/owl`](https://github.com/seemoo-lab/owl) / [Open Wireless Link](https://owlink.org/) (SEEMOO, TU Darmstadt).
- License: scripts, module and app are **MIT** ([LICENSE](LICENSE)); kernel patches are **GPL-2.0**, matching the `qcacld-3.0` / `qca-wifi-host-cmn` files they modify.
- Apple, AirDrop and AWDL are trademarks of Apple Inc. This is an independent interoperability project, not affiliated with Apple, Qualcomm or Xiaomi.
