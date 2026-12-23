#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""母表读回（read_master.py）的自检：律师在 Excel 母表里填争点、标加黑、删主要内容的字，
读回渲染输入后，简表与 Word 都要跟着变；改写、添行、乱填加黑一律拒绝，渲染输入不动。

测试里用 openpyxl 改母表（只在测试里用；read_master.py 本身只用标准库）。"""
import json, os, re, shutil, subprocess, sys, tempfile, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); SC = os.path.join(ROOT, "scripts")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass
from openpyxl import load_workbook

errs = []
def ck(no, cond, msg):
    print(("  OK  " if cond else "  FAIL") + f" {no}  {msg}")
    if not cond: errs.append(no)

def fresh():
    """从样例底稿出一份渲染输入与母表。"""
    d = tempfile.mkdtemp(); ri, xls = os.path.join(d, "渲染输入.json"), os.path.join(d, "母表.xlsx")
    subprocess.run([sys.executable, os.path.join(SC, "to_render.py"), os.path.join(HERE, "casefile.json"), ri], check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(SC, "build_xlsx.py"), ri, xls], check=True, capture_output=True)
    return d, ri, xls

def edit(xls, fn):
    wb = load_workbook(xls); ws = wb.active
    head = {str(c.value).strip(): c.column for c in ws[2] if c.value}
    fn(ws, head); wb.save(xls)

def run(xls, ri, out=None):
    a = [sys.executable, os.path.join(SC, "read_master.py"), xls, ri] + ([out] if out else [])
    return subprocess.run(a, capture_output=True, text=True, encoding="utf-8", errors="replace")

D0 = None
d, ri, xls = fresh()
D0 = json.load(open(ri, encoding="utf-8"))
n = len(D0["rows"])

# 一、原样读回：一个字节都不该变出差别来（改动 0 处）
r = run(xls, ri)
ck("R0", r.returncode == 0 and "改动 0 处" in r.stdout, f"母表原样读回，改动 0 处（{r.stdout.strip()[:60]}）")

# 二、填争点、标加黑、删主要内容的字 → 渲染输入、简表、Word 都跟着变
full = D0["rows"][1]["content"]
cut = re.split(r"(?<=。)", full)[0] if "。" in full[:-1] else full[: max(2, len(full) // 2)]
def fill(ws, h):
    ws.cell(row=3, column=h["争点"], value="（测试）争点甲")
    ws.cell(row=4, column=h["争点"], value="（测试）争点甲")
    ws.cell(row=4, column=h["加黑"], value="是")
    ws.cell(row=4, column=h["主要内容"], value=cut)
edit(xls, fill)
out = os.path.join(d, "out")
r = run(xls, ri, out)
D = json.load(open(ri, encoding="utf-8"))
ck("R1", r.returncode == 0 and D["rows"][0]["issue"] == D["rows"][1]["issue"] == "（测试）争点甲" and D["rows"][1]["bold"] is True
   and D["rows"][1]["content"] == cut.strip(), f"争点、加黑、删字读回渲染输入（{r.stdout.strip()[:80]}）")
svg = "".join(open(os.path.join(out, f), encoding="utf-8").read() for f in sorted(os.listdir(out)) if f.endswith(".svg"))
row2 = re.search(r'<g data-id="%s">(.*?)</g>' % re.escape(D["rows"][1]["fid"]), svg, re.S)
ck("R2", row2 and row2.group(1).count('font-weight="700"') > re.search(r'<g data-id="%s">(.*?)</g>' % re.escape(D["rows"][2]["fid"]), svg, re.S).group(1).count('font-weight="700"'),
   "简表：标了加黑的那一行，主要内容加粗（比没标的行多）")
chips = [re.sub(r"<[^>]+>", "", m) for m in re.findall(r'<text[^>]*fill="#FFFFFF"[^>]*>(.*?)</text>', svg, re.S)]
ck("R3", chips[:1] == ["（测试）争点甲"], f"简表按读回的争点分组（组序 {chips}）")
doc = os.path.join(out, "案件大事记.docx")
if shutil.which("node") and os.path.exists(doc):
    dx = zipfile.ZipFile(doc).read("word/document.xml").decode("utf-8")
    ck("R4", len(re.findall(r"<w:b/>", dx)) == len(D["rows"]) + 1, f"Word：事项每行加黑一次，另加标了加黑的 1 行主要内容（{len(re.findall(r'<w:b/>', dx))} 处）")
else:
    print("  跳过 R4  这台机器没有 Node，Word 交付版没出")
# 读回后再出母表：加黑那一列原样带上（律师的判断不丢）
xls2 = os.path.join(d, "母表2.xlsx")
subprocess.run([sys.executable, os.path.join(SC, "build_xlsx.py"), ri, xls2], check=True, capture_output=True)
ws2 = load_workbook(xls2).active; h2 = {str(c.value).strip(): c.column for c in ws2[2] if c.value}
ck("R5", ws2.cell(row=4, column=h2["加黑"]).value == "是" and ws2.cell(row=3, column=h2["争点"]).value == "（测试）争点甲",
   "按读回的渲染输入再出母表，争点、加黑原样带上")

# 三、该拒的拒：改写主要内容、加没有编号的行、加黑乱填、清空主要内容——渲染输入一律不动
def bad(no, fn, want, msg):
    d2, ri2, xls2 = fresh(); edit(xls2, fn); before = open(ri2, encoding="utf-8").read()
    r2 = run(xls2, ri2)
    ck(no, r2.returncode != 0 and want in r2.stdout and open(ri2, encoding="utf-8").read() == before, msg + f"（{r2.stdout.strip()[-60:]}）")
bad("X1", lambda ws, h: ws.cell(row=3, column=h["主要内容"], value=D0["rows"][0]["content"] + "另有口头约定。"), "不是原文删字所得", "主要内容改写或添字：拒绝")
bad("X2", lambda ws, h: (ws.insert_rows(3 + n), ws.cell(row=3 + n, column=h["主要内容"], value="新加的一件事。")),
    "没有事实编号", "母表里新加的行（没有事实编号）：拒绝")
bad("X3", lambda ws, h: ws.cell(row=3, column=h["加黑"], value="重要"), "加黑", "加黑乱填（不是「是」也不是空）：拒绝")
bad("X4", lambda ws, h: ws.cell(row=3, column=h["主要内容"], value=""), "被清空", "主要内容清空：拒绝（不列请删整行）")

# 四、删整行：照删并列出
d3, ri3, xls3 = fresh()
edit(xls3, lambda ws, h: ws.delete_rows(5))
r3 = run(xls3, ri3); D3 = json.load(open(ri3, encoding="utf-8"))
ck("R6", r3.returncode == 0 and len(D3["rows"]) == n - 1 and "照删" in r3.stdout, f"母表删了一行：照删并列出（{n} → {len(D3['rows'])} 行）")

# 五、读 xlsx 只用标准库
src = open(os.path.join(SC, "read_master.py"), encoding="utf-8").read()
ck("R7", "openpyxl" not in re.sub(r'""".*?"""', "", src, flags=re.S) and re.search(r"^import .*\bzipfile\b", src, re.M),
   "read_master.py 不依赖 openpyxl（出图那条路零第三方依赖）")

print("\n" + ("全部通过" if not errs else f"未通过：{errs}"))
sys.exit(1 if errs else 0)
