#!/usr/bin/env python3
"""校验规则包源文件：App 会拒的这里都拒，并检查版本号比 v1/rulepack.signed.json 里已发布的新。

用法：python3 scripts/validate.py [--root 仓库根目录] [--no-live-check]
退出码：0 通过，1 不通过。
"""
import argparse
from pathlib import Path

import rulepack as rp


def validate_file(root: Path, live_check: bool = True):
    """校验 root/rules/rulepack.json；返回 (原始字节, 规则包对象, 警告列表)。"""
    raw = (root / rp.SOURCE_REL).read_bytes()
    pack = rp.read_json_bytes(raw)
    warnings = rp.validate_pack(pack)
    if live_check:
        rp.check_newer_than_live(pack, root)
    return raw, pack, warnings


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=rp.ROOT)
    ap.add_argument("--no-live-check", action="store_true", help="不比较已发布版本（只查内容）")
    a = ap.parse_args()
    try:
        _, pack, warnings = validate_file(a.root, not a.no_live_check)
    except (rp.RulePackError, OSError) as e:
        rp.fail(str(e))
    for w in warnings:
        print(f"警告：{w}")
    cur = None if a.no_live_check else rp.live_version(a.root)
    print(f"通过：pack_version={pack['pack_version']}，规则 {len(pack['rules'])} 条，"
          f"已发布版本={cur if cur else '无'}")


if __name__ == "__main__":
    main()
