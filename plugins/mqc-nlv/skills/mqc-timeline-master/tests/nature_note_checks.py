#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图的性质注（规范第五十九、六十条：说明图必须标明性质）：地图写了 nature_note 才画在图下；不写，产物与原来逐字节相同。"""
import json, os, subprocess, sys, tempfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
fails = 0
def ok(c, m):
    global fails
    print(("  OK  " if c else "  FAIL") + "  " + m); fails += not c
d = tempfile.mkdtemp()
for ex in ("vertical-single-column", "numbered-multiband", "dated-proportional", "gantt-periods"):
    m = json.load(open(os.path.join(ROOT, "examples", ex + ".json"), encoding="utf-8"))
    a, b = os.path.join(d, ex + "-a.svg"), os.path.join(d, ex + "-b.svg")
    subprocess.run([sys.executable, "scripts/render_figure.py", f"examples/{ex}.json", a], cwd=ROOT, capture_output=True)
    m["nature_note"] = "说明图，不是证据"; mp = os.path.join(d, ex + ".json"); json.dump(m, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    subprocess.run([sys.executable, "scripts/render_figure.py", mp, b], cwd=ROOT, capture_output=True)
    ta, tb = open(a, encoding="utf-8").read(), open(b, encoding="utf-8").read()
    ok("nature-note" not in ta and tb.count('data-role="nature-note"') == 1 and "说明图，不是证据" in tb, f"{ex}：不写不画，写了画在图下一处")
print("\n  全部通过" if not fails else f"\n  {fails} 项不过"); sys.exit(1 if fails else 0)
