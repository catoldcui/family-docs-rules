# family-docs-rules

Immigrant Docs（FamilyDocs）的规则包仓库：保管规则包源文件，校验、签名，产出 App 可下载的签名包。

**当前状态：已公开发布。** 仓库在 GitHub `catoldcui/family-docs-rules`（公开），GitHub Pages 从 main 分支根目录提供 `v1/`。
首版 `2026.11.28-1` 仍带 `"sample": true`（规则内容还没逐条对一手来源核对），发布记录见 `docs/PUBLISH-1.md`。
注意：App 从 2026-11-25 起界面上不再显示「示例数据，未经核对」，只在数据里保留这个标记，所以下文和 `validate.py` 警告里「App 会标示例」的说法已经不准。
App 端读取、下载由 App 仓库另行实现；这里只负责产出符合契约的文件。

## 结构

```
rules/rulepack.json     规则包源文件（唯一要手改的文件）
v1/rulepack.signed.json 发布产物：签名信封（sign.py 生成，不手改）
v1/archive/<版本>.signed.json  每个版本的存档，同版本不可重签
scripts/                validate / sign / verify / gen_test_key，测试
docs/PRODUCTION-KEY.md  离线电脑上生成生产密钥的步骤
.devkeys/  .tmp/  .venv/  不进 git（测试密钥、日志与临时文件、虚拟环境）
```

GitHub 仓库：`catoldcui/family-docs-rules`（公开）。GitHub Pages 的地址（App 里 `RulePackFetcher` 写死的就是这个）：
`https://catoldcui.github.io/family-docs-rules/v1/rulepack.signed.json`

## 契约（与 App 两边都照此，不改）

- 信封是 JSON：`{"payload": "<base64>", "signature": "<base64>"}`。
- `payload` = `rules/rulepack.json` **原始字节**的 base64（不重新序列化，所以别在签名后再动源文件格式）。
- `signature` = Ed25519 对 payload **原始字节**（不是 base64 文本）的签名，64 字节，再 base64。
- 公钥 = 32 字节 raw 的 base64，格式同 App 里的 `RulePackLoader.productionPublicKeyBase64`。
- `pack_version` 形如 `2026.11.25-1`，逐段数字比较（`-10` 新于 `-9`），必须比上一版新。

## 环境

Python 3 加 `cryptography` 库（别的只用标准库）。本机 `python3` 已带 `cryptography`。没有的话在仓库里建虚拟环境，不要装进系统：

```
python3 -m venv .venv && .venv/bin/pip install cryptography
# 之后用 .venv/bin/python 代替 python3
```

## 怎么改规则

1. 改 `rules/rulepack.json`。字段含义见 App 仓库 `Packages/Rules/Sources/Rules/RulePack.swift`。
2. **升 `pack_version`**（`2026.12.03-1`；同一天再发就 `-2`）；`generated_at` 一并更新。
3. 每条规则都要有：A 或 B 档（不许 C）、至少一条 `kind: primary` 的 https 来源、`checked_on` 核对日、`text` 字段。内容只照一手来源写，核对过再填日期。
4. 去掉 `"sample": true`（正式发布的包不该带示例标记，App 会据此在界面标「示例数据，未经核对」）。

## 校验

```
python3 scripts/validate.py
```

App 会拒的这里都拒：schema 版本不是 1、规则 id 重复、档位不是 A/B、没有一手 https 来源、缺核对日、必填字段缺失、枚举值或日期写错。
结构对象（包、bulletin、来源、规则、applies_to）的键必须是规范 snake_case（只许小写字母、数字和单个下划线），`packVersion`、`event_Kind` 这类写法拒签；多语言文字的键是语言代码，不在此列。
任何一层对象里有重复键也拒（去掉下划线、不分大小写后相同就算，如 `pack_version` 和 `packVersion`；键只许 ASCII），见 `rulepack.py` 的 `_reject_duplicate_keys`。
另外检查 `pack_version` 比 `v1/rulepack.signed.json` 里已发布的新。通过会打印版本号和规则条数；警告（如 `sample=true`）不阻止签名。

## 签名

```
python3 scripts/sign.py --key <私钥文件路径>
```

先跑 validate，再签，写 `v1/rulepack.signed.json` 和 `v1/archive/<版本>.signed.json`。任一步失败都不写文件。
私钥只从 `--key` 指定的文件读（不读环境变量，不读仓库里的默认位置），不打印。

私钥文件格式：`#` 开头的是注释，其余恰好一行，是 32 字节种子的 base64。

开发测试：

```
python3 scripts/gen_test_key.py                       # 写 .devkeys/TEST-ONLY.key 和 .pub
python3 scripts/sign.py --key .devkeys/TEST-ONLY.key
```

**测试密钥签出来的产物不能提交、不能发布。** 用测试密钥签过之后，把 `v1/rulepack.signed.json` 和 `v1/archive/` 里新生成的文件删掉再继续。
正式签名用离线电脑上的生产密钥，见 `docs/PRODUCTION-KEY.md`。

## 验证

```
python3 scripts/verify.py --pubkey <公钥 base64 或公钥文件> [信封文件] [--current <本地版本>]
```

验签、解码、再跑一遍同样的内容校验，打印版本号和规则条数。`--current` 模拟 App：要求新于该版本。

## 测试

```
scripts/test_all.sh
```

在 `.tmp/` 的临时仓库里用临时测试密钥跑，不碰真实的 `v1/`。日志写 `.tmp/test-<时间>.log`，最后一行是 `exit=<退出码>`。
覆盖：签名再验签；改 payload 任意字节、改签名、另一把密钥、版本不新、C 档、缺来源、缺核对日及其它校验。

## 发布

每次发布：

1. 挂上存生产私钥的加密卷（首版起放在用户本机的加密磁盘映像里，用户自己挂载、自己输口令，见 `docs/PUBLISH-1.md`），
   `sign.py --key <卷里的私钥>` 签名，`verify.py --pubkey <生产公钥>` 验一遍；签完立刻卸下加密卷。
2. 提交 `rules/rulepack.json` 和 `v1/` 下的新文件（提交信息写版本号）。
3. 推送，由 GitHub Pages 从仓库根提供 `v1/rulepack.signed.json`（仓库根的 `.nojekyll` 让 Pages 原样提供文件，不经 Jekyll）。
4. 发布后用线上地址下载文件，再跑一次 `verify.py` 确认拿到的就是刚签的。

App 只收**比本地已有版本新**的包：首版 `2026.11.28-1` 新于 App 内置包 `2026.11.25-1`，以后每次都要再升。
