#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图的性质注（规范第五十九、六十条）：关系输入写了 nature_note 才画在图下，SVG 与 PPTX 都有、交付指纹照常核得过；不写，产物不变。"""
import glob, json, os, subprocess, sys, tempfile, zipfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
fails = 0
def ok(c, m):
    global fails
    print(("  OK  " if c else "  FAIL") + "  " + m); fails += not c
d = tempfile.mkdtemp()
c = json.load(open(os.path.join(ROOT, "examples", "relations-2-objects.json"), encoding="utf-8"))
subprocess.run([sys.executable, "scripts/make.py", "examples/relations-2-objects.json", "--out", os.path.join(d, "a")], cwd=ROOT, capture_output=True)
c["nature_note"] = "说明图，不是证据"; cp = os.path.join(d, "c.json"); json.dump(c, open(cp, "w", encoding="utf-8"), ensure_ascii=False)
r = subprocess.run([sys.executable, "scripts/make.py", cp, "--out", os.path.join(d, "b")], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
sa = "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(d, "a", "*.svg")))
sb = "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(d, "b", "*.svg")))
ok(r.returncode == 0 and "nature-note" not in sa and sb.count('data-role="nature-note"') == 1, "不写不画；写了画在图下一处，判据照常全过")
px = glob.glob(os.path.join(d, "b", "*.pptx"))
ok(px and "说明图，不是证据" in "".join(zipfile.ZipFile(px[0]).read(n).decode("utf-8", "replace") for n in zipfile.ZipFile(px[0]).namelist() if n.startswith("ppt/slides/")), "PPTX 里也有")
v = subprocess.run([sys.executable, "scripts/verify.py", os.path.join(d, "b")], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
ok(v.returncode == 0, "交付指纹核得过（性质注是出图时画的，不是事后改的）")
print("\n  全部通过" if not fails else f"\n  {fails} 项不过"); sys.exit(1 if fails else 0)
