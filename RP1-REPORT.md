# RP1 报告：本地规则仓库 family-docs-rules

仓库：`/Users/wangman/code/family-docs-rules`（本地 git，分支 main，无 remote，未 push）。
App 仓库 `/Users/wangman/code/family-docs-ios`（main 797d8f6）只读，未改动。

## 1. 结构

```
rules/rulepack.json              规则包源文件。取自 App 内置 sample-rulepack.json，内容未改（SHA-256 前 16 位 089429ccef9f9b7d，与 App 那份一致）
v1/rulepack.signed.json          发布产物（目前不存在：没有生产密钥，测试密钥签的产物不提交）
v1/archive/<pack_version>.signed.json  版本存档（目录里只有 .gitkeep）
scripts/rulepack.py              共用库：校验、版本比较、信封读写、密钥文件读写
scripts/validate.py  sign.py  verify.py  gen_test_key.py
scripts/test_rulepack.py  test_all.sh
docs/PRODUCTION-KEY.md           离线生产密钥操作步骤（本轮未生成生产密钥）
README.md                        改规则、校验、签名、验证、测试、发布
.gitignore                       .venv/ .devkeys/ .tmp/ __pycache__/
```

环境：python3 3.14.3，系统里已有 `cryptography` 46.0.5，没有建 `.venv`，也没有安装任何东西。README 写了没有该库时在 `.venv` 里装的办法。

## 2. 各脚本用法

| 脚本 | 用法 | 说明 |
|---|---|---|
| validate.py | `python3 scripts/validate.py [--root R] [--no-live-check]` | 校验源文件，并要求版本号新于 `v1/rulepack.signed.json` 里已发布的。通过打印版本号、规则条数、已发布版本。 |
| sign.py | `python3 scripts/sign.py --key <私钥文件>` | 先 validate，再签 `rules/rulepack.json` 的原始字节，写 `v1/rulepack.signed.json` 和 `v1/archive/<版本>.signed.json`。写之前用对应公钥自验；任何一步失败都不写文件；同版本存档已存在则拒绝。私钥只从 `--key` 读，不读环境变量，不打印。用 TEST ONLY 密钥签时打印警告。 |
| verify.py | `python3 scripts/verify.py --pubkey <base64 或公钥文件> [信封] [--current 版本]` | 信封结构、验签、解码、内容校验，打印版本号和规则条数；`--current` 模拟 App 的「只收更新版本」。 |
| gen_test_key.py | `python3 scripts/gen_test_key.py [--name TEST-ONLY-x] [--force]` | 写 `.devkeys/TEST-ONLY.key`（0600，首行 `# TEST ONLY`）和 `.pub`；只打印公钥。 |
| test_all.sh | `scripts/test_all.sh` | 日志写 `.tmp/test-<时间>.log`，末行 `exit=N`。 |

密钥文件格式（自定，契约未规定）：`#` 开头为注释，其余恰好一行 base64；私钥是 32 字节种子，公钥是 32 字节 raw（同 `productionPublicKeyBase64` 的格式）。

校验口径照 `RulePackLoader.validate` 和 `RulePack` 的 Codable 定义：schema_version=1、规则 id 不重复、tier 只许 A/B、至少一条 `kind=primary` 且 https 的来源、必须有 `checked_on`；另外检查必填字段（含 `text`，App 里它不是可选项）、枚举值（kind、anchor、status、doc_type、event_kind、notice_category、来源 kind）、日期格式。比 App 更严的两处：`pack_version` 必须是 `yyyy.MM.dd-N` 形式；日期只收 `yyyy-MM-dd` 和 `yyyy-MM-ddTHH:mm:ssZ`。

## 3. 测试结果

`scripts/test_all.sh` 最后一次：**Ran 33 tests，OK，exit=0**（日志 `.tmp/test-20261127-190715.log`，.tmp 不进 git）。测试在 `.tmp/` 下的临时仓库里用临时生成的测试密钥跑，不碰真实 `v1/`。

- 往返（5 条）：签一次再验一次通过；归档与 live 文件逐字节相同；信封恰有 payload、signature 两个字段，payload 解码后与源文件字节相同，签名 64 字节；私钥种子不出现在 sign、gen_test_key 的输出里；测试密钥文件名与首行带 TEST ONLY、权限 0600、被 .gitignore 忽略；第二个更新版本号可继续签。
- 拒收（27 条，其中 7 条是跨语言核对后补的回归，见 §4）：改 payload 任意一个字节（首、中、尾加 20 个随机位置，共 23 处逐个翻转 1 位，全部拒）；改签名；另一把密钥签的；坏信封 4 种；版本不新（相同、同日更小序号、更早日期、更早年份，共 4 种，sign 与 validate 都拒，且已发布文件不变）；`--current` 版本检查；版本比较（`-10` 新于 `-9`）；C 档；缺 sources；sources 为空；只有 secondary；一手来源是 http；缺 checked_on；checked_on 为 null；规则 id 重复；schema_version=2；缺 text；anchor 枚举错；日期 2026-13-01；pack_version 格式错。其中校验内容类的用例（版本之外的 C 档、缺来源、缺核对日、重复 id 等）同时断言 validate 与 sign 都退出码 1、且没有写出 `v1/` 文件或存档；篡改、换钥、坏信封类用例断言 verify 退出码 1 并带「签名验证失败」等原因。
- 源文件（1 条）：仓库里的 `rules/rulepack.json` 通过校验（27 条规则）。

## 4. 跨语言核对（App 真实代码）

脚本在 `.tmp/xlang/`（`main.swift`、`parity.py`、编译产物），按要求不提交。做法：把 App 的 `RulePack.swift`、`RulePackLoader.swift` 原文件加上 `Core` 的 `Entities.swift`、`ModuleProtocols.swift` 一起 swiftc 编进一个命令行程序，所以跑的是 App 里真正的 `RulePackLoader.loadSigned` 和 CryptoKit `Curve25519.Signing.PublicKey.isValidSignature`，不是我重写的版本。（整个 Core 包在这台机器的 swiftc 下编不过，原因是宏插件服务器 `swift-plugin-server` 报 malformed response，所以只取了这两个文件；`Rules` 两个文件用到的只有这几个枚举和 `RuleSource`。）

用测试密钥签出的信封（pack_version 2026.11.25-1，29917 字节 payload）：

- `isValidSignature(签名, 原始 payload 字节)` = **true**；签名 64 字节。对 payload 的 base64 文本验 = false（符合契约：签的是原始字节）。
- `RulePackLoader.loadSigned` 通过：packVersion=2026.11.25-1，规则 27 条，sample=true。
- 负面：改 payload 一个字节 → `badSignature`；另一把密钥签 → `badSignature`；本地版本 2026.11.25-1 → `notNewer`；本地版本 2026.11.24-9 → 通过。
- 校验口径一致性（两个方向都测）：
  - 第一组：绕过 validate 直接签 11 种坏包（C 档、缺 sources、只有 secondary、http 一手来源、缺 checked_on、id 重复、schema_version=2、缺 text、anchor 非法、日期 2026-13-01、doc_type 非法）加 1 个正常包，Python 与 App 真代码 **12/12 一致**。App 返回 forbiddenTier、missingSource、missingCheckedOn、duplicateRuleID、unsupportedSchema、decode 等。
  - 第二组（找「Python 收而 App 拒」）：16 种边界探针。首轮发现 **4 类 Python 宽于 App**：primary 来源写 `HTTPS://`（App 按原样比 scheme，拒；Python `urlparse` 会转小写）、`generated_at` 含全角数字（`\d` 收，App 拒）、`rule_version` 或 `offsets_days` 超 Int64（App 拒）。已在 `rulepack.py` 收紧并各补回归测试（33 条里的 7 条）：数字只认 `[0-9]` 并整串匹配、一手来源必须字面 `https://` 开头且有主机、来源网址只收可打印 ASCII 无空白、整数限 Int64。收紧后复跑：**Python 收而 App 拒 = 0**，第一组仍 12/12 一致。
  - 仍存在的方向是 Python 更严于 App（可接受）：`generated_at` 带毫秒或秒为 60（App 收，这里拒）、网址含制表符或非 ASCII（App 收，这里拒）、`pack_version` 全角数字或尾换行（App 收，这里拒）。
  - App 收、Python 也收、但未限制的：网址含 `<`、引号（App 的 URL 解码接受）；`members` 为空数组。

## 5. 没做的事

- 没有生成生产密钥，`v1/` 里没有发布产物，`docs/PRODUCTION-KEY.md` 只写了步骤（其中生成片段我用临时目录实跑过：能生成、能签、能验、`O_EXCL` 拒绝覆盖，实跑文件已删）。
- 没有建 GitHub 仓库、没有 remote、没有 push；没有改 App 仓库，也没有替换 `productionPublicKeyBase64`。
- 规则内容没有核对或修改（`rules/rulepack.json` 与 App 内置包逐字节一致）。
- 没有写 CI；没有给私钥加口令保护（`sign.py` 读明文密钥文件，建议放加密卷，见 PRODUCTION-KEY.md）。
- 没有测 Pages 实际下载，因为没有远端。
- 没有测过 Python 与 Swift 在「非标准 JSON」上的差异（重复键、超大数字等）；Python 侧拒绝 BOM 和 NaN，其余按标准库行为。

## 6. 风险与要主控注意的点

1. **版本号与 App 内置包相同**：源文件版本是 `2026.11.25-1`，和 App 内置包一样；App 只收比本地新的包，所以首次真正发布前必须先升 `pack_version`（并更新 `generated_at`）。
2. **sample=true**：源文件带示例标记，validate 只给警告不拒（因为任务要求源文件不改），签出的包 App 会标「示例数据，未经核对」；正式发布前要去掉。
3. **旧公钥不可吊销**：App 写死一把公钥，换钥只能发新 App，详见 PRODUCTION-KEY.md 第 4 节；新旧 App 同时服务时可能需要 `v2/` 路径，这是 App 端要提前定的事。
4. **测试密钥产物别提交**：用测试密钥签会写进真实 `v1/`，README 已写明要删；仓库没有加自动防护（例如拒绝提交）。我开发时签过一次，已删除，未提交；`git ls-files` 里没有任何密钥或 `v1` 产物。
5. **日期与枚举的口径是对着 App 源码和实跑结果的**（16+12 种探针，见 §4）：App 以后若改了 `RulePack` 字段、枚举或校验，这里的 `rulepack.py` 要同步，建议 RP2 那边改 App 时同时提醒。
6. 偏离任务书之处：任务书没规定密钥文件格式和 `.pub` 文件，这里自定；`sign.py` 额外拒绝同版本重签存档；校验比 App 略严（pack_version 与日期格式）。没有改过任何已有测试（新仓库）。

最后一行：未检查项——Pages 下载、非标准 JSON 的 Python/Swift 差异、App 后续字段变更；主要风险是第 1、2 条（首次发布前必须升版本并去掉 sample）。
