# x910-ci-lessons

> X910 q2q CI traps — late patch tail anchors in sleh.c, macOS runner capacity, deploy flags (owner trust v8)

- Late patches apply alphabetically (zzzz-user-fault before zzzzzz-userland-probe); userland-probe's last sleh.c hunk anchors on `#include "X910UserFault.inc"` being the final line. Anything appended after it breaks CI ("patch failed: sleh.c:2405"). Insert new includes BEFORE it (fixed in 45c0ab1, 2026-11-04).
- Test patch tails with `artifacts/native-ram-block-diagnostic/c11-stack/chain` sleh.c (CRLF! normalize) after reversing the old userland patch.
- 2026-11-04: GitHub macOS (arm64 and intel) "job not acquired" for 1h+. Workflow now takes input `runner`; push via SSH works without gh `workflow` scope.
- Deploy V4x: `update_ufs_root.py <cand> --previous <prev record> --owner-trust artifacts/gpu-userland-v8/owner-trust.bundle --gpu-addon artifacts/gpu-userland-v8/x910.gpuaddon`; menu via `X910_MENU=... update_ufs_config.py <old menu hash>`, then set record esp_config_readback_sha256.
- x910-test bits: 0 PAC probe (row 1500), 1 UI Safari test, 2 Safari syscall log (rows 1460+, V45).
- Owner may soon provide local macOS on this PC (i7-10700K 8c/16t) to replace GitHub Actions.

See [x910-autonomous-loop](x910-autonomous-loop.md).
