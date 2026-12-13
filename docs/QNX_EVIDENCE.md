# Target evidence — PENDING

No QNX SDP 8.0 (`q++`, `QNX_TARGET`) was installed in the Windows or WSL environment during initial Phase 1 setup (`qemu-system-x86_64` is already available on both Windows and WSL Ubuntu 24.04). Do not mark completed until independently reproduced on an actual QNX 8.0 target.

## Required Manual Prerequisite (QNX Everywhere)
1. Register/sign in to **myQNX** and request a free non-commercial **QNX Everywhere** license key at https://www.qnx.com/getqnx.
2. Install **QNX Software Center (QSC)**, activate the license key (or via `qlicense -userEmail <email> -activateLicenseKey <key>`), and install **QNX SDP 8.0** + **QNX SDP 8.0 Quick Start Target Image for QEMU (x86_64)**.
3. Source `qnxsdp-env.sh`, verify `q++ -V`, and run `bash scripts/build_qnx.sh gcc_ntox86_64`.

## Target Evidence Checklist
- [ ] SDP version and compiler variant:
- [ ] QNX target OS version (`uname -a`), architecture, VM hardware / CPU / RAM:
- [ ] Cross-build command and exit status:
- [ ] Target `engine_test` output:
- [ ] Native run command, CSV checksum, event count and results:
- [ ] Direct run on same target and identical workload:
- [ ] Dataset source/scale/permission; synthetic or historical explicitly stated:
- [ ] Report percentile values, budget and miss count:
- [ ] Video timestamp showing actual QNX native run:

Compare like-for-like; do not infer determinism or QNX superiority from one run. If native latency is higher than direct, explain IPC separation tradeoff. Store actual reproducible evidence, not invented placeholder metrics.
