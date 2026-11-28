#!/usr/bin/env python3
"""生成只供开发测试用的 Ed25519 密钥对，写到 .devkeys/（已在 .gitignore）。

私钥文件名与内容开头都带 TEST ONLY，不得用于正式发布。不打印私钥；公钥不是秘密，会打印。
用法：python3 scripts/gen_test_key.py [--root 仓库根目录] [--name 名字] [--force]
"""
import argparse
import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import rulepack as rp


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=rp.ROOT)
    ap.add_argument("--name", default="TEST-ONLY", help="文件名前缀，必须含 TEST-ONLY")
    ap.add_argument("--force", action="store_true", help="覆盖已有测试密钥")
    a = ap.parse_args()
    if "TEST-ONLY" not in a.name:
        rp.fail("--name 必须含 TEST-ONLY")
    d = a.root / ".devkeys"
    d.mkdir(exist_ok=True)
    priv_path, pub_path = d / f"{a.name}.key", d / f"{a.name}.pub"
    if (priv_path.exists() or pub_path.exists()) and not a.force:
        rp.fail(f"{priv_path} 已存在；要覆盖请加 --force")
    key = Ed25519PrivateKey.generate()
    seed = base64.b64encode(key.private_bytes(s.Encoding.Raw, s.PrivateFormat.Raw, s.NoEncryption())).decode()
    pub = rp.public_b64(key)
    # 私钥以 0600 创建，避免先宽后窄的窗口
    fd = os.open(priv_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("# TEST ONLY — 开发测试私钥，不得用于正式发布，不得提交\n" + seed + "\n")
    pub_path.write_text("# TEST ONLY — 开发测试公钥\n" + pub + "\n")
    print(f"已写入 {priv_path}（0600）和 {pub_path}")
    print(f"测试公钥 base64：{pub}")


if __name__ == "__main__":
    main()
