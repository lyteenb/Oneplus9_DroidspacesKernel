# Oneplus9_DroidspacesKernel

Automated GitHub Actions kernel builder for **OnePlus 9 (LE2110 / lemonade)** running the **ColorOS 16 (unofficial port, Linux 5.4.254 QGKI)** with:

- **Droidspaces-OSS** kernel support (kABI-preserving SYSVIPC & POSIX_MQUEUE patches + full GKI required & optional configs)
- **BakaSU** (`main` branch, aligned with nightly Manager) integrated via **Manual Hook** (no SUSFS)

## Upstream Base
- Kernel tree: `toraidl/android_kernel_oppo_sm8350` (`oneplus/sm8350v_15.0.0_oneplus9pro`, pinned to `d804d350a5`, right before Android 17 experimental BPF/CRC changes)
- Manifest: `toraidl/android_kernel_manifest` (`oneplus/sm8350v_15.0.0_oneplus9pro`)
- Build config: `kernel/msm-5.4/build.config.lemonade` (`VARIANT=qgki`)

## kABI Safety
- `CONFIG_SYSVIPC` fields (`sysvsem`, `sysvshm`) are placed in `task_struct` `ANDROID_KABI_RESERVE(6..8)`.
- `CONFIG_POSIX_MQUEUE` field (`mq_bytes`) is placed in `user_struct` `ANDROID_KABI_RESERVE(1)`.
- `CONFIG_CFS_BANDWIDTH` and `CONFIG_CGROUP_PIDS` remain disabled to preserve compatibility with the 283 prebuilt stock `/vendor/lib/modules` `.ko` modules.
