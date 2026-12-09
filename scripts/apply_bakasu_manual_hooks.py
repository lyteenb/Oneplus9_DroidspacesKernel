#!/usr/bin/env python3
"""Remove legacy scope-minimized KSU hooks and apply BakaSU Manual Hooks for Linux 5.4."""
import pathlib
import re
import sys


def replace_once(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"[{label}] Expected 1 match in {path}, found {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"[OK] {label} -> {path}")


def clean_legacy_hooks(kernel_root: pathlib.Path) -> None:
    # 1. drivers/input/input.c (replaced by CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK)
    input_c = kernel_root / "drivers/input/input.c"
    replace_once(
        input_c,
        """#ifdef CONFIG_KSU
extern bool ksu_input_hook __read_mostly;
extern int ksu_handle_input_handle_event(unsigned int *type, unsigned int *code, int *value);
#endif

""",
        "",
        "input.c remove legacy externs",
    )
    replace_once(
        input_c,
        """#ifdef CONFIG_KSU
\tif (unlikely(ksu_input_hook))
\t\tksu_handle_input_handle_event(&type, &code, &value);
#endif
""",
        "",
        "input.c remove legacy hook call",
    )

    # 2. fs/read_write.c (replaced by CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK; ksu_vfs_read_hook is forbidden)
    rw_c = kernel_root / "fs/read_write.c"
    replace_once(
        rw_c,
        """#ifdef CONFIG_KSU
extern bool ksu_vfs_read_hook __read_mostly;
extern int ksu_handle_sys_read(unsigned int fd, char __user **buf_ptr,
\t\t\tsize_t *count_ptr);
#endif

""",
        "",
        "read_write.c remove legacy externs",
    )
    replace_once(
        rw_c,
        """#ifdef CONFIG_KSU
\tif (unlikely(ksu_vfs_read_hook)) 
\t\tksu_handle_sys_read(fd, &buf, &count);
#endif
""",
        "",
        "read_write.c remove legacy hook call",
    )

    # 3. fs/devpts/inode.c (dead code in BakaSU)
    devpts_c = kernel_root / "fs/devpts/inode.c"
    replace_once(
        devpts_c,
        """#ifdef CONFIG_KSU
extern int ksu_handle_devpts(struct inode*);
#endif

""",
        "",
        "devpts/inode.c remove legacy extern",
    )
    replace_once(
        devpts_c,
        """#ifdef CONFIG_KSU
\tksu_handle_devpts(dentry->d_inode);
#endif
""",
        "",
        "devpts/inode.c remove legacy hook call",
    )

    # 4. fs/exec.c remove legacy do_execve / compat_do_execve hooks
    exec_c = kernel_root / "fs/exec.c"
    replace_once(
        exec_c,
        """#ifdef CONFIG_KSU
extern bool ksu_execveat_hook __read_mostly;
extern int ksu_handle_execveat(int *fd, struct filename **filename_ptr, void *argv,
\t\t\tvoid *envp, int *flags);
extern int ksu_handle_execveat_sucompat(int *fd, struct filename **filename_ptr,
\t\t\t\t void *argv, void *envp, int *flags);
#endif

""",
        "",
        "exec.c remove legacy externs",
    )
    replace_once(
        exec_c,
        """#ifdef CONFIG_KSU
\tif (unlikely(ksu_execveat_hook))
\t\tksu_handle_execveat((int *)AT_FDCWD, &filename, &argv, &envp, 0);
\telse
\t\tksu_handle_execveat_sucompat((int *)AT_FDCWD, &filename, NULL, NULL, NULL);
#endif
""",
        "",
        "exec.c remove legacy do_execve hook",
    )
    replace_once(
        exec_c,
        """#ifdef CONFIG_KSU
\tif (!ksu_execveat_hook)
\t\tksu_handle_execveat_sucompat((int *)AT_FDCWD, &filename, NULL, NULL, NULL); /* 32-bit su */
#endif
""",
        "",
        "exec.c remove legacy compat_do_execve hook",
    )


def apply_bakasu_hooks(kernel_root: pathlib.Path) -> None:
    # 1. fs/exec.c: hook __do_execve_file (NULL-safe for do_execve_file, UAF-safe before putname)
    exec_c = kernel_root / "fs/exec.c"
    replace_once(
        exec_c,
        """/*
 * sys_execve() executes a new program.
 */
static int __do_execve_file(int fd, struct filename *filename,
\t\t\t    struct user_arg_ptr argv,
\t\t\t    struct user_arg_ptr envp,
\t\t\t    int flags, struct file *file)
{
\tchar *pathbuf = NULL;
\tstruct linux_binprm *bprm;
\tstruct files_struct *displaced;
\tint retval;

\tif (IS_ERR(filename))
\t\treturn PTR_ERR(filename);""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
__attribute__((hot))
extern int ksu_handle_execveat(int *fd, struct filename **filename_ptr,
\t\t\t\tvoid *argv, void *envp, int *flags);
__attribute__((hot))
extern int ksu_handle_post_execveat(int *fd, struct filename **filename_ptr,
\t\t\t\tvoid *argv, void *envp, int *flags, int *retval);
#endif

/*
 * sys_execve() executes a new program.
 */
static int __do_execve_file(int fd, struct filename *filename,
\t\t\t    struct user_arg_ptr argv,
\t\t\t    struct user_arg_ptr envp,
\t\t\t    int flags, struct file *file)
{
\tchar *pathbuf = NULL;
\tstruct linux_binprm *bprm;
\tstruct files_struct *displaced;
\tint retval;

#ifdef CONFIG_KSU_MANUAL_HOOK
\tif (filename)
\t\tksu_handle_execveat(&fd, &filename, &argv, &envp, &flags);
#endif

\tif (IS_ERR(filename))
\t\treturn PTR_ERR(filename);""",
        "exec.c add BakaSU ksu_handle_execveat in __do_execve_file",
    )

    replace_once(
        exec_c,
        """out_ret:
\tif (filename)
\t\tputname(filename);
\treturn retval;""",
        """out_ret:
#ifdef CONFIG_KSU_MANUAL_HOOK
\tif (filename)
\t\tksu_handle_post_execveat(&fd, &filename, &argv, &envp, &flags, &retval);
#endif
\tif (filename)
\t\tputname(filename);
\treturn retval;""",
        "exec.c add BakaSU ksu_handle_post_execveat before putname",
    )

    # 2. fs/open.c: update faccessat hook to CONFIG_KSU_MANUAL_HOOK
    open_c = kernel_root / "fs/open.c"
    replace_once(
        open_c,
        """#ifdef CONFIG_KSU
extern int ksu_handle_faccessat(int *dfd, const char __user **filename_user, int *mode,
\t\t\t                    int *flags);
#endif

SYSCALL_DEFINE3(faccessat, int, dfd, const char __user *, filename, int, mode)
{
#ifdef CONFIG_KSU
\tksu_handle_faccessat(&dfd, &filename, &mode, NULL);
#endif
\treturn do_faccessat(dfd, filename, mode);
}""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
__attribute__((hot))
extern int ksu_handle_faccessat(int *dfd, const char __user **filename_user,
\t\t\t\tint *mode, int *flags);
#endif

SYSCALL_DEFINE3(faccessat, int, dfd, const char __user *, filename, int, mode)
{
#ifdef CONFIG_KSU_MANUAL_HOOK
\tksu_handle_faccessat(&dfd, &filename, &mode, NULL);
#endif
\treturn do_faccessat(dfd, filename, mode);
}""",
        "open.c update faccessat hook for BakaSU",
    )

    # 3. fs/stat.c: update stat hooks + add newfstat_ret and fstat64_ret
    stat_c = kernel_root / "fs/stat.c"
    replace_once(
        stat_c,
        """#ifdef CONFIG_KSU
extern int ksu_handle_stat(int *dfd, const char __user **filename_user, int *flags);
#endif""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
__attribute__((hot))
extern int ksu_handle_stat(int *dfd, const char __user **filename_user,
\t\t\t\tint *flags);

extern void ksu_handle_newfstat_ret(unsigned int *fd, struct stat __user **statbuf_ptr);
#if defined(__ARCH_WANT_STAT64) || defined(__ARCH_WANT_COMPAT_STAT64)
extern void ksu_handle_fstat64_ret(unsigned long *fd, struct stat64 __user **statbuf_ptr);
#endif
#endif""",
        "stat.c update extern declarations for BakaSU",
    )

    replace_once(
        stat_c,
        """#ifdef CONFIG_KSU
\tksu_handle_stat(&dfd, &filename, &flag);
#endif""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
\tksu_handle_stat(&dfd, &filename, &flag);
#endif""",
        "stat.c update newfstatat hook guard",
    )

    replace_once(
        stat_c,
        """#ifdef CONFIG_KSU
\tksu_handle_stat(&dfd, &filename, &flag); /* 32-bit su support */
#endif""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
\tksu_handle_stat(&dfd, &filename, &flag); /* 32-bit su support */
#endif""",
        "stat.c update fstatat64 hook guard",
    )

    replace_once(
        stat_c,
        """SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)
{
\tstruct kstat stat;
\tint error = vfs_fstat(fd, &stat);

\tif (!error)
\t\terror = cp_new_stat(&stat, statbuf);

\treturn error;
}""",
        """SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)
{
\tstruct kstat stat;
\tint error = vfs_fstat(fd, &stat);

\tif (!error)
\t\terror = cp_new_stat(&stat, statbuf);

#ifdef CONFIG_KSU_MANUAL_HOOK
\tksu_handle_newfstat_ret(&fd, &statbuf);
#endif
\treturn error;
}""",
        "stat.c add ksu_handle_newfstat_ret",
    )

    replace_once(
        stat_c,
        """SYSCALL_DEFINE2(fstat64, unsigned long, fd, struct stat64 __user *, statbuf)
{
\tstruct kstat stat;
\tint error = vfs_fstat(fd, &stat);

\tif (!error)
\t\terror = cp_new_stat64(&stat, statbuf);

\treturn error;
}""",
        """SYSCALL_DEFINE2(fstat64, unsigned long, fd, struct stat64 __user *, statbuf)
{
\tstruct kstat stat;
\tint error = vfs_fstat(fd, &stat);

\tif (!error)
\t\terror = cp_new_stat64(&stat, statbuf);

#ifdef CONFIG_KSU_MANUAL_HOOK
\tksu_handle_fstat64_ret(&fd, &statbuf);
#endif
\treturn error;
}""",
        "stat.c add ksu_handle_fstat64_ret",
    )

    # 4. kernel/reboot.c: add ksu_handle_sys_reboot
    reboot_c = kernel_root / "kernel/reboot.c"
    replace_once(
        reboot_c,
        """SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
\t\tvoid __user *, arg)
{
\tstruct pid_namespace *pid_ns = task_active_pid_ns(current);
\tchar buffer[256];
\tint ret = 0;

\t/* We only trust the superuser with rebooting the system. */""",
        """#ifdef CONFIG_KSU_MANUAL_HOOK
extern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg);
#endif

SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
\t\tvoid __user *, arg)
{
\tstruct pid_namespace *pid_ns = task_active_pid_ns(current);
\tchar buffer[256];
\tint ret = 0;

#ifdef CONFIG_KSU_MANUAL_HOOK
\tksu_handle_sys_reboot(magic1, magic2, cmd, &arg);
#endif
\t/* We only trust the superuser with rebooting the system. */""",
        "reboot.c add ksu_handle_sys_reboot",
    )


def verify_hooks(kernel_root: pathlib.Path) -> None:
    # Mirror BakaSU manual_hook_check.mk assertions
    checks_present = [
        ("fs/exec.c", "ksu_handle_execveat"),
        ("fs/exec.c", "ksu_handle_post_execveat"),
        ("fs/open.c", "ksu_handle_faccessat"),
        ("fs/stat.c", "ksu_handle_stat"),
        ("fs/stat.c", "ksu_handle_newfstat_ret"),
        ("fs/stat.c", "ksu_handle_fstat64_ret"),
        ("kernel/reboot.c", "ksu_handle_sys_reboot"),
    ]
    for rel, token in checks_present:
        txt = (kernel_root / rel).read_text(encoding="utf-8")
        if token not in txt:
            raise RuntimeError(f"Verification failed: {token} missing in {rel}")

    checks_absent = [
        ("fs/read_write.c", "ksu_vfs_read_hook"),
        ("drivers/input/input.c", "ksu_input_hook"),
    ]
    for rel, token in checks_absent:
        txt = (kernel_root / rel).read_text(encoding="utf-8")
        if token in txt:
            raise RuntimeError(f"Verification failed: forbidden {token} still in {rel}")

    exec_txt = (kernel_root / "fs/exec.c").read_text(encoding="utf-8")
    for bad in (r"\bksu_handle_execve\b", r"\bksu_handle_post_execve\b"):
        if re.search(bad, exec_txt):
            raise RuntimeError(f"Verification failed: deprecated symbol {bad} in fs/exec.c")

    print("[OK] All BakaSU manual hook verifications passed!")


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <kernel_root>", file=sys.stderr)
        return 2
    kernel_root = pathlib.Path(sys.argv[1])
    clean_legacy_hooks(kernel_root)
    apply_bakasu_hooks(kernel_root)
    verify_hooks(kernel_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
