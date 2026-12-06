#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按规范补的两处（2026-12-06）：
  一、决定性要件经律师确认才标深红（规范第五十七条）：未确认时图与母表一处深红都没有，结论条写待律师确认；确认后与改前一致；
  二、没有一条有争议要件的对抗部分不进图、图注写明，判据 X1 不再自相矛盾；整案都没有争议要件的只出分析表。"""
import copy, json, os, re, subprocess, sys, tempfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); SC = os.path.join(HERE, "..", "scripts")
EX = json.load(open(os.path.join(HERE, "..", "examples", "matrix-input.json"), encoding="utf-8"))
RED = "#991B1B"; fails = 0
def ok(c, m):
    global fails
    print(("  OK  " if c else "  FAIL") + "  " + m); fails += not c
def run(case):
    d = tempfile.mkdtemp(); p = os.path.join(d, "in.json"); json.dump(case, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, os.path.join(SC, "pipeline.py"), p, os.path.join(d, "out"), "1,2"], capture_output=True, text=True, encoding="utf-8")
    svg = os.path.join(d, "out", "庭审对抗图.svg")
    return r, (open(svg, encoding="utf-8").read() if os.path.isfile(svg) else None), os.path.join(d, "out")
def xlsx_red(out):
    from openpyxl import load_workbook
    n = 0
    for ws in load_workbook(os.path.join(out, "庭审对抗分析表.xlsx")).worksheets:
        for row in ws.iter_rows():
            for c in row:
                n += str(c.font.color.rgb if c.font and c.font.color else "").endswith(RED[1:])
    return n
# 一
c = copy.deepcopy(EX); c["case"].pop("decisive_confirmed", None)
r, svg, out = run(c)
ok(r.returncode == 0 and svg and not re.search(rf'<rect[^>]*fill="{RED}"', svg) and not re.search(rf'stroke="{RED}"', svg) and "待律师确认" in svg,
   "律师未确认：图上没有深红色块与深红走线（对抗部分标题的颜色是版式，不是强调），结论条写待律师确认")
ok(xlsx_red(out) == 0, "律师未确认：母表里没有深红")
r, svg, out = run(EX)
ok(r.returncode == 0 and len(re.findall(rf'<rect[^>]*fill="{RED}"', svg)) >= 1 and xlsx_red(out) >= 1, "律师确认后：图与母表照常标深红")
# 二
c = copy.deepcopy(EX)
for e in c["parts"][1]["claim_bases"][0]["elements"]:
    e["dispute"] = "默示满足"; e["triage"] = "不进第二层"; e["issue_kind"] = "无争议"; e["decisive"] = "否"
r, svg, out = run(c)
lab = c["parts"][1]["label"]
ok(r.returncode == 0 and svg and "没有争议、不上图的部分" in svg and lab in svg and "X1" not in [m for m in re.findall(r"FAIL (\w+)", r.stdout)],
   f"一部分没有争议要件：不进图、图注写明（{lab}），X1 不报")
c2 = copy.deepcopy(c)
for p in c2["parts"]:
    for cb in p["claim_bases"]:
        for e in cb["elements"]:
            e["dispute"] = "默示满足"; e["triage"] = "不进第二层"; e["issue_kind"] = "无争议"; e["decisive"] = "否"
r, svg, out = run(c2)
ok(r.returncode == 0 and svg is None and os.path.isfile(os.path.join(out, "庭审对抗分析表.xlsx")), "整案没有争议要件：只出分析表，不出对抗图")
print("\n  全部通过" if not fails else f"\n  {fails} 项不过"); sys.exit(1 if fails else 0)
