#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PDF 文字层是乱码时拒收（2026-12-07）。真实材料里见过：字体用 UniGB-UTF16-H 编码、又没有 ToUnicode 对照表，
pypdf 把每个汉字的两个字节各当成一个西文字符吐出来（「中华人民共和国」→「N-SNNºl…」），夹着成片的控制字符。
这里不造那种 PDF（要专门的字体），直接让抽取器吐出同样的乱码，看读取器拒不拒；正常的中文、英文文字层照收。"""
import os, sys, types
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import read_source as R
fails = 0
def ok(c, m, extra=""):
    global fails
    print(("  OK  " if c else "  FAIL") + "  " + m + ("" if c else f"  → {str(extra)[:200]}")); fails += not c
GARBLED = "中华人民共和国".encode("utf-16-be").decode("latin-1") + "\n" + ("原告：自然人A。".encode("utf-16-be").decode("latin-1") * 40)
def fake(pages):
    class P:
        def __init__(self, t): self.t = t
        def extract_text(self): return self.t
    mod = types.SimpleNamespace(PdfReader=lambda path: types.SimpleNamespace(pages=[P(t) for t in pages]))
    return mod
def read(pages):
    saved = {k: sys.modules.get(k) for k in ("pymupdf", "fitz", "pypdf")}
    sys.modules["pymupdf"] = None; sys.modules["fitz"] = None; sys.modules["pypdf"] = fake(pages)
    try:
        return R.read_pdf("材料.pdf"), None
    except R.PdfTextUnavailable as e:
        return None, str(e)
    finally:
        for k, v in saved.items():
            if v is None: sys.modules.pop(k, None)
            else: sys.modules[k] = v
t, e = read([GARBLED + "判决书" * 10])          # 夹几个真汉字，过得了「每页 5 个汉字」的门槛
ok(t is None and e and "乱码" in e, "文字层是乱码（双字节被拆成西文字符）：拒，说清换文件、装 PyMuPDF 或读图", e or t[:40])
t, e = read(["本院认为，原告与被告之间的借款合同关系合法有效。" * 20])
ok(t is not None, "正常的中文文字层：照收", e)
t, e = read(["本合同适用中华人民共和国法律。This Agreement shall be governed by the laws of the PRC. " * 20])
ok(t is not None, "中英混排的文字层：照收", e)
print("\n  全部通过" if not fails else f"\n  {fails} 项不过"); sys.exit(1 if fails else 0)
