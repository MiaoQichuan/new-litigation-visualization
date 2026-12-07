"""修错前置（功能 2-2；学 draw.io：常见机械错误先自动修，再校验，并留痕）。
只修「不改意思」的机械错误，每处修改记一条（路径、规则、改前、改后）：
  1. 引语与原文只差空格、全半角：换成原文里那一段（逐字照录以原文为准）；
  2. 日期写法不合格式（2023/3/1、2023.03.01、2023年3月1日）：改成 2023-03-01；
  3. 写了引语没写行号、引语（连同内容引语、日期原文）只在材料的同一行里出现：补行号；
  4. 写了行号没写定位：补「第 N 行」；
  （格式宽容，功能 2-3，12-06）
  9. 日期原文不在引语里：所引那一行只有这一个日期时，把日期原文补进内容引语 qx（q 照旧作第一段）；
  8. 只到年份的日期（p: year 或 s 只写四位年份）：按规矩改为 p: none，日期原文留在 raw；
  5. 日期写了 s、没写精度 p，日期原文 raw 换算出来正好是 s：按 raw 补 p（到日 day、到月 month）；没有 raw 的不补，不猜精度；
  6. 金额写成文字（"50万"、"480,000.00元"、"¥500,000"）：只含数字、千分位、小数点、万、元、¥ 的，按底稿的金额单位（meta.unit，默认元）换算成数；别的写法不动；
  7. 主体、主张的 by 应是数组，写成了一个字符串：包成数组。
引语里多了、少了、改了字的，不在此列：那是照录错误，交给校验退回，不替模型改字。
用法：autofix.py 底稿.json [输出.json]；也可 import 后调 fix(底稿) → (修好的底稿, 修改记录)。"""
import copy, json, re, sys, unicodedata


def nz(t):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", t or ""))


def exact(line, q):
    """在 line 里找与 q 只差空白、全半角的那一段，返回原文片段；找不到返回 None。"""
    target = nz(q)
    if not target:
        return None
    # 原文逐字符规范化，记下每个规范化字符对应的原文位置
    chars, pos = [], []
    for i, ch in enumerate(line):
        for c in nz(ch):
            chars.append(c); pos.append(i)
    s = "".join(chars); k = s.find(target)
    if k < 0:
        return None
    return line[pos[k]: pos[k + len(target) - 1] + 1]


def fix_date(s):
    m = re.fullmatch(r"\s*(\d{4})\s*[/.\-年]\s*(\d{1,2})\s*(?:[/.\-月]\s*(\d{1,2})\s*日?)?\s*(?:月)?\s*", s or "")
    if not m:
        return None
    y, mo, d = m.groups()
    if not (1 <= int(mo) <= 12) or (d and not 1 <= int(d) <= 31):
        return None
    return f"{y}-{int(mo):02d}" + (f"-{int(d):02d}" if d else "")


DT9 = re.compile(r"(?:\d{4}年)?\d{1,2}月\d{1,2}日(?:\s?\d{1,2}[:：]\d{2})?|\d{4}[/.\-]\d{1,2}[/.\-]\d{1,2}(?:\s?\d{1,2}[:：]\d{2})?"
                 r"|\d{1,2}/\d{1,2}\s?\d{1,2}[:：]\d{2}|\d{4}年\d{1,2}月")


def fix(b):
    b = copy.deepcopy(b); log = []
    M = {m["id"]: m for m in b.get("materials") or []}
    for k, e in enumerate(b.get("elements") or []):
        for i, r in enumerate(e.get("recs") or []):
            p = f"elements[{k}].recs[{i}]"; m = M.get(r.get("d"))
            if not m:
                continue
            L = m["lines"]
            # 3. 补行号
            if "ln" not in r and r.get("q"):
                parts = [r["q"]] + list(r.get("qx") or []) + ([r["raw"]] if r.get("raw") else [])
                hits = [n for n, x in enumerate(L) if all(nz(p_) in nz(x) for p_ in parts)]   # 引语、内容引语、日期原文都在这一行，才补
                if len(hits) == 1:
                    r["ln"] = hits[0]; log.append(dict(path=f"{p}.ln", rule="补行号", before=None, after=hits[0]))
            lines = [L[r["ln"]]] if isinstance(r.get("ln"), int) and 0 <= r["ln"] < len(L) else L
            # 1. 引语只差空白、全半角
            for key in ("q", "raw"):
                v = r.get(key)
                if v and not any(v in x for x in lines):
                    got = next((g for g in (exact(x, v) for x in lines) if g), None)
                    if got and got != v:
                        r[key] = got; log.append(dict(path=f"{p}.{key}", rule="照录空白与全半角", before=v, after=got))
            for j, v in enumerate(r.get("qx") or []):
                if v and not any(v in x for x in lines):
                    got = next((g for g in (exact(x, v) for x in lines) if g), None)
                    if got and got != v:
                        r["qx"][j] = got; log.append(dict(path=f"{p}.qx[{j}]", rule="照录空白与全半角", before=v, after=got))
            # 2. 日期写法
            for key in ("s", "e"):
                v = r.get(key)
                if v and not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", v):
                    got = fix_date(v)
                    if got:
                        r[key] = got; log.append(dict(path=f"{p}.{key}", rule="日期写法", before=v, after=got))
            # 9. 日期原文不在引语里（精修 12-07：退回留档里最多的一类，8/16 条）。所引那一行里有这个日期原文，
            #    且那一行只有这一个日期时，把日期原文作为一段内容引语补进 qx（原有 q 照旧作第一段，图上的主要内容不变）；
            #    那一行有两个以上日期的不补——日期可能是别的事的，交模型或律师定
            raw = r.get("raw")
            if raw and isinstance(r.get("ln"), int) and 0 <= r["ln"] < len(L) and r.get("q"):
                line = L[r["ln"]]; q_all = nz(r["q"]) + "".join(nz(x) for x in r.get("qx") or [])
                if nz(raw) not in q_all and raw in line and len(DT9.findall(line)) == 1 and raw in "".join(DT9.findall(line)):
                    before = list(r.get("qx") or [])
                    r["qx"] = (before or [r["q"]]) + [raw]
                    log.append(dict(path=f"{p}.qx", rule="补日期原文为内容引语", before=before or None, after=r["qx"]))
            # 8. 只到年份的日期（V0 验证第 2 轮：Sonnet 三次写 p: year、s: 2019，连退三次停下）。底稿的日期只到月、到日，
            #    只有年份的照规矩写 p: none（不确定、不上日期轴），原文留在 raw，不丢
            if r.get("p") == "year" or (isinstance(r.get("s"), str) and re.fullmatch(r"\d{4}", r["s"].strip())):
                before = dict(p=r.get("p"), s=r.get("s"))
                r["p"] = "none"; r.pop("s", None); r.pop("e", None)
                log.append(dict(path=f"{p}.p", rule="只到年份按不确定", before=before, after=dict(p="none")))
            # 5. 按日期原文补精度
            if r.get("s") and not r.get("p") and r.get("raw") and fix_date(r["raw"]) == r["s"]:
                r["p"] = "day" if len(r["s"]) == 10 else "month"
                log.append(dict(path=f"{p}.p", rule="按日期原文补精度", before=None, after=r["p"]))
            # 6. 金额写成文字
            if isinstance(r.get("amt"), str):
                got = fix_amt(r["amt"], (b.get("meta") or {}).get("unit") or "元")
                if got is not None:
                    log.append(dict(path=f"{p}.amt", rule="金额写法", before=r["amt"], after=got)); r["amt"] = got
            # 4. 补定位
            if isinstance(r.get("ln"), int) and not r.get("loc"):
                r["loc"] = f"第 {r['ln'] + 1} 行"; log.append(dict(path=f"{p}.loc", rule="补定位", before=None, after=r["loc"]))
        # 7. by 写成字符串
        if isinstance(e.get("by"), str) and e["by"].strip() and e.get("type") in ("主体", "主张"):
            log.append(dict(path=f"elements[{k}].by", rule="写成数组", before=e["by"], after=[e["by"]])); e["by"] = [e["by"]]
    return b, log


def fix_amt(v, unit="元"):
    """金额文字 → 数，按底稿的金额单位（meta.unit，默认元）。单位只认元、万元两种，别的不换。"""
    if unit not in ("元", "万元"):
        return None
    t = re.sub(r"[\s,，¥￥元]", "", unicodedata.normalize("NFKC", v or ""))
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(万)?", t)
    if not m:
        return None
    x = float(m.group(1)) * (10000 if m.group(2) else 1) / (10000 if unit == "万元" else 1)
    return int(x) if x == int(x) else x


if __name__ == "__main__":
    B = json.load(open(sys.argv[1], encoding="utf-8")); out, log = fix(B)
    for x in log:
        print(f"{x['path']}｜{x['rule']}｜{x['before']!r} → {x['after']!r}")
    print(f"修了 {len(log)} 处")
    if len(sys.argv) > 2:
        json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
