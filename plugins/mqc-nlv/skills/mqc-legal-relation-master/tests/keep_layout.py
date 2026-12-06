#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""改一处只动一处（2026-12-06）：同一个输出目录里改了关系图再出，已有主体不挪位、原有走线不重画。
  一、加一个主体和一条关系：其余主体位置逐个不变、原有关系的走线逐段不变，判据全过；
  二、删一条关系：主体位置不变；
  三、只改文字（关系名、备注）：直接复用上次布局；
  四、--relayout：整图重排；
  五、第一次出图（没有上次的布局）：与原来完全一样，不受影响。"""
import copy, json, os, shutil, subprocess, sys, tempfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); MAKE = os.path.join(HERE, "..", "scripts", "make.py")
DEMO = json.load(open(os.path.join(HERE, "..", "examples", "relations-demo.json"), encoding="utf-8"))
fails = 0
def ok(c, m, extra=""):
    global fails
    print(("  OK  " if c else "  FAIL") + "  " + m + ("" if c else f"  → {extra}")); fails += not c
def make(rel, out, *args):
    p = os.path.join(out, "_in.json"); json.dump(rel, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, MAKE, p, "--out", out, *args], capture_output=True, text=True, encoding="utf-8")
    return r, json.load(open(os.path.join(out, "layout.json"), encoding="utf-8"))
def drop(rel, nid):
    r = copy.deepcopy(rel); r["nodes"] = [n for n in r["nodes"] if n["id"] != nid]
    r["edges"] = [e for e in r["edges"] if nid not in (e["from"], e["to"])]; return r
out = tempfile.mkdtemp()
r8 = drop(DEMO, "SUB")
_, L0 = make(r8, out)
r, L1 = make(DEMO, out)
moved = [k for k in L0["rects"] if L1["rects"].get(k) != L0["rects"][k]]
ok(r.returncode == 0 and not moved and "SUB" in L1["rects"] and "沿用上次布局" in r.stdout, "加一个主体：其余主体一个不挪", moved or r.stdout[-300:])
same = sum(1 for (e0, p0) in zip(L0["edges"], L0["skel"]) for (e1, p1) in zip(L1["edges"], L1["skel"]) if e0 == e1 and p0 == p1)
ok(same == len(L0["edges"]), f"原有 {len(L0['edges'])} 条关系的走线逐段不变（不变 {same} 条）")
ok("判据：全部通过" in r.stdout or "路线判据 全部通过" in r.stdout, "判据全过", r.stdout[-300:])
r2 = copy.deepcopy(DEMO); r2["edges"] = r2["edges"][:-1]
r, L2 = make(r2, out)
ok(r.returncode == 0 and all(L2["rects"][k] == L1["rects"][k] for k in L2["rects"]), "删一条关系：主体位置不变", r.stdout[-300:])
r3 = copy.deepcopy(r2); r3["edges"][0]["label"] = r3["edges"][0]["label"] + "（补充协议）"
r, L3 = make(r3, out)
ok("复用缓存" in r.stdout and L3["rects"] == L2["rects"], "只改文字：复用上次布局", r.stdout[-200:])
r, L4 = make(r3, out, "--relayout")
ok(r.returncode == 0 and "沿用上次布局" not in r.stdout, "--relayout：整图重排", r.stdout[-200:])
o2 = tempfile.mkdtemp(); r, L5 = make(DEMO, o2)
ok(r.returncode == 0 and "沿用上次布局" not in r.stdout, "第一次出图：照原来的求解，不受影响")
shutil.rmtree(out, ignore_errors=True); shutil.rmtree(o2, ignore_errors=True)
print("\n  全部通过" if not fails else f"\n  {fails} 项不过"); sys.exit(1 if fails else 0)
