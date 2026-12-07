#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从底稿出图（draw.py）：好底稿出 V2、V3、V4 并通过同一编号核对；坏底稿不出图、列出错误；认不出的模块说清可选项。"""
import copy, json, os, subprocess, sys, tempfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); DRAW = os.path.join(HERE, "..", "scripts", "draw.py")
EX = os.path.join(HERE, "..", "examples", "lending.nlv.json")
fails = []
def expect(c, n, d=""):
    print(("  OK    " if c else "  FAIL  ") + n + ("" if c else f"  → {str(d)[-300:]}"))
    if not c: fails.append(n)
def run(*a):
    r = subprocess.run([sys.executable, DRAW, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr
o = tempfile.mkdtemp(); rc, out = run(EX, o)
expect(rc == 0 and all(os.path.exists(os.path.join(o, f)) for f in ("v2.svg", "v3", "v4")) and "同一编号核对：全部回到底稿编号" in out,
       "好底稿：出 V2、V3、V4，同一编号核对通过", out)
B = json.load(open(EX, encoding="utf-8")); b = copy.deepcopy(B)
f = next(e for e in b["elements"] if e.get("recs")); f["recs"][0]["q"] = f["recs"][0]["q"] + "（编的）"
p = os.path.join(tempfile.mkdtemp(), "bad.json"); json.dump(b, open(p, "w", encoding="utf-8"), ensure_ascii=False)
o2 = tempfile.mkdtemp(); rc, out = run(p, o2)
expect(rc == 1 and "不出图" in out and "照录" in out and not os.path.exists(os.path.join(o2, "v2.svg")), "引语不是原文：不出图，列出错误与改法", out)
rc, out = run(EX, tempfile.mkdtemp(), "--modules", "V2,V9")
expect(rc == 2 and "V9" in out and "可选" in out, "认不出的模块：说清可选项", out)
print(f"\n{len(fails)} 项未过" if fails else "\n全部通过"); sys.exit(1 if fails else 0)
