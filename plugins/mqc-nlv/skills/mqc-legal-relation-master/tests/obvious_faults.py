# -*- coding: utf-8 -*-
"""明显毛病回归：已经修好的走线问题，以后谁改代码都改不回去。

2026-12-05 一批虚构案例的关系图反复出现绕行、多余折线、同一边的线互相横穿、字压图名等明显毛病，
原有判据全绿。补了判据 G14–G22 与补救（repair.py）之后，这批考题逐张记了账
（fixtures/obvious-ledger.json）：每张最终没过哪几条判据、交叉几处。

本测试逐张重出（不用缓存，只出 SVG），要求：
  1 没过的判据只能是账上那几条的子集（不许冒出新的毛病）；
  2 交叉不多于账上的数；
  3 全过的张数不少于账上的数；
  4 判据自己能失败：三张改前的坏图（fixtures/obvious/bad-*.svg）各自该拦的判据必须拦下。

账要更新（改好了更多张）时，只许往好的方向改，并在提交说明里写明。
用法：python tests/obvious_faults.py
"""
import json, os, re, subprocess, sys, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.normpath(os.path.join(HERE, ".."))
FX = os.path.join(HERE, "fixtures", "obvious")
LEDGER = os.path.join(HERE, "fixtures", "obvious-ledger.json")
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

fails = []


def expect(cond, name, detail=""):
    print(("  OK    " if cond else "  FAIL  ") + name + ("" if cond else f"  → {detail}"))
    if not cond:
        fails.append(name)


def guard(svg):
    r = subprocess.run([sys.executable, os.path.join(SK, "scripts", "route_guard.py"), svg],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    out = r.stdout or ""
    bad = sorted(set(re.findall(r"^\s+FAIL\s+(G\d+)", out, re.M)))
    m = re.search(r"G6\s+横断交叉 (\d+)", out)
    return bad, int(m.group(1)) if m else 0


ledger = json.load(open(LEDGER, encoding="utf-8"))
tmp = tempfile.mkdtemp()
print("一、考题逐张重出，与账比")
passed = 0
for name, want in sorted(ledger["cases"].items()):
    out = os.path.join(tmp, name)
    r = subprocess.run([sys.executable, os.path.join(SK, "scripts", "make.py"),
                        os.path.join(FX, name + ".json"), "--out", out, "--formats", "svg", "--name", "x"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    svgs = [f for f in os.listdir(out) if f.endswith(".svg")] if os.path.isdir(out) else []
    if r.returncode != 0 or not svgs:
        expect(False, f"{name} 出图", (r.stdout or "")[-300:] + (r.stderr or "")[-300:])
        continue
    bad, cross = guard(os.path.join(out, svgs[0]))
    passed += not bad
    expect(set(bad) <= set(want["fails"]),
           f"{name} 没过的判据 {bad or '无'} 不超出账上 {want['fails'] or '无'}")
    expect(cross <= want["cross"], f"{name} 交叉 {cross} 处不多于账上 {want['cross']} 处")
expect(passed >= ledger["passed_at_least"],
       f"判据全过 {passed} 张，不少于账上 {ledger['passed_at_least']} 张")

print("二、判据自己能失败：改前的坏图必须被拦")
for svg, must in sorted(ledger["bad"].items()):
    bad, _ = guard(os.path.join(FX, svg))
    expect(set(must) <= set(bad), f"{svg} 被 {'、'.join(must)} 拦下", f"实际不过 {bad}")

shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{len(fails)} 项未过" if fails else "\n全部通过")
sys.exit(1 if fails else 0)
