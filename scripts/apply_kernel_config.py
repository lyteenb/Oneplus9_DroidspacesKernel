#!/usr/bin/env python3
"""Update vendor/lahaina_QGKI.config with Droidspaces GKI + BakaSU Manual Hook options."""
import pathlib
import re
import sys

DESIRED_CONFIGS = [
    # Kernel identity
    ("CONFIG_LOCALVERSION", '"-qgki-droidspaces"'),

    # BakaSU (Manual Hook, no SUSFS)
    ("CONFIG_KSU", "y"),
    ("CONFIG_KSU_DEBUG", "n"),
    ("CONFIG_KSU_TRACEPOINT_HOOK", "n"),
    ("CONFIG_KSU_MANUAL_HOOK", "y"),
    ("CONFIG_KSU_SUSFS", "n"),
    ("CONFIG_KSU_MANUAL_HOOK_AUTO_SETUID_HOOK", "y"),
    ("CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK", "y"),
    ("CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK", "y"),
    ("CONFIG_KSU_MULTI_MANAGER_SUPPORT", "y"),

    # Droidspaces GKI Required (kABI-safe with SYSVIPC/POSIX_MQUEUE padding patches)
    ("CONFIG_SYSVIPC", "y"),
    ("CONFIG_POSIX_MQUEUE", "y"),
    ("CONFIG_IPC_NS", "y"),
    ("CONFIG_PID_NS", "y"),
    ("CONFIG_DEVTMPFS", "y"),
    ("CONFIG_NETFILTER_XT_MATCH_ADDRTYPE", "y"),

    # Droidspaces GKI Optional & Recommended (all enabled)
    ("CONFIG_USER_NS", "y"),
    ("CONFIG_IP6_NF_NAT", "y"),
    ("CONFIG_IP6_NF_TARGET_MASQUERADE", "y"),
    ("CONFIG_MACVLAN", "y"),
    ("CONFIG_IP_NF_TARGET_REJECT", "y"),
    ("CONFIG_IP6_NF_TARGET_REJECT", "y"),
    ("CONFIG_NETFILTER_XT_TARGET_LOG", "y"),
    ("CONFIG_NETFILTER_XT_MATCH_RECENT", "y"),
    ("CONFIG_IP_SET", "y"),
    ("CONFIG_IP_SET_HASH_IP", "y"),
    ("CONFIG_IP_SET_HASH_NET", "y"),
    ("CONFIG_NETFILTER_XT_SET", "y"),
    ("CONFIG_TMPFS_POSIX_ACL", "y"),
    ("CONFIG_TMPFS_XATTR", "y"),

    # kABI safety guardrails: must remain off unless rebuilding all vendor modules
    ("CONFIG_CFS_BANDWIDTH", "n"),
    ("CONFIG_CGROUP_PIDS", "n"),
]


def format_line(key: str, val: str) -> str:
    if val == "n":
        return f"# {key} is not set"
    return f"{key}={val}"


def apply_config(cfg_path: pathlib.Path) -> None:
    lines = cfg_path.read_text(encoding="utf-8").splitlines()
    for key, val in DESIRED_CONFIGS:
        pat = re.compile(rf"^(?:{re.escape(key)}=.*|# {re.escape(key)} is not set)$")
        new_line = format_line(key, val)
        replaced = False
        new_lines = []
        for line in lines:
            if pat.match(line):
                if not replaced:
                    new_lines.append(new_line)
                    replaced = True
            else:
                new_lines.append(line)
        if not replaced:
            new_lines.append(new_line)
        lines = new_lines

    cfg_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"[OK] Updated {cfg_path} with {len(DESIRED_CONFIGS)} Droidspaces + BakaSU options")


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <kernel_root>", file=sys.stderr)
        return 2
    kernel_root = pathlib.Path(sys.argv[1])
    cfg_path = kernel_root / "arch/arm64/configs/vendor/lahaina_QGKI.config"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")
    apply_config(cfg_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
