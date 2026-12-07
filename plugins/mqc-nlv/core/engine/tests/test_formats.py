#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""材料格式：.txt（UTF-8 与 GBK）、.docx、有文字层的 PDF 都能加，读出的行与原文一致；乱码、图片说清怎么办，不当作已读。"""
import json, os, subprocess, sys, tempfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); NLV = os.path.join(HERE, "..", "scripts", "nlv.py")
fails = []
def expect(c, n, d=""):
    print(("  OK    " if c else "  FAIL  ") + n + ("" if c else f"  → {str(d)[-300:]}"))
    if not c: fails.append(n)
def run(*a):
    r = subprocess.run([sys.executable, NLV, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr
LINES = ["借条", "今借到张三人民币伍拾万元整（¥500,000），借期一年。", "借款人：李四　2023年3月1日"]
d = tempfile.mkdtemp(); case = os.path.join(d, "案件"); run("init", case, "--pack", "lending", "--title", "测试")
def mats():
    st = json.load(open(os.path.join(case, ".nlv", "state.json"), encoding="utf-8"))
    return st["materials"]
try:
    import docx
    p = os.path.join(d, "借条.docx"); doc = docx.Document()
    for l in LINES: doc.add_paragraph(l)
    doc.save(p)
    rc, out = run("add", case, p, "--as", "书证")
    m = mats()[-1] if mats() else {}
    norm = lambda xs: [x.replace("\u3000", " ") for x in xs]      # 读取器把全角空格规范成半角（与时间轴大师同一套规矩）
    expect(rc == 0 and norm(m.get("lines") or []) == norm(LINES), "Word（.docx）：按段落读成行，与原文一致", (out, m.get("lines")))
except ImportError:
    print("  SKIP  本机没有 python-docx，跳过 .docx")
try:
    import importlib.util as _iu
    if not (_iu.find_spec("pypdf") or _iu.find_spec("fitz") or _iu.find_spec("pymupdf")):
        raise ImportError("没有 PDF 读取库")      # CI 只装了生成 PDF 的 reportlab，没装读取的 pypdf：读不了就跳过，不算失败
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    p = os.path.join(d, "回单.pdf"); c = canvas.Canvas(p); c.setFont("STSong-Light", 12)
    for i, l in enumerate(["银行转账回单", "转账金额：480,000.00元", "日期：2023年3月3日"]):
        c.drawString(72, 750 - 20 * i, l)
    c.save()
    rc, out = run("add", case, p, "--as", "书证")
    m = mats()[-1] if mats() else {}
    expect(rc == 0 and any("480,000.00" in l for l in m.get("lines") or []), "有文字层的 PDF：读出文字成行", (out, m.get("lines")))
except ImportError:
    print("  SKIP  本机没有 reportlab 或 PDF 读取库（pypdf、PyMuPDF），跳过 PDF")
p = os.path.join(d, "短信.txt"); open(p, "w", encoding="gbk").write("张三：请于6月15日前还款。\n")
rc, out = run("add", case, p, "--as", "电子数据")
expect(rc == 0 and mats()[-1]["lines"] == ["张三：请于6月15日前还款。"], "GBK 编码的 .txt（中文 Windows 记事本）：照常读对", out)
p = os.path.join(d, "乱码.txt"); open(p, "wb").write(bytes(range(128, 256)) * 4)
rc, out = run("add", case, p, "--as", "电子数据")
expect(rc != 0, "读不通的编码：拒，不把乱码当原文", out)
try:
    import openpyxl, datetime
    p = os.path.join(d, "还款登记表.xlsx"); wb = openpyxl.Workbook(); ws = wb.active; ws.title = "还款"
    ws.append(["日期", "金额（元）", "备注"]); ws.append([datetime.datetime(2023, 6, 15), 20000, "现金"])
    ws.append([datetime.date(2023, 7, 1), 30000.5, None]); ws.append([None, None, None]); ws["B5"] = "=B2+B3"
    wb.save(p)
    rc, out = run("add", case, p, "--as", "书证")
    m = mats()[-1] if mats() else {}
    expect(rc == 0 and m.get("lines", [])[:4] == ["【工作表：还款】", "日期｜金额（元）｜备注", "2023-06-15｜20000｜现金", "2023-07-01｜30000.5"],
           "Excel（.xlsx）：一行表格成一行、单元格用｜隔开，日期写成年-月-日，空行不收", (out, m.get("lines")))
    p = os.path.join(d, "计算表.xlsx"); wb = openpyxl.Workbook(); ws = wb.active; ws.title = "计算"
    ws.append(["债权计算表"]); ws.append(["序号", "付款日期", "金额（元）"]); ws.append([1, 43711, 50000]); ws.append([2, 43812, 43711]); ws.append([3, 123, 1])
    wb.save(p); rc, out = run("add", case, p, "--as", "书证"); m = mats()[-1] if mats() else {}
    expect(rc == 0 and m.get("lines", [])[3:6] == ["1｜2019-09-03｜50000", "2｜2019-12-13｜43711", "3｜123｜1"],
           "Excel 日期列存成序号（43711）：按日期读出（表头不在第一行也认得）；金额列同样的数不动；不像日期的序号不动", (out, m.get("lines")))
except ImportError:
    print("  SKIP  本机没有 openpyxl，跳过 .xlsx")
p = os.path.join(d, "明细.csv"); open(p, "w", encoding="gbk").write("日期,金额\n2023-08-01,10000\n")
rc, out = run("add", case, p, "--as", "书证")
expect(rc == 0 and mats()[-1]["lines"] == ["日期｜金额", "2023-08-01｜10000"], "GBK 编码的 .csv：照常读成行", out)
p = os.path.join(d, "照片.jpg"); open(p, "wb").write(b"\xff\xd8\xff\xe0fakejpeg")
rc, out = run("add", case, p, "--as", "书证")
expect(rc != 0 and "识读稿" in out, "图片：说清要先读成文字稿", out)
print(f"\n{len(fails)} 项未过" if fails else "\n全部通过"); sys.exit(1 if fails else 0)
