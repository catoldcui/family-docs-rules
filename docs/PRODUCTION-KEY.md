# 生产密钥：离线生成与保管

这份文档只讲怎么做。**RP1 这一轮没有生成生产密钥。** 开发测试一律用 `scripts/gen_test_key.py` 生成的 TEST ONLY 密钥。

## 原则

- 私钥只存在于一台**不联网的电脑**（或不联网的加密 U 盘）上，从不进 git、不进云盘、不发聊天。
- 签名在这台离线电脑上做；联网的机器只负责拿到已签好的 `v1/` 文件并发布。
- 公钥不是秘密，会写进 App。

## 1. 在哪台机器上生成

选一台能长期保持离线的 Mac（旧机器即可），生成时断开 Wi-Fi 和网线，启用磁盘加密（FileVault）。
仓库代码用 U 盘整个拷过去（含 `v1/` 和 `v1/archive/`：校验「版本新于已发布」和「同版本不可重签」都靠 `v1/` 里已有的文件，缺了这两道检查会悄悄失效）；每次发布后也用 U 盘把新的 `v1/` 带回离线机；该机器需要 Python 3 和 `cryptography`（联网时先装好，再断网）。

在仓库目录下执行（私钥写到一块加密卷里，下面用 `/Volumes/RULEKEY` 举例，换成实际路径）：

```
python3 - <<'PY'
import base64, os
from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
k = Ed25519PrivateKey.generate()
seed = base64.b64encode(k.private_bytes(s.Encoding.Raw, s.PrivateFormat.Raw, s.NoEncryption())).decode()
pub = base64.b64encode(k.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)).decode()
fd = os.open("/Volumes/RULEKEY/rulepack-prod.key", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    f.write("# family-docs-rules 生产私钥，不得外传\n" + seed + "\n")
open("/Volumes/RULEKEY/rulepack-prod.pub", "w").write(pub + "\n")
print("公钥 base64：" + pub)
PY
```

`O_EXCL` 确保不会覆盖已有私钥。屏幕只打印公钥，不打印私钥。文件格式与 `sign.py --key` 读的一致（`#` 开头为注释，一行 base64）。
生成后先用它签一次测试内容（拷贝到临时目录里做，不动正式 `v1/`），再用公钥验一次，确认这对密钥可用。
再算一次公钥指纹（32 字节公钥的 SHA-256），登记在发布记录里（和私钥分开放），第 3 节发版前要用它核对：

```
python3 -c 'import base64,hashlib,sys; print(hashlib.sha256(base64.b64decode(sys.argv[1], validate=True)).hexdigest())' "$(tail -n 1 /Volumes/RULEKEY/rulepack-prod.pub)"
```

## 2. 私钥怎么备份

- 至少两份，放在两个不同的物理位置，各自存在加密介质上（加密的 APFS U 盘或加密磁盘映像，口令另存密码管理器）。
- 备份时只拷文件，不经过聊天、邮件、云盘、剪贴板历史。
- 每次备份后在离线机上用备份里的私钥签一次再验一次，确认备份可用。
- 丢了私钥又没有备份 = 之后无法再发更新的规则包，只能换钥并发新 App（见第 4 节），所以备份要认真。

## 3. 公钥怎么交给 App

1. 把 `rulepack-prod.pub` 里那一行 base64（只有公钥）带回联网的机器。
2. 在 App 仓库里把 `Packages/Rules/Sources/Rules/RulePackLoader.swift` 的
   `productionPublicKeyBase64` 占位值替换成这一行。这一步由主控另开一项来做，本仓库不改 App。
3. 用生产私钥签一份规则包，再用 App 端的加载测试（或 `verify.py --pubkey <这一行>`）确认能验过。
4. 带着这个公钥的 App 版本发布后，线上才能使用对应私钥签的规则包。

**发版前检查（每次出 App 包都做，RV4 L3）**：App 里的 `productionPublicKeyBase64` 必须是已登记的生产公钥，绝不能是测试公钥。
测试私钥明文放在联网的开发机上，测试公钥一旦误填进 App，它就成了生产信任根。App 只把占位值当「未配置」，认不出测试公钥，所以靠这一步人工核对。
在本仓库目录下执行（`APP` 换成 App 仓库的实际路径）：

```
APP="$HOME/code/family-docs-ios"
KEY=$(grep -o 'productionPublicKeyBase64 = "[^"]*"' "$APP/Packages/Rules/Sources/Rules/RulePackLoader.swift" | cut -d'"' -f2)
python3 -c 'import base64,hashlib,sys; print(hashlib.sha256(base64.b64decode(sys.argv[1], validate=True)).hexdigest())' "$KEY"
for f in .devkeys/*.pub; do grep -qxF "$KEY" "$f" && echo "错误：App 里填的是测试公钥 $f"; done
```

- 第三行打出的指纹必须和第 1 节登记的一致；还是占位值时这一行会报 base64 错误，说明还没换成生产公钥，不能发带在线更新的版本。
- 第四行不能有任何输出。别的机器上生成过的测试公钥这里查不到，所以指纹比对是主检查。

## 4. 私钥泄露或丢失怎么办

App 里写死的是一把公钥，所以**换钥必须发一版新 App**，没有远程吊销的办法：

1. 立即停止用旧私钥签名；若已怀疑泄露，把线上 `v1/rulepack.signed.json` 换成最后一版可信的包（或暂时删掉，App 会继续用本地已有的包）。
2. 在离线电脑上按第 1 节生成新的一对密钥，备份。
3. 用新公钥替换 `productionPublicKeyBase64`，发一版新 App（走正常的提审和发布）。
4. 新 App 普及之前，旧版本 App 仍然信任旧公钥：拿到旧私钥的人可以签出旧 App 会接受的包（版本号够大就会被采用）。因此泄露之后旧版本 App 的用户仍有风险，窗口长短取决于用户升级速度。
5. 发新 App 之后，新签名的包只有新 App 能验过；如果线上同一地址要同时服务新旧 App，需要另定路径（例如 `v2/`）并让新 App 读新路径，这是 App 端要提前考虑的设计点。
6. 记录事件：时间、怎么发现的、已采取的动作。

私钥损坏或丢失但**没有泄露**时，处理同上（也要换钥发新 App），只是不必着急停用线上文件。
