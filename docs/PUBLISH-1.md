# PUBLISH-1：规则包首次公开发布（2026.11.28-1）

日期：2026-11-28（America/Los_Angeles）。

| 项 | 值 |
|---|---|
| 仓库 | [catoldcui/family-docs-rules](https://github.com/catoldcui/family-docs-rules)（公开，只推了 `main`） |
| Pages 地址 | [https://catoldcui.github.io/family-docs-rules/v1/rulepack.signed.json](https://catoldcui.github.io/family-docs-rules/v1/rulepack.signed.json) |
| 首版 | `pack_version` = `2026.11.28-1`，`generated_at` = `2026-11-28T21:43:00Z`，规则 27 条，`"sample": true` |
| 生产公钥（base64，32 字节 raw） | `H9+KEvCvH3+6+zWVYA+PNVQJbMM37y8gGu9CF9o7j70=` |
| 公钥指纹（SHA-256） | `16042fca97605c0e28dad5103bb3885feae3fed7a14ef24e95a63389c88f9629` |
| 签名信封 SHA-256 | `4b9f0be3459407b5f32d9f442c6d91f075b9171d39d8f2c9b1ba985e5268b655`（40019 字节） |
| 发布提交 | `d3a010d`（`v1/rulepack.signed.json` 与 `v1/archive/2026.11.28-1.signed.json`） |

这份记录随仓库公开，所以只写公钥和指纹，不写私钥、口令或个人信息。

## 1. 公开前的仓库审查

审查范围：`git ls-files`，以及 `git log --all -p` 的全部历史。

- 搜索了私钥格式（`BEGIN ... PRIVATE KEY`、`ssh-ed25519` 等）、各家令牌前缀、`token`、`secret`、`password`、`api key`、口令和密码字样、邮箱、证件号格式（A 号、USCIS 收据号、SSN、护照号），以及 32 字节 base64 串。
  命中的只有文档里讲「口令另存密码管理器」「私钥建议放加密卷」的两句说明，没有任何密钥、令牌、证件号或真实收据号。
- `.devkeys/`、`.tmp/`、`.venv/`、`__pycache__/` 都在 `.gitignore` 里，`git check-ignore` 确认会被忽略。审查时历史里出现过的路径只有 13 个源文件，这几个目录从没进过历史。
- `RP1-REPORT.md` 里只出现本机用户名所在的仓库路径。
- **提交作者**：原来的全部提交都署着真实姓名和个人邮箱。用户决定先改成 GitHub 隐私邮箱再推送。做法如下：
  1. 建本地备份分支 `backup/pre-noreply` 保存原历史。这个分支只留在本地，不推送。
  2. 在本仓库内（不改全局 git 配置）把 `user.name` / `user.email` 设成 `catoldcui` / `catoldcui@users.noreply.github.com`。
  3. 用 `git rebase -r --root --exec 'git commit --amend --no-edit --reset-author'` 改写全部提交。
  4. 核对结果：14 个提交的作者和提交者全是 `catoldcui <catoldcui@users.noreply.github.com>`；`git diff backup/pre-noreply main` 为空；14 个提交的内容树和提交说明逐个与备份一致。
  副作用：作者时间被重置成改写时刻。之后的新提交也用这组身份。
- 推送前又查了一次：用户站点 `catoldcui.github.io` 没有设自定义域名（`cname` 为 null），项目 Pages 不会被重定向到别的主机。App 不跟去别的主机的重定向，所以这一项必须查。

## 2. 首版内容

- `pack_version` 从 `2026.11.25-1` 升到 `2026.11.28-1`。App 所有分支内置包的版本都是 `2026.11.25-1`，首版比它新，App 才会采用。`generated_at` 一并更新。规则内容没有改。
- **保留 `"sample": true`**：规则内容还没有逐条对一手来源核对，这个标记如实记录了这一点。逐条核对完成后，再发一版去掉标记的包（版本号继续升）。
  **更正一个前提**：任务书写的是「App 会如实标『示例数据，未经核对』」，但 App 按用户 2026-11-25、11-26 的要求已经不在界面上显示这句（App 仓库 `Packages/WidgetViews/Sources/WidgetViews/WidgetViews.swift:71` 有注释，`scan-personal.sh` 也查这句在界面上 0 处）。
  标记只留在数据里（`RulePack.isSample`、`WidgetContent.isSample`）。所以 App 采用首版后，界面上看不出它是示例数据。
  首版源文件和 App 内置包相比，只有 `pack_version`、`generated_at` 两行不同，其余逐字节相同（已用 `cmp` 核对）。所以用户看到的规则内容和现在一样。
  本仓库 README「怎么改规则」第 4 条和 `validate.py` 的警告文字里也有「App 会标示例」的说法，是之前写的，这次没改。
- `python3 scripts/validate.py`：通过，打印 `pack_version=2026.11.28-1，规则 27 条`，同时有一条 `sample=true` 的警告，这是预期的。
- `scripts/test_all.sh`：38 条全过（日志在 `.tmp/` 下，不进 git）。
  升版本时发现有两条测试把源文件版本写死成 `2026.11.25-1`：`test_verify_current_version_check` 和 `test_next_version_accepted_after_first`。
  现在测试的临时仓库会把源文件版本固定成 `TEST_BASE_VERSION = "2026.11.25-1"`，源文件以后再升版本，这两条也不会失败。断言本身没有放宽。
- 另加了 `.nojekyll`，让 Pages 原样提供文件，不经 Jekyll 处理。

## 3. 生产密钥

**和 `docs/PRODUCTION-KEY.md` 第 1 节的差别（用户的决定）**：文档原本写的是在一台离线电脑上生成并保管私钥。用户决定改为放在本机（联网的开发 Mac）上的加密磁盘映像里。
这个映像由用户本人创建、设口令、挂载，口令只有用户自己知道；签名完毕后卸下。文档的操作步骤保留原样，没有改。

- 加密核对：`hdiutil info` 里，挂在 `/Volumes/FamilyDocsRuleKey` 的设备 `/dev/disk7s1` 对应的镜像是 `rulepack-key.dmg`，这一条的 `image-encrypted : TRUE`。
  `diskutil info /Volumes/FamilyDocsRuleKey` 显示 `Encrypted: No`、`FileVault: No`，因为加密做在磁盘映像这一层，不在卷里的 APFS 上，以 `hdiutil info` 为准。
- 生成：按第 1 节的代码，用 `O_EXCL` 写私钥 `rulepack-prod.key`（权限 `-rw-------`，即 600）和公钥 `rulepack-prod.pub`，两个文件都只在加密卷里。
  屏幕上只打印了公钥和指纹，私钥没有打印、复制或移动，也没进 git、云盘或聊天。
- 指纹：脚本里算了一次；之后又用第 1 节的命令从 `.pub` 文件重算一次，两次都是 `16042fca97605c0e28dad5103bb3885feae3fed7a14ef24e95a63389c88f9629`。
- 自检：在 `.tmp/` 下建临时目录，放进与 `rules/rulepack.json` 逐字节相同的副本，用生产私钥签一次（`sign.py --root`），再用生产公钥验，通过。
  用测试公钥 `.devkeys/TEST-ONLY.pub` 验同一份，返回「签名验证失败」。临时目录用完已删。
  自检没有签任何别的版本或内容，所以不存在第二份 App 会接受的包。

## 4. 签名与验签

- `python3 scripts/sign.py --key /Volumes/FamilyDocsRuleKey/rulepack-prod.key`：通过，写出 `v1/rulepack.signed.json` 和 `v1/archive/2026.11.28-1.signed.json`，两个文件逐字节相同。
- `verify.py --pubkey <生产公钥>`：`验签通过：pack_version=2026.11.28-1，规则 27 条`；加上 `--current 2026.11.25-1`（模拟 App 内置包）也通过。
- `verify.py --pubkey .devkeys/TEST-ONLY.pub`：拒绝，返回「签名验证失败」。
- 正式信封与自检签出的信封逐字节相同（Ed25519 是确定性签名，内容和私钥相同，签名就相同）。

## 5. GitHub 仓库与 Pages

- `gh repo create catoldcui/family-docs-rules --public`：没有加任何协作者，协作者列表里只有仓库所有者本人。
- 加 remote `origin`（`https://github.com/catoldcui/family-docs-rules.git`），只推了 `main`。备份分支 `backup/pre-noreply` 没有推。
- 用 `gh api -X POST repos/catoldcui/family-docs-rules/pages` 开启 Pages，source 为 `main` 分支根目录 `/`，`https_enforced: true`；首次构建 `built`，对应提交 `d3a010d`。
- 线上验签：用 curl 下载上面的地址到 `.tmp/`，没有加 `-L`，不跟重定向。
  - 响应：`http=200`，`url_effective` 就是原地址，`redirect_url` 为空，`content_type=application/json; charset=utf-8`，40019 字节。
  - 下载的文件与 `v1/rulepack.signed.json` 逐字节相同（`cmp`），SHA-256 同上表。
  - `verify.py --pubkey <生产公钥> --current 2026.11.25-1`：验签通过。
  - 临时文件用完已删。

## 6. 加密卷与私钥备份

- 签名完成后，用户要先把私钥另存一份到自己的密码管理器。这一步由用户本人执行，我没有接触密码管理器，也没有运行它的命令行工具。所以签完没有立刻卸卷。
- 私钥另存 1Password 由用户本人完成。
- 卸卷：2026-11-28 15:39（America/Los_Angeles）执行 `hdiutil detach /Volumes/FamilyDocsRuleKey`，返回 `"disk6" ejected.`。
  之后 `ls /Volumes/` 里已经没有 FamilyDocsRuleKey，`hdiutil info` 里也没有 `rulepack-key.dmg`。
- **提醒用户**：把 `~/.familydocs-signing/rulepack-key.dmg` 再拷一份到外置盘，和本机分开存放（见 `docs/PRODUCTION-KEY.md` 第 2 节：至少两份、两个物理位置）。
  拷完后挂上备份那份，用里面的私钥签一份测试内容再验一次（照第 3 节的自检做法），确认备份可用。
  私钥丢了又没有备份，就再也发不了规则更新，只能换钥再发一版新 App。

## 7. App 侧

App 仓库（本机，无远端）分支 `ui/rulepack-prod` 做了这些：地址的 owner 填成 `catoldcui`，`productionPublicKeyBase64` 填成上面的公钥，测试钉住公钥指纹，并用线上首版的副本验签。
详见 App 仓库 `docs/ui/RULEPACK-PROD.md`。App 分支没有合并，也没有推送。

## 8. 没做的事与风险

- 规则内容没有逐条对一手来源核对（所以保留 sample）。
- 私钥放在联网的开发机上（加密映像，平时卸下），这是用户的选择，暴露面比离线机大。挂载期间，本机上以当前用户身份运行的程序都能读到私钥。所以要尽快卸卷，只在签名时挂上。
- 旧公钥无法远程吊销，换钥只能发新 App（`docs/PRODUCTION-KEY.md` 第 4 节）。
- 带这把公钥的 App 版本还没有发布，所以眼下线上的包只有本机开发构建才会去取。
