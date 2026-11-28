#!/usr/bin/env python3
"""验签、解码、校验，打印版本号和规则条数。

用法：python3 scripts/verify.py --pubkey <公钥 base64 或公钥文件> [文件，默认 v1/rulepack.signed.json]
              [--current <本地已有版本号>]   模拟 App：给了就要求新于该版本
退出码：0 通过，1 不通过。
"""
import argparse
from pathlib import Path

import rulepack as rp


def verify_bytes(raw: bytes, pubkey_arg: str, current=None):
    """返回规则包对象；任何一步不过抛 RulePackError。步骤同 App 的 loadSigned：信封、验签、内容、版本。"""
    payload, sig = rp.parse_envelope(raw)
    try:
        pub = rp.load_public_key(pubkey_arg)
    except (ValueError, OSError) as e:
        raise rp.RulePackError(f"公钥读不进来：{e}")
    rp.check_signature(pub, payload, sig)
    pack = rp.read_json_bytes(payload)
    rp.validate_pack(pack)
    if current is not None and not rp.is_newer(pack["pack_version"], current):
        raise rp.RulePackError(f"pack_version {pack['pack_version']} 不比本地的 {current} 新")
    return pack


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pubkey", required=True)
    ap.add_argument("file", nargs="?", type=Path, default=rp.ROOT / rp.LIVE_REL)
    ap.add_argument("--current")
    a = ap.parse_args()
    try:
        pack = verify_bytes(a.file.read_bytes(), a.pubkey, a.current)
    except (rp.RulePackError, OSError) as e:
        rp.fail(str(e))
    print(f"验签通过：pack_version={pack['pack_version']}，规则 {len(pack['rules'])} 条")


if __name__ == "__main__":
    main()
