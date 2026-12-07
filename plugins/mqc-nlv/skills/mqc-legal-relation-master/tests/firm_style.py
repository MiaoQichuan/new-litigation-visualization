#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自定义风格（2026-12-06）：认 V7 课件做出的风格文件，重点换成主色，其余照基础风格。
  一、奇川风底：图上深红全换成主色、别的一个颜色不变；把主色换回去，与奇川风的图逐字相同；判据全过；
  二、导出物（PPTX、draw.io）跟着换；交付指纹记下自定义风格，verify 认得出原样；
  三、歸藏风底：克莱因蓝换成主色，判据全过；
  四、拦得住：白描、底不对、灰色主色、太浅的主色（白纸上看不清）、没有名字；
  五、改坏判得出：自定义风格的图里混进别的颜色，G19 不过；
  六、不给自定义风格：出图与原来逐字节相同（随包示例不受影响）。
用的是虚构的自定义风格，不是哪家律所的真模板。"""
import json, os, re, shutil, subprocess, sys, tempfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); SK = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(SK, "scripts"))
import firm, guard_lib
MAKE = os.path.join(SK, "scripts", "make.py"); DEMO = os.path.join(SK, "examples", "relations-demo.json")
fails = 0
def ok(c, m, extra=""):
    global fails
    print(("  OK  " if c else "  FAIL") + "  " + m + ("" if c else f"  → {extra}")); fails += not c
T = tempfile.mkdtemp()
def W(name, obj):
    p = os.path.join(T, name); json.dump(obj, open(p, "w", encoding="utf-8"), ensure_ascii=False); return p
FS = {"schema": "mqc-nlv/firm-style@1", "name": "虚构律所风", "base": "奇川风",
      "colors": {"accent": "#1E4E8C", "paper": "#FFFFFF", "ink": "#333333", "ink2": "#585E6A"}}
def make(out, choice, *args):
    r = subprocess.run([sys.executable, MAKE, DEMO, "--out", out, "--choice", W("c.json", choice), *args],
                       capture_output=True, text=True, encoding="utf-8")
    return r
cq = {"style": "奇川风", "emphasis": {"nodes": ["ACTUAL"], "edges": [6]}, "formats": ["svg", "pptx", "drawio"]}
o0, o1 = os.path.join(T, "base"), os.path.join(T, "firm")
r0 = make(o0, cq); r1 = make(o1, cq, "--firm", W("f.json", FS))
a = open(os.path.join(o0, "demo-qichuan.svg"), encoding="utf-8").read()
b = open(os.path.join(o1, "demo-qichuan-firm.svg"), encoding="utf-8").read()
col = lambda s: {c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}\b", re.sub(r"<svg[^>]*>", "", s, count=1))}
ok(r1.returncode == 0 and "#991B1B" not in col(b) and "#1E4E8C" in col(b), "奇川风底：深红全换成主色", r1.stdout[-300:] + r1.stderr[-300:])
ok(col(a) - {"#991B1B", "#E8D5D5"} == col(b) - {"#1E4E8C", firm.sub_tint("#1E4E8C")}, "其余颜色一个不变")
strip = lambda s: re.sub(r"<svg[^>]*>", "", s, count=1)
ok(strip(firm.normalize(b)) == strip(a), "主色换回去，与奇川风的图逐字相同（版式、线、字都没动）")
ok("判据：全部通过" in r1.stdout and "自定义风格「虚构律所风」" in r1.stdout, "判据全过，交付说明写明自定义风格", r1.stdout[-400:])
import zipfile
_z = zipfile.ZipFile(os.path.join(o1, "demo-qichuan-firm.pptx"))
px = "".join(_z.read(n).decode("utf-8", "ignore") for n in _z.namelist() if n.startswith("ppt/slides/") and n.endswith(".xml"))
th = "".join(_z.read(n).decode("utf-8", "ignore") for n in _z.namelist() if n.startswith("ppt/theme/") and n.endswith(".xml"))
ok("1E4E8C" in px and "991B1B" not in px.upper(), "PPTX 跟着换")
ok(th and "991B1B" not in th.upper(), "PPTX 主题色里的深红也换掉", th[:120])
dx = open(os.path.join(o1, "demo-qichuan-firm.drawio"), encoding="utf-8").read()
ok("1E4E8C" in dx and "991B1B" not in dx.upper(), "draw.io 跟着换")
fp = json.load(open(os.path.join(o1, "demo-qichuan-firm-fingerprint.json"), encoding="utf-8"))
ok(fp.get("firm", {}).get("accent") == "#1E4E8C", "交付指纹记下自定义风格")
v = subprocess.run([sys.executable, os.path.join(SK, "scripts", "verify.py"), o1], capture_output=True, text=True, encoding="utf-8")
ok(v.returncode == 0 and "全部原样" in v.stdout, "verify 认得出原样", v.stdout[-300:])
# 五、改坏：混进别的颜色
bad = b.replace("#1F2933", "#2A6F2A", 1); pb = os.path.join(T, "bad.svg"); open(pb, "w", encoding="utf-8").write(bad)
g = {x["name"]: x for x in guard_lib.check(pb)[1]}
ok(not g["G19"]["ok"], "自定义风格的图混进别的颜色：G19 判不过", g["G19"]["msg"])
# 三、歸藏风底
o2 = os.path.join(T, "gz"); r2 = make(o2, {"style": "歸藏风", "emphasis": {"nodes": [], "edges": []}}, "--firm", W("fg.json", dict(FS, base="歸藏风")))
s2 = open(os.path.join(o2, "demo-guizang-firm.svg"), encoding="utf-8").read() if r2.returncode == 0 else ""
ok(r2.returncode == 0 and "#002FA7" not in col(s2) and "#1E4E8C" in col(s2) and "判据：全部通过" in r2.stdout, "歸藏风底：克莱因蓝换成主色，判据全过", r2.stdout[-300:] + r2.stderr[-200:])
# 三之二、直接给一个颜色（2026-12-07）：不必有风格文件，新写法 --custom-style
o3 = os.path.join(T, "hex"); r3 = make(o3, cq, "--custom-style", "#1E4E8C")
s3 = open(os.path.join(o3, "demo-qichuan-firm.svg"), encoding="utf-8").read() if r3.returncode == 0 else ""
ok(r3.returncode == 0 and "#1E4E8C" in col(s3) and "#991B1B" not in col(s3) and "判据：全部通过" in r3.stdout,
   "直接给颜色（--custom-style \"#1E4E8C\"）：照样只换重点色、判据全过", r3.stdout[-300:] + r3.stderr[-200:])
# 四、拦得住
for why, choice, fs, key in [
    ("白描", {"style": "白描", "emphasis": {"nodes": [], "edges": []}}, FS, "白描"),
    ("底不对", {"style": "歸藏风", "emphasis": {"nodes": [], "edges": []}}, FS, "请改选"),
    ("灰色主色", cq, dict(FS, colors={"accent": "#555B60"}), "灰"),
    ("太浅的主色", cq, dict(FS, colors={"accent": "#7FB3E6"}), "对比度"),
    ("没有名字", cq, dict(FS, name=""), "名字")]:
    r = make(os.path.join(T, "x"), choice, "--firm", W("x.json", fs))
    ok(r.returncode != 0 and key in (r.stdout + r.stderr), f"拦住：{why}", (r.stdout + r.stderr)[-200:])
# 六、不给自定义风格：与不带这项改动时逐字节同（随包示例另由不改差闸门核）
ok("data-nlv-firm" not in a, "不给自定义风格：图上没有自定义风格的标记")
shutil.rmtree(T, ignore_errors=True)
print("\n  全部通过" if not fails else f"\n  {fails} 项不过"); sys.exit(1 if fails else 0)
