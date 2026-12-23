# -*- coding: utf-8 -*-
"""把律师在 Excel 母表里做的判断读回渲染输入，再按它重出简表与 Word 交付版。

  python3 scripts/read_master.py 案件大事记母表.xlsx 渲染输入.json [产出目录]

母表是律师的工作台（SKILL.md「留给你的」）。这里只读律师能动的三样：
  争点     照填写的字面分组；简表按争点分组，「未归入争点」排最后
  加黑     填「是」（或 √、✓、1、Y）的行，简表与 Word 的主要内容加黑；留空不加黑
  主要内容 只许删字：改后的字必须按原顺序出现在原文里（与 B3 同一判法），改写、添字一律拒绝
其余各列（日期、事项、来源……）由本 skill 从材料里取，母表上改了也不读回，打印出来请律师知悉。
删掉的行视为律师决定不列，照删并逐条列出；没有事实编号的新增行拒绝（新事实要回到底稿，带出处）。

读 xlsx 只用标准库（zipfile + xml），不依赖 openpyxl：出图那条路零第三方依赖。
渲染输入改写在原处（先留一份 .bak）；产出目录给了就重出简表 SVG 与 Word（Word 要 Node，没有就改出同内容的 Markdown）。
"""
import json, os, re, shutil, sys, zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_facts import is_subsequence, strip_p  # noqa: E402  与 B3 同一判法

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
YES = {"是", "√", "✓", "✔", "1", "y", "yes", "加黑"}
NO = {"", "否", "0", "n", "no", "×"}
HEADER_ROW = 2                        # 第 1 行是案件名，第 2 行是列头（见 build_xlsx.py）


def _col(ref):
    """「AB12」→ 列号 28（1 起）。"""
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n


_local = lambda el: el.tag.rsplit("}", 1)[-1]   # 不认命名空间前缀：各家写 xlsx 的方式不一，有的富文本不带默认命名空间


def _kid(el, name):
    return next((k for k in el if _local(k) == name), None)


def _text(el):
    """一格里的字：普通字符串、富文本的几段 run 都拼起来（不含拼音注音 rPh）。"""
    if el is None:
        return ""
    out = []
    for k in el:
        if _local(k) == "t":
            out.append(k.text or "")
        elif _local(k) == "r":
            out.append(_text(k))
    return "".join(out)


def read_sheet(path):
    """返回 {行号: {列号: 文字}}。只认第一张工作表（母表只有一张）。"""
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        shared = [_text(si) for si in ET.fromstring(z.read("xl/sharedStrings.xml")) if _local(si) == "si"]
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    rid = wb.find("m:sheets/m:sheet", NS).get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
    target = next(r.get("Target") for r in rels if r.get("Id") == rid)
    sheet = ET.fromstring(z.read("xl/" + target.lstrip("/").replace("xl/", "", 1)))
    out = {}
    for row in (e for e in sheet.iter() if _local(e) == "row"):
        cells = {}
        for c in (k for k in row if _local(k) == "c"):
            t, v = c.get("t"), _kid(c, "v")
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = _text(_kid(c, "is"))
            else:
                val = v.text if v is not None and v.text is not None else ""
            cells[_col(c.get("r"))] = val
        out[int(row.get("r"))] = cells
    return out


def read_back(xlsx, ri_path):
    """读回母表，返回 (新的渲染输入, 说明, 拒绝理由)。拒绝理由非空就不写回。"""
    D = json.load(open(ri_path, encoding="utf-8-sig"))
    rows = read_sheet(xlsx)
    head = {v.strip(): k for k, v in rows.get(HEADER_ROW, {}).items() if str(v).strip()}
    need = ["争点", "加黑", "主要内容", "事实编号"]
    miss = [h for h in need if h not in head]
    if miss:
        return None, [], [f"母表缺这几列：{'、'.join(miss)}（列头在第 {HEADER_ROW} 行；列名不要改）"]
    by_fid = {r["fid"]: r for r in D["rows"] if r.get("fid")}
    seen, notes, bad = set(), [], []
    for rn in sorted(k for k in rows if k > HEADER_ROW):
        c = rows[rn]
        fid = str(c.get(head["事实编号"], "")).strip()
        content = str(c.get(head["主要内容"], ""))
        if not fid:
            # 母表末尾的算术备注、填写说明只占第一格；有主要内容却没有编号的才是律师新加的行
            if content.strip():
                bad.append(f"第 {rn} 行没有事实编号：新事实要回到底稿里加，带上出处，不能直接加在母表上")
            continue
        r = by_fid.get(fid)
        if r is None:
            bad.append(f"第 {rn} 行的事实编号 {fid} 在渲染输入里找不到"); continue
        seen.add(fid)
        issue = str(c.get(head["争点"], "")).strip()
        mark = str(c.get(head["加黑"], "")).strip()
        if mark.lower() in YES:
            bold = True
        elif mark.lower() in NO:
            bold = False
        else:
            bad.append(f"第 {rn} 行「加黑」填的是「{mark}」：加黑填「是」，不加黑留空"); continue
        new = content.strip()
        old = str(r.get("content", ""))
        if new != old.strip():
            if not new:
                bad.append(f"第 {rn} 行主要内容被清空：不列这件事请删掉整行")
                continue
            if not is_subsequence(strip_p(new), strip_p(old)):
                bad.append(f"第 {rn} 行主要内容不是原文删字所得（照录只许删、不许改写或添字）：{new[:24]}…")
                continue
            notes.append(f"第 {rn} 行主要内容删减：{len(strip_p(old)) - len(strip_p(new))} 字")
        if issue != str(r.get("issue", "")).strip():
            notes.append(f"第 {rn} 行争点：{issue or '（清空）'}")
        if bold != bool(r.get("bold")):
            notes.append(f"第 {rn} 行{'加黑' if bold else '取消加黑'}")
        r["issue"], r["bold"], r["content"] = issue, bold, new
    gone = [r for r in D["rows"] if r.get("fid") and r["fid"] not in seen]
    for r in gone:
        notes.append(f"母表里删了「{r.get('date', '')} {r.get('item', '')}」：照删，简表与 Word 不再列这件事")
    D["rows"] = [r for r in D["rows"] if not r.get("fid") or r["fid"] in seen]
    return D, notes, bad


def rerender(ri, outdir):
    """按读回的渲染输入重出简表 SVG 与 Word（与 pipeline 同一份代码）；Excel 母表是律师的文件，不覆盖。"""
    from build_brief import build as build_brief
    from pipeline import render_word
    os.makedirs(outdir, exist_ok=True)
    return build_brief(ri, outdir), render_word(ri, outdir)


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip()); return 2
    xlsx, ri = argv[0], argv[1]
    D, notes, bad = read_back(xlsx, ri)
    if bad:
        print("停止：母表里有几处不能读回，渲染输入未改：")
        for b in bad:
            print("  " + b)
        return 1
    shutil.copyfile(ri, ri + ".bak")
    json.dump(D, open(ri, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"  已读回母表：{len(D['rows'])} 行；改动 {len(notes)} 处" + ("" if notes else "（与渲染输入一致）"))
    for n in notes:
        print("    " + n)
    if len(argv) > 2:
        rerender(ri, argv[2])
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):
        getattr(sys.stdout, "reconfigure", lambda **k: None)(encoding="utf-8")
        print(__doc__.strip()); raise SystemExit(0)
    try:
        __import__("_cli_errors").install()
    except ImportError:
        pass
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    sys.exit(main(sys.argv[1:]))
