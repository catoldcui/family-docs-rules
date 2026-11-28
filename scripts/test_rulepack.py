"""规则仓库测试：全部在 .tmp/ 下的临时仓库里跑，不碰真实 v1/，密钥用临时生成的测试密钥。

运行：scripts/test_all.sh（日志写 .tmp/）
"""
import base64
import copy
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import rulepack as rp  # noqa: E402

TMP_BASE = REPO / ".tmp"
TEST_BASE_VERSION = "2026.11.25-1"

# 重复键样本（RV4 M2）。App 的 RulePackUpdateTests.swift 里有同一张表（duplicateKeyCases）：名字、位置、插入内容、
# 结论（全拒）两边一致，要一起改。基底是 rules/rulepack.json 原文（和 App 内置包逐字节相同），版本号改成 2026.11.28-1；
# 位置：依次找到路径上的字符串，在其后第一个 { 后面插入；() 是顶层那个 {。16、17 号即 RV4 §6 表里的样本。
DUPLICATE_KEY_CASES = [
    ("16 顶层 pack_version 写两次", (), '"pack_version": "2099.01.01-1", '),
    ("17 A-01 的 offsets_days 写两次", ('"rules"',), '"offsets_days": [-1], '),
    ("蛇形和驼峰各一个", (), '"packVersion": "2099.01.01-1", '),
    ("全大写", (), '"PACK_VERSION": "2099.01.01-1", '),
    ("键里用转义", (), '"pack\\u005fversion": "2099.01.01-1", '),
    ("applies_to 里 members 写两次", ('"rules"', '"applies_to"'), '"members": ["all"], '),
    ("多语言文字里 en 写两次", ('"rules"', '"title"'), '"en": "x", '),
    ("非 ASCII 键", (), '"caf\\u00e9": 1, '),
]
# 别名键（RV4 M2 第二部分）：不重复，只是写法不规范。这里拒签；App 用显式 CodingKeys 只认规范写法，当不认识的键忽略，
# 解出来的值和不加这个键时一样。App 的 RulePackUpdateTests.swift 里有同一张表（aliasKeyCases），要一起改。
ALIAS_KEY_CASES = [
    ("驼峰写的可选字段", ('"rules"',), '"anchorOffsetYears": 5, '),
    ("applies_to 里大小写混写", ('"rules"', '"applies_to"'), '"event_Kind": "interview", '),
    ("双下划线", ('"rules"',), '"effective__from": "2026-01-01", '),
    ("顶层驼峰的不认识字段", (), '"generatedBy": "x", '),
]
# 放进字符串值里不算重复键（两边都要收）
DUPLICATE_KEY_LOOKALIKE_VALUE = '{"a":1,"a":2} \\"pack_version\\" \\u005f'


def duplicate_key_base(text):
    return re.sub(r'"pack_version": "[^"]*"', '"pack_version": "2026.11.28-1"', text, count=1)


def insert_after_brace(text, path, snippet):
    i = 0
    for anchor in path:
        i = text.index(anchor, i)
    i = text.index("{", i) + 1
    return text[:i] + snippet + text[i:]


def run(script, *args, check=None):
    p = subprocess.run([sys.executable, str(HERE / script), *map(str, args)], capture_output=True, text=True)
    if check is not None:
        assert p.returncode == check, f"{script} {args} 退出码 {p.returncode}\n{p.stdout}\n{p.stderr}"
    return p


class Base(unittest.TestCase):
    def setUp(self):
        TMP_BASE.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="t-", dir=TMP_BASE))
        (self.root / "rules").mkdir()
        shutil.copy(REPO / "rules/rulepack.json", self.root / "rules/rulepack.json")
        self.src = self.root / "rules/rulepack.json"
        # 源文件每次发布都会升版本；临时仓库里固定成 TEST_BASE_VERSION，下面写死的版本号都以它为基准
        self.src.write_text(re.sub(r'"pack_version": "[^"]*"', f'"pack_version": "{TEST_BASE_VERSION}"',
                                   self.src.read_text(), count=1))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        run("gen_test_key.py", "--root", self.root, check=0)
        self.key = self.root / ".devkeys/TEST-ONLY.key"
        self.pub = self.root / ".devkeys/TEST-ONLY.pub"

    def pack(self):
        return json.loads(self.src.read_text())

    def write_pack(self, pack):
        self.src.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n")

    def sign(self, key=None):
        return run("sign.py", "--key", key or self.key, "--root", self.root)

    def live(self):
        return self.root / "v1/rulepack.signed.json"

    def verify(self, file=None, pub=None, *extra):
        return run("verify.py", "--pubkey", pub or self.pub, *(["--current", extra[0]] if extra else []),
                   *( [file] if file else [self.live()]))


class SignVerify(Base):
    def test_sign_then_verify(self):
        p = self.sign()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(self.live().exists())
        ver = self.pack()["pack_version"]
        self.assertEqual(self.live().read_bytes(), (self.root / f"v1/archive/{ver}.signed.json").read_bytes())
        v = self.verify()
        self.assertEqual(v.returncode, 0, v.stderr)
        self.assertIn(f"pack_version={ver}", v.stdout)
        self.assertIn(f"规则 {len(self.pack()['rules'])} 条", v.stdout)

    def test_envelope_shape_matches_contract(self):
        self.sign()
        env = json.loads(self.live().read_text())
        self.assertEqual(set(env), {"payload", "signature"})
        # payload 是源文件原始字节的 base64；签名 64 字节
        self.assertEqual(base64.b64decode(env["payload"], validate=True), self.src.read_bytes())
        self.assertEqual(len(base64.b64decode(env["signature"], validate=True)), 64)

    def test_private_key_never_printed(self):
        seed = [l for l in self.key.read_text().splitlines() if not l.startswith("#")][0]
        p = self.sign()
        self.assertNotIn(seed, p.stdout + p.stderr)
        g = run("gen_test_key.py", "--root", self.root, "--force")
        self.assertNotIn(seed, g.stdout + g.stderr)
        new_seed = [l for l in self.key.read_text().splitlines() if not l.startswith("#")][0]
        self.assertNotIn(new_seed, g.stdout + g.stderr)

    def test_test_key_files_marked_and_ignored(self):
        self.assertIn("TEST-ONLY", self.key.name)
        self.assertTrue(self.key.read_text().startswith("# TEST ONLY"))
        self.assertTrue(self.pub.read_text().startswith("# TEST ONLY"))
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        for rel in (".devkeys/TEST-ONLY.key", ".tmp/x"):
            r = subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", rel])
            self.assertEqual(r.returncode, 0, f"{rel} 没被 .gitignore 忽略")

    def test_next_version_accepted_after_first(self):
        self.sign()
        p = self.pack()
        p["pack_version"] = "2026.11.25-2"
        self.write_pack(p)
        s = self.sign()
        self.assertEqual(s.returncode, 0, s.stderr)
        self.assertEqual(self.verify().returncode, 0)
        self.assertTrue((self.root / "v1/archive/2026.11.25-2.signed.json").exists())
        self.assertTrue((self.root / "v1/archive/2026.11.25-1.signed.json").exists())


class Rejections(Base):
    def assertRejected(self, p, msg=None):
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        if msg:
            self.assertIn(msg, p.stderr)

    def test_tampered_payload_any_byte(self):
        self.sign()
        env = json.loads(self.live().read_text())
        payload = base64.b64decode(env["payload"])
        rng = random.Random(1)
        idxs = [0, len(payload) // 2, len(payload) - 1] + [rng.randrange(len(payload)) for _ in range(20)]
        bad = self.root / "tampered.json"
        for i in idxs:
            b = bytearray(payload)
            b[i] ^= 0x01
            bad.write_text(json.dumps({"payload": base64.b64encode(bytes(b)).decode(), "signature": env["signature"]}))
            self.assertRejected(self.verify(bad), "签名验证失败")

    def test_tampered_signature(self):
        self.sign()
        env = json.loads(self.live().read_text())
        sig = bytearray(base64.b64decode(env["signature"]))
        sig[10] ^= 0x01
        bad = self.root / "badsig.json"
        bad.write_text(json.dumps({"payload": env["payload"], "signature": base64.b64encode(bytes(sig)).decode()}))
        self.assertRejected(self.verify(bad), "签名验证失败")

    def test_signed_by_other_key(self):
        run("gen_test_key.py", "--root", self.root, "--name", "TEST-ONLY-other", check=0)
        other = self.root / ".devkeys/TEST-ONLY-other.key"
        self.assertEqual(self.sign(other).returncode, 0)
        # 用另一把的公钥验：通过；用原来那把的公钥验：拒绝
        self.assertEqual(self.verify(pub=self.root / ".devkeys/TEST-ONLY-other.pub").returncode, 0)
        self.assertRejected(self.verify(), "签名验证失败")

    def test_malformed_envelope(self):
        for text in ("not json", "{}", '{"payload":"!!!","signature":"AA=="}',
                     json.dumps({"payload": "e30=", "signature": base64.b64encode(b"x" * 63).decode()})):
            f = self.root / "env.json"
            f.write_text(text)
            self.assertRejected(self.verify(f))

    def test_version_not_newer(self):
        self.sign()
        before = self.live().read_bytes()
        for ver in ("2026.11.25-1", "2026.11.25-0", "2026.11.24-9", "2025.12.31-99"):
            p = self.pack()
            p["pack_version"] = ver
            self.write_pack(p)
            self.assertRejected(self.sign(), "不比已发布的")
            self.assertRejected(run("validate.py", "--root", self.root), "不比已发布的")
        self.assertEqual(self.live().read_bytes(), before, "被拒后已发布文件不应变")

    def test_verify_current_version_check(self):
        self.sign()
        self.assertRejected(self.verify(None, None, "2026.11.25-1"), "不比本地的")
        self.assertRejected(self.verify(None, None, "2026.12.01-1"), "不比本地的")
        self.assertEqual(self.verify(None, None, "2026.11.24-9").returncode, 0)

    def test_version_compare_matches_app_cases(self):
        # 同 App 的 isNewer 注释里的例子，外加补零
        self.assertTrue(rp.is_newer("2026.11.20-2", "2026.11.20-1"))
        self.assertTrue(rp.is_newer("2026.11.20-1", "2026.10.04-9"))
        self.assertTrue(rp.is_newer("2026.11.20-10", "2026.11.20-9"))  # 逐段数字比较，不是字符串比较
        self.assertFalse(rp.is_newer("2026.11.20-1", "2026.11.20-1"))

    def check_bad_pack(self, mutate, msg):
        p = self.pack()
        mutate(p)
        self.write_pack(p)
        self.assert_validate_and_sign_rejected(msg)

    def assert_validate_and_sign_rejected(self, msg):
        for run_it in (lambda: run("validate.py", "--root", self.root), lambda: self.sign()):
            r = run_it()
            self.assertRejected(r, msg)
        self.assertFalse(self.live().exists(), "校验不过不应写出已发布文件")
        self.assertFalse((self.root / "v1/archive").exists() and any((self.root / "v1/archive").iterdir()))

    # ---- 重复键（RV4 M2）：签名前就拒，不挑一个用 ----
    def test_duplicate_keys_rejected_before_signing(self):
        base = duplicate_key_base(self.src.read_text())
        for name, path, snippet in DUPLICATE_KEY_CASES:
            with self.subTest(name):
                self.src.write_text(insert_after_brace(base, path, snippet))
                self.assert_validate_and_sign_rejected("非 ASCII" if "非 ASCII" in name else "重复键")

    def test_alias_keys_rejected_before_signing(self):
        base = duplicate_key_base(self.src.read_text())
        for name, path, snippet in ALIAS_KEY_CASES:
            with self.subTest(name):
                self.src.write_text(insert_after_brace(base, path, snippet))
                self.assert_validate_and_sign_rejected("不是规范 snake_case")

    def test_language_codes_in_text_dicts_are_not_struct_keys(self):
        # 多语言文字的键是语言代码，带大写和连字符（zh-Hans），照收
        p = self.pack()
        p["rules"][0]["title"]["pt-BR"] = "x"
        self.write_pack(p)
        r = run("validate.py", "--root", self.root)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_duplicate_key_lookalikes_still_accepted(self):
        # 不同对象里的同名键（每条规则都有 id、title）和字符串值里像重复键的内容，都不算重复
        p = self.pack()
        p["pack_version"] = "2026.11.28-1"
        p["rules"][0]["title"]["en"] = DUPLICATE_KEY_LOOKALIKE_VALUE
        self.write_pack(p)
        self.assertEqual(run("validate.py", "--root", self.root).returncode, 0)
        s = self.sign()
        self.assertEqual(s.returncode, 0, s.stderr)
        self.assertEqual(self.verify().returncode, 0)

    def test_duplicate_key_in_envelope_rejected(self):
        self.sign()
        text = self.live().read_text()
        bad = self.root / "dup-envelope.json"
        bad.write_text(insert_after_brace(text, (), f'"payload": "{json.loads(text)["payload"]}", '))
        self.assertRejected(self.verify(bad), "重复键")

    def test_tier_c(self):
        self.check_bad_pack(lambda p: p["rules"][3].update(tier="C"), "档位")

    def test_missing_sources(self):
        self.check_bad_pack(lambda p: p["rules"][2].pop("sources"), "缺少一手来源")

    def test_empty_sources(self):
        self.check_bad_pack(lambda p: p["rules"][2].update(sources=[]), "缺少一手来源")

    def test_only_secondary_source(self):
        def m(p):
            for s in p["rules"][2]["sources"]:
                s["kind"] = "secondary"
        self.check_bad_pack(m, "缺少一手来源")

    def test_primary_source_not_https(self):
        def m(p):
            for s in p["rules"][2]["sources"]:
                s["url"] = s["url"].replace("https://", "http://")
        self.check_bad_pack(m, "缺少一手来源")

    def test_missing_checked_on(self):
        self.check_bad_pack(lambda p: p["rules"][5].pop("checked_on"), "缺少核对日")

    def test_null_checked_on(self):
        self.check_bad_pack(lambda p: p["rules"][5].update(checked_on=None), "缺少核对日")

    def test_duplicate_rule_id(self):
        self.check_bad_pack(lambda p: p["rules"].append(copy.deepcopy(p["rules"][0])), "重复")

    def test_unsupported_schema(self):
        self.check_bad_pack(lambda p: p.update(schema_version=2), "schema_version")

    def test_missing_text_field(self):
        # App 的 PackRule.text 不是可选项，缺了 App 解码失败
        self.check_bad_pack(lambda p: p["rules"][0].pop("text"), "缺少字段 text")

    def test_bad_enum(self):
        self.check_bad_pack(lambda p: p["rules"][0].update(anchor="doc.expiry"), "anchor")

    def test_bad_date(self):
        self.check_bad_pack(lambda p: p["rules"][0].update(checked_on="2026-13-01"), "日期格式")

    def test_bad_pack_version_format(self):
        self.check_bad_pack(lambda p: p.update(pack_version="v2"), "pack_version")


    # 下面几条是跨语言核对时发现「Python 收而 App 拒」后补的回归（App 真代码的判定见 RP1-REPORT §4）
    def test_uppercase_https_scheme_is_not_primary(self):
        def m(p):
            for s in p["rules"][2]["sources"]:
                s["url"] = s["url"].replace("https://", "HTTPS://")
        self.check_bad_pack(m, "缺少一手来源")

    def test_fullwidth_digits_in_datetime(self):
        self.check_bad_pack(lambda p: p.update(generated_at="\uff122026-11-26T00:18:00Z"), "日期格式")

    def test_fullwidth_digits_in_pack_version(self):
        self.check_bad_pack(lambda p: p.update(pack_version="\uff122026.11.25-2"), "pack_version")

    def test_pack_version_trailing_newline(self):
        self.check_bad_pack(lambda p: p.update(pack_version="2026.11.25-2\n"), "pack_version")

    def test_integer_beyond_int64(self):
        self.check_bad_pack(lambda p: p["rules"][0].update(rule_version=2**70), "rule_version")

    def test_offsets_beyond_int64(self):
        self.check_bad_pack(lambda p: p["rules"][0].update(offsets_days=[2**70]), "offsets_days")

    def test_url_with_whitespace_or_non_ascii(self):
        extra = {"title": "x", "kind": "secondary", "checked_on": "2026-11-25"}
        self.check_bad_pack(lambda p: p["rules"][2]["sources"].append({**extra, "url": "https://a.b/\tc"}), "网址")


class Source(unittest.TestCase):
    def test_committed_source_validates(self):
        p = run("validate.py", "--root", REPO, "--no-live-check")
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
