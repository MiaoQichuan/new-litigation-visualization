# -*- coding: utf-8 -*-
"""脱敏（规范第十五条第一项、附件一红线 6）：给同行、社会大众等案件以外的人看的图，必须脱敏。

做两件事，都由程序做、不靠模型：
1. apply(底稿)：出图前，把底稿里每个主体的名称换成代称（自然人A、单位A……），案号、身份证号、手机号、银行卡号
   换成〔已脱敏〕。材料原文与引语用同一张对照表一起换，逐行核对照样过。返回（脱敏后的底稿，对照表）。
2. scan(目录, 对照表)：出图后，把产物里的文字逐个文件查一遍，还有原名或案号等，就列出来，判不过。

程序认不全的：简称、地址、职务、亲属称谓、照片里的字。出图后仍要律师过目（引擎在方案里写明）。
"""
import copy, os, re

ORG = re.compile(r"(公司|集团|银行|合作社|事务所|研究院|学院|大学|中心|医院|委员会|政府|法院|检察院|局|厂|店|行|社|所|会)$")
SUFFIX = re.compile(r"(股份有限公司|有限责任公司|有限公司|集团有限公司|分公司|公司)$")
PATTERNS = [
    (re.compile(r"[（(〔\[]\s*(19|20)\d{2}\s*[）)〕\]]\s*[^\s，。；、（）()]{1,12}?\d+\s*号"), "〔已脱敏〕"),   # 案号
    (re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"), "〔已脱敏〕"),                                          # 身份证号
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "〔已脱敏〕"),                                           # 手机号
    (re.compile(r"(?<!\d)\d{16,19}(?!\d)"), "〔已脱敏〕"),                                             # 银行卡号
]
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _code(kind, n):
    return f"{kind}{LETTERS[n] if n < 26 else n + 1}"


def mapping(B):
    """主体名称 → 代称。名称已像代称的（自然人A、公司甲……）不换。全称之外，带「有限公司」等后缀的另记一个去后缀的简称。"""
    out, cnt = {}, {"自然人": 0, "单位": 0}
    for e in B.get("elements") or []:
        if e.get("type") != "主体":
            continue
        name = (e.get("name") or "").strip()
        if len(name) < 2 or re.fullmatch(r"(自然人|单位|公司|原告|被告|第三人)[A-Z甲乙丙丁戊己庚辛壬癸\d]*", name) or name in out:
            continue
        kind = "单位" if ORG.search(name) else "自然人"
        out[name] = _code(kind, cnt[kind]); cnt[kind] += 1
        short = SUFFIX.sub("", name)
        if short != name and len(short) >= 2 and short not in out:
            out[short] = out[name]
    return out


def sub_text(s, M):
    if not isinstance(s, str) or not s:
        return s
    for k in sorted(M, key=len, reverse=True):
        s = s.replace(k, M[k])
    for p, r in PATTERNS:
        s = p.sub(r, s)
    return s


def _walk(x, M, skip=("id", "d", "from", "to", "of", "schema", "pick", "fp")):
    if isinstance(x, dict):
        return {k: (v if k in skip else _walk(v, M)) for k, v in x.items()}
    if isinstance(x, list):
        return [_walk(v, M) for v in x]
    return sub_text(x, M)


def apply(B):
    M = mapping(B)
    out = _walk(copy.deepcopy(B), M)
    out.setdefault("meta", {})["desensitized"] = True
    return out, M


def _text_of(p):
    """文字产物直接读；Word、Excel、PowerPoint 是压缩包，读里面的 XML。图片（png）读不了，由律师过目。"""
    if p.endswith((".docx", ".xlsx", ".pptx", ".vsdx")):
        import zipfile
        try:
            with zipfile.ZipFile(p) as z:
                xml = "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".xml"))
            return xml
        except (zipfile.BadZipFile, OSError):
            return ""
    try:
        t = open(p, encoding="utf-8").read()
    except (UnicodeDecodeError, OSError):
        return ""
    return t


def scan(folder, M, exts=(".svg", ".json", ".html", ".md", ".csv", ".txt", ".docx", ".xlsx", ".pptx", ".vsdx")):
    """产物里还有原名、案号、证件号、手机号的，列出 (文件, 命中)。图片（png）查不了，由律师过目。"""
    hits = []
    for a, _, fs in os.walk(folder):
        for f in fs:
            if not f.endswith(exts):
                continue
            p = os.path.join(a, f)
            t = _text_of(p)
            for k in M:
                if k in t:
                    hits.append((os.path.relpath(p, folder), k))
            body = re.sub(r"<[^>]*>", " ", t) if f.endswith((".svg", ".html", ".docx", ".xlsx", ".pptx", ".vsdx")) else t
            for pat, _ in PATTERNS:          # 号码只查正文：标签、属性里的长串数字（字体编号等）不是号码；原名连属性一起查（悬停提示也会被看到）
                m = pat.search(body)
                if m:
                    hits.append((os.path.relpath(p, folder), m.group(0)))
    return hits
