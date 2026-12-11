#!/usr/bin/env python3
"""Keep struct net kABI unchanged when enabling CONFIG_NF_TABLES on Linux 5.4 QGKI.

Moves the single-byte net->nft.gencursor field out of struct net into the
existing struct nftables_pernet (accessed via net_generic(net, nf_tables_net_id)),
mirroring upstream Linux's nft_pernet() refactor so vendor modules (wlan.ko,
rmnet_core.ko, etc.) see a 100% identical struct net layout and symbol CRCs.
"""
import pathlib
import sys


def replace_once(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"[{label}] Expected 1 match in {path}, found {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"[OK] {label} -> {path}")


def patch_net_namespace_h(kernel_root: pathlib.Path) -> None:
    p = kernel_root / "include/net/net_namespace.h"
    replace_once(
        p,
        """#if defined(CONFIG_NF_TABLES) || defined(CONFIG_NF_TABLES_MODULE)
\tstruct netns_nftables\tnft;
#endif""",
        """#if defined(CONFIG_NF_TABLES) || defined(CONFIG_NF_TABLES_MODULE)
\t/* Moved gencursor into struct nftables_pernet for 5.4 QGKI kABI preservation */
\t// struct netns_nftables\tnft;
#endif""",
        "net_namespace.h remove struct netns_nftables from struct net",
    )


def patch_nf_tables_h(kernel_root: pathlib.Path) -> None:
    p = kernel_root / "include/net/netfilter/nf_tables.h"
    replace_once(
        p,
        "#include <net/flow_offload.h>\n",
        "#include <net/flow_offload.h>\n#include <net/netns/generic.h>\n",
        "nf_tables.h include net/netns/generic.h",
    )

    replace_once(
        p,
        """struct nftables_pernet {
\tstruct list_head\ttables;
\tstruct list_head\tcommit_list;
\tstruct list_head\tbinding_list;
\tstruct list_head\tmodule_list;
\tstruct list_head\tnotify_list;
\tstruct mutex\t\tcommit_mutex;
\tunsigned int\t\tbase_seq;
\tu8\t\t\tvalidate_state;
};""",
        """/* struct nftables_pernet moved above nft_gencursor_next() for kABI preservation */""",
        "nf_tables.h remove bottom struct nftables_pernet definition",
    )

    replace_once(
        p,
        """#if IS_ENABLED(CONFIG_NF_TABLES)

/*
 * The gencursor defines two generations, the currently active and the""",
        """#if IS_ENABLED(CONFIG_NF_TABLES)

struct nftables_pernet {
\tstruct list_head\ttables;
\tstruct list_head\tcommit_list;
\tstruct list_head\tbinding_list;
\tstruct list_head\tmodule_list;
\tstruct list_head\tnotify_list;
\tstruct mutex\t\tcommit_mutex;
\tunsigned int\t\tbase_seq;
\tu8\t\t\tvalidate_state;
\tu8\t\t\tgencursor;
};

extern unsigned int nf_tables_net_id;

static inline struct nftables_pernet *nft_pernet(const struct net *net)
{
\treturn net_generic(net, nf_tables_net_id);
}

/*
 * The gencursor defines two generations, the currently active and the""",
        "nf_tables.h place struct nftables_pernet with gencursor and nft_pernet()",
    )

    replace_once(
        p,
        """static inline unsigned int nft_gencursor_next(const struct net *net)
{
\treturn net->nft.gencursor + 1 == 1 ? 1 : 0;
}""",
        """static inline unsigned int nft_gencursor_next(const struct net *net)
{
\treturn nft_pernet(net)->gencursor + 1 == 1 ? 1 : 0;
}""",
        "nf_tables.h update nft_gencursor_next()",
    )

    replace_once(
        p,
        """static inline u8 nft_genmask_cur(const struct net *net)
{
\t/* Use READ_ONCE() to prevent refetching the value for atomicity */
\treturn 1 << READ_ONCE(net->nft.gencursor);
}""",
        """static inline u8 nft_genmask_cur(const struct net *net)
{
\t/* Use READ_ONCE() to prevent refetching the value for atomicity */
\treturn 1 << READ_ONCE(nft_pernet(net)->gencursor);
}""",
        "nf_tables.h update nft_genmask_cur()",
    )


def patch_nf_tables_api_c(kernel_root: pathlib.Path) -> None:
    p = kernel_root / "net/netfilter/nf_tables_api.c"
    replace_once(
        p,
        "unsigned int nf_tables_net_id __read_mostly;\n",
        "unsigned int nf_tables_net_id __read_mostly;\nEXPORT_SYMBOL_GPL(nf_tables_net_id);\n",
        "nf_tables_api.c export nf_tables_net_id",
    )
    replace_once(
        p,
        "\tnet->nft.gencursor = nft_gencursor_next(net);\n",
        "\tnft_net->gencursor = nft_gencursor_next(net);\n",
        "nf_tables_api.c update gencursor assignment",
    )


def patch_nf_tables_core_c(kernel_root: pathlib.Path) -> None:
    p = kernel_root / "net/netfilter/nf_tables_core.c"
    replace_once(
        p,
        "\tbool genbit = READ_ONCE(net->nft.gencursor);\n",
        "\tbool genbit = READ_ONCE(nft_pernet(net)->gencursor);\n",
        "nf_tables_core.c update gencursor read",
    )


def verify_no_remaining_refs(kernel_root: pathlib.Path) -> None:
    bad = []
    for sub in ("net", "include"):
        root = kernel_root / sub
        if not root.exists():
            continue
        for f in root.rglob("*"):
            if f.suffix in (".c", ".h") and f.is_file():
                txt = f.read_text(encoding="utf-8", errors="ignore")
                if "->nft." in txt or ".nft.gencursor" in txt:
                    bad.append(str(f))
    if bad:
        raise RuntimeError(f"Remaining net->nft references found in: {bad}")
    print("[OK] Verified zero remaining net->nft references across net/ and include/")


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <kernel_root>", file=sys.stderr)
        return 2
    kernel_root = pathlib.Path(sys.argv[1])
    patch_net_namespace_h(kernel_root)
    patch_nf_tables_h(kernel_root)
    patch_nf_tables_api_c(kernel_root)
    patch_nf_tables_core_c(kernel_root)
    verify_no_remaining_refs(kernel_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
