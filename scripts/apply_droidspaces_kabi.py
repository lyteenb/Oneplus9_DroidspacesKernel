#!/usr/bin/env python3
"""Apply Droidspaces 5.4 GKI kABI padding patches for SYSVIPC and POSIX_MQUEUE."""
import pathlib
import sys


def replace_once(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"[{label}] Expected 1 match in {path}, found {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"[OK] {label} -> {path}")


def patch_sched_h(kernel_root: pathlib.Path) -> None:
    sched_h = kernel_root / "include/linux/sched.h"
    replace_once(
        sched_h,
        """#ifdef CONFIG_SYSVIPC
\tstruct sysv_sem\t\t\tsysvsem;
\tstruct sysv_shm\t\t\tsysvshm;
#endif""",
        """#ifdef CONFIG_SYSVIPC
\t/* Moved to ANDROID_KABI_RESERVE(6..8) for GKI kABI preservation */
\t// struct sysv_sem\t\t\tsysvsem;
\t// struct sysv_shm\t\t\tsysvshm;
#endif""",
        "sched.h comment out inline sysvsem/sysvshm",
    )

    replace_once(
        sched_h,
        """\tANDROID_KABI_RESERVE(5);
\tANDROID_KABI_RESERVE(6);
\tANDROID_KABI_RESERVE(7);
\tANDROID_KABI_RESERVE(8);""",
        """\tANDROID_KABI_RESERVE(5);
#ifdef CONFIG_SYSVIPC
\tANDROID_KABI_USE(6, struct sysv_sem sysvsem);
\t_ANDROID_KABI_REPLACE(ANDROID_KABI_RESERVE(7); ANDROID_KABI_RESERVE(8), struct sysv_shm sysvshm);
#else
\tANDROID_KABI_RESERVE(6);
\tANDROID_KABI_RESERVE(7);
\tANDROID_KABI_RESERVE(8);
#endif""",
        "sched.h place sysvsem/sysvshm in ANDROID_KABI_RESERVE(6..8)",
    )


def patch_user_h(kernel_root: pathlib.Path) -> None:
    user_h = kernel_root / "include/linux/sched/user.h"
    replace_once(
        user_h,
        """#ifdef CONFIG_POSIX_MQUEUE
\t/* protected by mq_lock\t*/
\tunsigned long mq_bytes;\t/* How many bytes can be allocated to mqueue? */
#endif""",
        """#ifdef CONFIG_POSIX_MQUEUE
\t/* Moved to ANDROID_KABI_RESERVE(1) for GKI kABI preservation */
\t// unsigned long mq_bytes;\t/* How many bytes can be allocated to mqueue? */
#endif""",
        "sched/user.h comment out inline mq_bytes",
    )

    replace_once(
        user_h,
        """\tANDROID_KABI_RESERVE(1);
\tANDROID_KABI_RESERVE(2);""",
        """#ifdef CONFIG_POSIX_MQUEUE
\tANDROID_KABI_USE(1, unsigned long mq_bytes);
\tANDROID_KABI_RESERVE(2);
#else
\tANDROID_KABI_RESERVE(1);
\tANDROID_KABI_RESERVE(2);
#endif""",
        "sched/user.h place mq_bytes in ANDROID_KABI_RESERVE(1)",
    )


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <kernel_root>", file=sys.stderr)
        return 2
    kernel_root = pathlib.Path(sys.argv[1])
    patch_sched_h(kernel_root)
    patch_user_h(kernel_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
