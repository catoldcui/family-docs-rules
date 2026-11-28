"""规则包的共用函数：校验、版本比较、信封读写。

校验口径照 App 的 RulePackLoader.validate 和 RulePack 的 Codable 定义
（family-docs-ios: Packages/Rules/Sources/Rules/RulePack.swift、RulePackLoader.swift）。
App 会拒的这里都拒；这里可以比 App 更严（版本号格式、日期格式），不可以更松。
"""
import base64
import binascii
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
SUPPORTED_SCHEMA = 1
LIVE_REL = Path("v1/rulepack.signed.json")
SOURCE_REL = Path("rules/rulepack.json")

# 枚举取值来自 Core/Entities.swift 与 RulePack.swift 的 rawValue
RULE_KINDS = {"date", "event", "one_time"}
RULE_STATUS = {"active", "suspended"}
ANCHORS = {"doc.expires_on", "event.date", "member.birth_date", "none"}
SOURCE_KINDS = {"primary", "secondary"}
DOC_TYPES = {"passport", "visa", "i94", "ead", "advanceParole", "greenCard", "birthCertificate",
             "marriageCertificate", "medicalExam", "vaccinationRecord", "approvalNotice", "other"}
EVENT_KINDS = {"userDate", "priorityDate", "noticeDeadline", "interview", "biometrics", "addressChange", "other"}
NOTICE_CATEGORIES = {"receipt", "biometrics", "cardMailed", "approval", "rfe", "noid", "denial", "interview", "unknown"}

# 只认 ASCII 数字、整串匹配：\d 会收全角数字，$ 会放过结尾换行，两者 App 的解码器口径都不同
_VERSION_RE = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}-[0-9]+")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_DATETIME_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_MONTH_RE = re.compile(r"[0-9]{4}-[0-9]{2}")
# 结构对象的键：规范 snake_case，小写字母开头，只许小写字母、数字和单个下划线（见 _check_keys）
_KEY_RE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
INT64_MAX = 2**63 - 1


class RulePackError(Exception):
    """校验不通过。args[0] 是人能读的原因。"""


# ---------- 版本 ----------

def version_parts(v: str) -> list:
    return [int(x) for x in re.findall(r"[0-9]+", v)]


def is_newer(a: str, b: str) -> bool:
    """a 是否比 b 新：按数字段逐段比较，短的补 0（同 RulePack.isNewer）。"""
    pa, pb = version_parts(a), version_parts(b)
    for i in range(max(len(pa), len(pb))):
        x = pa[i] if i < len(pa) else 0
        y = pb[i] if i < len(pb) else 0
        if x != y:
            return x > y
    return False


# ---------- 读文件 ----------

def read_json_bytes(raw: bytes):
    """严格 UTF-8（不带 BOM）解析；拒绝 NaN/Infinity 等非标准字面量；拒绝重复键（口径见 _reject_duplicate_keys）。"""
    if raw.startswith(b"\xef\xbb\xbf"):
        raise RulePackError("规则包不能带 UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
        return json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_reject_duplicate_keys)
    except (UnicodeDecodeError, ValueError) as e:
        raise RulePackError(f"不是合法的 UTF-8 JSON：{e}")


def _reject_constant(name):
    raise ValueError(f"不允许 {name}")


def _reject_duplicate_keys(pairs):
    """每一层对象都查：信封、包顶层、规则、applies_to、来源、bulletin、多语言文字。重复就拒，不挑一个用。

    json.loads 遇到重复键取后一个，App 的 JSONDecoder 取前一个，签名人看到的和设备上用的会不一样（RV4 M2）。
    「重复」按 App 的口径：App 解码用 convertFromSnakeCase，pack_version、packVersion、PACK_VERSION、pack__version
    都落到同一个字段，所以去掉下划线、转小写后相同就算重复；键里的转义（\\u005f）先按 JSON 解开再比。
    键必须是 ASCII：Swift 比字符串按 Unicode 规范等价，非 ASCII 的键（如开尔文符号和 K）可能被并成同一个。
    同 App 的 RulePackLoader.rejectDuplicateKeys，两边口径要一起改。
    """
    seen = {}
    for k, _ in pairs:
        if not k.isascii():
            raise RulePackError(f"键 {k!r} 含非 ASCII 字符（App 可能把它和别的键当成同一个）")
        folded = k.replace("_", "").lower()
        if folded in seen:
            raise RulePackError(f"重复键：{seen[folded]!r} 和 {k!r} 在 App 里是同一个键")
        seen[folded] = k
    return dict(pairs)


# ---------- 字段检查小工具 ----------

def _need(obj, key, typ, where):
    if not isinstance(obj, dict) or key not in obj:
        raise RulePackError(f"{where} 缺少字段 {key}")
    v = obj[key]
    if v is None:
        raise RulePackError(f"{where}.{key} 不能为 null")
    if typ is int:
        ok = isinstance(v, int) and not isinstance(v, bool) and abs(v) <= INT64_MAX  # App 的 Int 是 64 位
    elif typ is bool:
        ok = isinstance(v, bool)
    else:
        ok = isinstance(v, typ)
    if not ok:
        raise RulePackError(f"{where}.{key} 类型不对，应为 {typ.__name__}")
    return v


def _opt(obj, key, typ, where):
    if key not in obj or obj[key] is None:
        return None
    return _need(obj, key, typ, where)


def _check_keys(obj, where):
    """结构对象（包、bulletin、来源、规则、applies_to）的键必须是规范 snake_case，否则拒签（RV4 M2 别名键）。

    App 用显式 CodingKeys 只认 pack_version 这种写法；packVersion、PACK_VERSION、pack__version、event_Kind 这类写法
    这里读不到（_need 只按规范名取），App 也当不认识的键忽略。不许它们进签名的包，免得以为改了其实没改，或者 App 哪天又换回
    按规则转换键名时读到这里没校验过的值。多语言文字（title、text、change_note）的键是语言代码（zh-Hans），不在此列。
    """
    if isinstance(obj, dict):
        for k in obj:
            if not _KEY_RE.fullmatch(k):
                raise RulePackError(f"{where} 的键 {k!r} 不是规范 snake_case（只许小写字母、数字和单个下划线）")


def _check_date(s, where, allow_datetime):
    if _DATE_RE.fullmatch(s):
        try:
            date.fromisoformat(s)
            return
        except ValueError:
            pass
    elif allow_datetime and _DATETIME_RE.fullmatch(s):
        try:
            datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")
            return
        except ValueError:
            pass
    want = "yyyy-MM-dd 或 yyyy-MM-ddTHH:mm:ssZ" if allow_datetime else "yyyy-MM-dd"
    raise RulePackError(f"{where} 日期格式不对（要 {want}）：{s!r}")


def _check_str_dict(d, where, require_nonempty):
    if not isinstance(d, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in d.items()):
        raise RulePackError(f"{where} 必须是 字符串到字符串 的对象")
    if require_nonempty and not d:
        raise RulePackError(f"{where} 不能为空")


def _check_source(s, where):
    _check_keys(s, where)
    _need(s, "title", str, where)
    url = _need(s, "url", str, where)
    kind = _need(s, "kind", str, where)
    if kind not in SOURCE_KINDS:
        raise RulePackError(f"{where}.kind 不认识：{kind!r}")
    _check_date(_need(s, "checked_on", str, where), f"{where}.checked_on", False)
    if not url or not url.isascii() or not url.isprintable() or " " in url:
        raise RulePackError(f"{where}.url 不是合法网址（只收可打印 ASCII，无空白）：{url!r}")


def _is_https_primary(s):
    if not isinstance(s, dict) or s.get("kind") != "primary":
        return False
    url = s.get("url", "")
    # App 比较的是原样的 scheme == "https"；urlparse 会把 HTTPS 转小写，所以先要求字面小写前缀
    return isinstance(url, str) and url.startswith("https://") and bool(urlparse(url).hostname)


# ---------- 规则包校验 ----------

def validate_pack(pack) -> list:
    """校验规则包对象。出错抛 RulePackError；通过则返回警告列表（不阻止签名）。"""
    warnings = []
    if not isinstance(pack, dict):
        raise RulePackError("规则包顶层必须是 JSON 对象")
    _check_keys(pack, "包")
    schema = _need(pack, "schema_version", int, "包")
    if schema != SUPPORTED_SCHEMA:
        raise RulePackError(f"schema_version 是 {schema}，App 只支持 {SUPPORTED_SCHEMA}")
    ver = _need(pack, "pack_version", str, "包")
    if not _VERSION_RE.fullmatch(ver):
        raise RulePackError(f"pack_version 格式要像 2026.11.20-1：{ver!r}")
    _check_date(_need(pack, "generated_at", str, "包"), "generated_at", True)
    _need(pack, "rules", list, "包")
    if _opt(pack, "sample", bool, "包"):
        warnings.append("sample=true：App 会在界面标「示例数据，未经核对」，正式发布前应去掉")
    if _opt(pack, "bulletin", dict, "包") is not None:
        _check_bulletin(pack["bulletin"])
    seen = set()
    for i, rule in enumerate(pack["rules"]):
        rid = rule.get("id") if isinstance(rule, dict) else None
        where = f"规则[{i}]" + (f" {rid}" if isinstance(rid, str) else "")
        _check_rule(rule, where)
        if rule["id"] in seen:
            raise RulePackError(f"规则 id 重复：{rule['id']}")
        seen.add(rule["id"])
    known = {"schema_version", "pack_version", "generated_at", "sample", "bulletin", "rules"}
    for k in pack:
        if k not in known:
            warnings.append(f"包里有 App 不认识的字段 {k}（会被忽略）")
    return warnings


def _check_bulletin(b):
    where = "bulletin"
    _check_keys(b, where)
    month = _need(b, "month", str, where)
    if not _MONTH_RE.fullmatch(month):
        raise RulePackError(f"bulletin.month 要 yyyy-MM：{month!r}")
    for k in ("filing_chart", "final_action", "dates_for_filing"):
        _opt(b, k, str, where)
    for j, s in enumerate(_need(b, "sources", list, where)):
        _check_source(s, f"bulletin.sources[{j}]")


def _check_rule(rule, where):
    if not isinstance(rule, dict):
        raise RulePackError(f"{where} 必须是对象")
    _check_keys(rule, where)
    _need(rule, "id", str, where)
    _need(rule, "rule_version", int, where)
    kind = _need(rule, "kind", str, where)
    if kind not in RULE_KINDS:
        raise RulePackError(f"{where}.kind 不认识：{kind!r}")
    tier = _need(rule, "tier", str, where)
    applies = _need(rule, "applies_to", dict, where)
    anchor = _need(rule, "anchor", str, where)
    if anchor not in ANCHORS:
        raise RulePackError(f"{where}.anchor 不认识：{anchor!r}")
    offsets = _need(rule, "offsets_days", list, where)
    if not all(isinstance(x, int) and not isinstance(x, bool) and abs(x) <= INT64_MAX for x in offsets):
        raise RulePackError(f"{where}.offsets_days 必须全是整数")
    status = _need(rule, "status", str, where)
    if status not in RULE_STATUS:
        raise RulePackError(f"{where}.status 不认识：{status!r}")
    # App 的 PackRule.text 不是可选项，缺了解码失败
    _check_str_dict(_need(rule, "title", dict, where), f"{where}.title", False)
    _check_str_dict(_need(rule, "text", dict, where), f"{where}.text", False)
    _need(rule, "verified", bool, where)
    _opt(rule, "anchor_offset_years", int, where)
    _opt(rule, "dependent", bool, where)
    if _opt(rule, "effective_from", str, where) is not None:
        _check_date(rule["effective_from"], f"{where}.effective_from", True)
    if _opt(rule, "change_note", dict, where) is not None:
        _check_str_dict(rule["change_note"], f"{where}.change_note", False)
    _check_keys(applies, f"{where}.applies_to")
    members = _need(applies, "members", list, f"{where}.applies_to")
    if not all(isinstance(m, str) for m in members):
        raise RulePackError(f"{where}.applies_to.members 必须是字符串列表")
    for key, allowed in (("doc_type", DOC_TYPES), ("event_kind", EVENT_KINDS), ("notice_category", NOTICE_CATEGORIES)):
        v = _opt(applies, key, str, f"{where}.applies_to")
        if v is not None and v not in allowed:
            raise RulePackError(f"{where}.applies_to.{key} 不认识：{v!r}")
    _opt(applies, "doc_category", str, f"{where}.applies_to")
    _opt(applies, "anchor_member", str, f"{where}.applies_to")
    sources = _opt(rule, "sources", list, where)
    checked = _opt(rule, "checked_on", str, where)
    for j, s in enumerate(sources or []):
        _check_source(s, f"{where}.sources[{j}]")
    if checked is not None:
        _check_date(checked, f"{where}.checked_on", False)
    # ---- 以下四条同 RulePackLoader.validate，顺序也一致 ----
    if tier not in ("A", "B"):
        raise RulePackError(f"{where} 档位 {tier!r} 不允许，只收 A、B")
    if not any(_is_https_primary(s) for s in (sources or [])):
        raise RulePackError(f"{where} 缺少一手来源（kind=primary 且 https 链接）")
    if checked is None:
        raise RulePackError(f"{where} 缺少核对日 checked_on")


# ---------- 信封 ----------

def b64d(s: str, what: str) -> bytes:
    try:
        return base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise RulePackError(f"{what} 不是合法的 base64")


def parse_envelope(raw: bytes):
    """返回 (payload 原始字节, 签名 64 字节)。结构不对抛 RulePackError。"""
    env = read_json_bytes(raw)
    if not isinstance(env, dict) or not isinstance(env.get("payload"), str) or not isinstance(env.get("signature"), str):
        raise RulePackError("信封必须是 {\"payload\": \"<base64>\", \"signature\": \"<base64>\"}")
    payload = b64d(env["payload"], "payload")
    sig = b64d(env["signature"], "signature")
    if len(sig) != 64:
        raise RulePackError(f"签名应为 64 字节，实际 {len(sig)} 字节")
    return payload, sig


def make_envelope(payload: bytes, signature: bytes) -> bytes:
    env = {"payload": base64.b64encode(payload).decode(), "signature": base64.b64encode(signature).decode()}
    return (json.dumps(env, sort_keys=True, indent=2) + "\n").encode()


def live_version(root: Path):
    """已发布那份的 pack_version；没有已发布文件则返回 None。文件存在但读不出来要报错，不能当作没有。"""
    p = root / LIVE_REL
    if not p.exists():
        return None
    try:
        payload, _ = parse_envelope(p.read_bytes())
        return read_json_bytes(payload)["pack_version"]
    except (RulePackError, KeyError, TypeError) as e:
        raise RulePackError(f"{LIVE_REL} 已存在但读不出版本号：{e}")


def check_newer_than_live(pack, root: Path):
    cur = live_version(root)
    if cur is not None and not is_newer(pack["pack_version"], cur):
        raise RulePackError(f"pack_version {pack['pack_version']} 不比已发布的 {cur} 新")
    return cur


def fail(msg: str):
    print(f"错误：{msg}", file=sys.stderr)
    sys.exit(1)


# ---------- 密钥文件 ----------
# 格式：以 # 开头的行是注释，其余恰好一行 base64。
# 私钥文件：32 字节 Ed25519 种子（raw）的 base64；公钥：32 字节 raw 的 base64（同 productionPublicKeyBase64）。

def read_key_b64(text: str, what: str) -> bytes:
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]
    if len(lines) != 1:
        raise RulePackError(f"{what} 文件里应有且只有一行 base64（# 开头的是注释）")
    raw = b64d(lines[0], what)
    if len(raw) != 32:
        raise RulePackError(f"{what} 应为 32 字节，实际 {len(raw)} 字节")
    return raw


def load_private_key(path: Path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    text = path.read_text(encoding="utf-8")
    return Ed25519PrivateKey.from_private_bytes(read_key_b64(text, "私钥")), "TEST ONLY" in text


def load_public_key(arg: str):
    """arg 是 base64 文本，或指向公钥文件的路径。"""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    p = Path(arg)
    text = p.read_text(encoding="utf-8") if len(arg) < 200 and p.is_file() else arg
    return Ed25519PublicKey.from_public_bytes(read_key_b64(text, "公钥"))


def public_b64(private_key) -> str:
    from cryptography.hazmat.primitives import serialization as s
    return base64.b64encode(private_key.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)).decode()


def check_signature(public_key, payload: bytes, signature: bytes):
    from cryptography.exceptions import InvalidSignature
    try:
        public_key.verify(signature, payload)
    except InvalidSignature:
        raise RulePackError("签名验证失败")
