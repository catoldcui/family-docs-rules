#!/usr/bin/env python3
"""先校验，再签名，生成信封写进 v1/ 并存档。

私钥只从 --key 指定的文件读：不读环境变量、不读仓库默认位置，也不打印。
信封的 payload 是 rules/rulepack.json 的原始字节（不重新序列化）；签名对这段原始字节做 Ed25519。
用法：python3 scripts/sign.py --key <私钥文件> [--root 仓库根目录]
写入：v1/rulepack.signed.json 和 v1/archive/<pack_version>.signed.json。任何一步失败都不写文件。
"""
import argparse
from pathlib import Path

import rulepack as rp
from validate import validate_file


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--key", type=Path, required=True, help="私钥文件路径")
    ap.add_argument("--root", type=Path, default=rp.ROOT)
    a = ap.parse_args()
    try:
        raw, pack, warnings = validate_file(a.root)
        key, is_test = rp.load_private_key(a.key)
    except (rp.RulePackError, OSError, ValueError) as e:
        rp.fail(str(e))
    for w in warnings:
        print(f"警告：{w}")
    if is_test:
        print("警告：用的是 TEST ONLY 测试密钥，产物不能发布给用户")
    sig = key.sign(raw)
    # 写之前用对应公钥自验一遍
    rp.check_signature(key.public_key(), raw, sig)
    envelope = rp.make_envelope(raw, sig)
    ver = pack["pack_version"]
    archive = a.root / "v1" / "archive" / f"{ver}.signed.json"
    if archive.exists():
        rp.fail(f"存档 {archive} 已存在；同一版本号不能重签")
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(envelope)
    (a.root / rp.LIVE_REL).write_bytes(envelope)
    print(f"已签名：pack_version={ver}，规则 {len(pack['rules'])} 条")
    print(f"公钥 base64：{rp.public_b64(key)}")
    print(f"写入 {a.root / rp.LIVE_REL} 和 {archive}")


if __name__ == "__main__":
    main()
