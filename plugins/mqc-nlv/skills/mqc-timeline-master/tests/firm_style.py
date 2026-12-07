#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自定义风格（2026-12-06）：V2 时间轴认 V7 课件做出的风格文件，规矩与 V3 关系图同一份（V1 firm_accent.py）。
  一、奇川风、标红一项：图上深红全换成主色，其余颜色一个不变；主色换回去，与不用自定义风格的图逐字相同；
  二、PPTX 跟着换（幻灯片与主题色）；
  三、拦得住：白描、底不对、灰色主色；firm 清除 之后照所选风格出；
  四、选完自定义风格又改了风格（底对不上）：不出自定义风格，照实说。
用的是虚构的自定义风格与虚构的材料。"""
import json, os, re, shutil, subprocess, sys, tempfile, zipfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); PL = os.path.join(HERE, "..", "scripts", "pipeline.py")
fails = 0
def ok(c, m, extra=""):
    global fails
    print(("  OK  " if c else "  FAIL") + "  " + m + ("" if c else f"  → {str(extra)[-300:]}")); fails += not c
SENTS = ["2023年1月10日，甲公司与乙公司签订《买卖合同》。", "2023年3月1日，甲公司交付设备。",
         "2023年5月20日，乙公司提出质量异议。", "2024年3月1日，甲公司起诉。"]
SK = [{"id": str(i + 1), "src_sids": [i], "date": dt, "raw": raw, "certainty": "exact", "kind": "occur"}
      for i, (dt, raw) in enumerate((("2023/1/10", "2023年1月10日"), ("2023/3/1", "2023年3月1日"),
                                     ("2023/5/20", "2023年5月20日"), ("2024/3/1", "2024年3月1日")))]
ITEMS = [{"id": "1", "src_sids": [0], "head": "甲公司与乙公司签订《买卖合同》"},
         {"id": "2", "src_sids": [1], "head": "甲公司交付设备"},
         {"id": "3", "src_sids": [2], "head": "乙公司提出质量异议"},
         {"id": "4", "src_sids": [3], "head": "甲公司起诉"}]
FS = {"schema": "mqc-nlv/firm-style@1", "name": "虚构律所风", "base": "奇川风", "colors": {"accent": "#1E4E8C"}}
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
def case(style="奇川风", firm=None, extra=()):
    d = tempfile.mkdtemp(prefix="nlv-firm-")
    st = {"sentences": SENTS, "files": ["材料一.txt"], "origin": ["材料一.txt"] * 4, "cap": 60, "cap_title": 30,
          "title": "甲乙买卖合同纠纷经过", "skeleton": SK, "style": style, "formats": ["svg", "pptx"]}
    if style == "奇川风":
        st.update(emphasis="3", emphasis_source="user")
    json.dump(st, open(os.path.join(d, "state.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(ITEMS, open(os.path.join(d, "items.json"), "w", encoding="utf-8"), ensure_ascii=False)
    if firm is not None:
        json.dump(firm, open(os.path.join(d, "firm.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return d
def run(d, *a):
    r = subprocess.run([sys.executable, PL, *a], cwd=d, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=600, env=ENV)
    return r.returncode, r.stdout + r.stderr
col = lambda s: {c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}\b", re.sub(r"<svg[^>]*>", "", s, count=1))}
strip = lambda s: re.sub(r"<svg[^>]*>", "", s, count=1)
ds = []
try:
    d0 = case(); ds.append(d0); rc0, o0 = run(d0, "render", "out.svg")
    d1 = case(firm=FS); ds.append(d1)
    rcf, of = run(d1, "firm", "firm.json")
    ok(rcf == 0 and "#1E4E8C" in of, "firm 命令认风格文件", of)
    rc1, o1 = run(d1, "render", "out.svg")
    a = open(os.path.join(d0, "out.svg"), encoding="utf-8").read() if rc0 == 0 else ""
    b = open(os.path.join(d1, "out.svg"), encoding="utf-8").read() if rc1 == 0 else ""
    ok(rc0 == 0 and "#991B1B" in col(a), "对照图（奇川风、标红一项）有深红", o0)
    ok(rc1 == 0 and "#991B1B" not in col(b) and "#1E4E8C" in col(b), "自定义风格：深红全换成主色", o1)
    sys.path.insert(0, os.path.join(HERE, "..", "..", "mqc-litigation-visual-redraw", "scripts"))
    import firm_accent as FA
    ok(col(a) - {"#991B1B", "#E8D5D5"} == col(b) - {"#1E4E8C", FA.sub_tint("#1E4E8C")}, "其余颜色一个不变",
       sorted(col(a) ^ col(b)))
    ok(strip(FA.normalize(b)) == strip(a), "主色换回去，与不用自定义风格的图逐字相同")
    ok("自定义风格：「虚构律所风」" in o1, "出图时说明用了自定义风格", o1)
    pp = os.path.join(d1, "out.pptx")
    if os.path.exists(pp):
        z = zipfile.ZipFile(pp); blob = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
        ok("1E4E8C" in blob and "991B1B" not in blob.upper(), "PPTX 跟着换（幻灯片与主题色）")
    else:
        print("  SKIP  本机没出 PPTX，跳过 PPTX 一项")
    # 三、拦得住
    for why, style, fs, key in [("白描", "白描", FS, "白描"), ("底不对", "歸藏风", FS, "请改选"),
                                ("灰色主色", "奇川风", dict(FS, colors={"accent": "#555B60"}), "灰")]:
        d = case(style=style, firm=fs); ds.append(d)
        rc, o = run(d, "firm", "firm.json")
        ok(rc != 0 and key in o and "firm" not in json.load(open(os.path.join(d, "state.json"), encoding="utf-8")),
           f"拦住：{why}", o)
    rc, o = run(d1, "firm", "清除"); rc2, o2 = run(d1, "render", "out.svg")
    c2 = open(os.path.join(d1, "out.svg"), encoding="utf-8").read()
    ok(rc == 0 and "data-nlv-firm" not in c2 and "#991B1B" in col(c2), "firm 清除：照所选风格出", o2)
    # 四、选完自定义风格又改风格
    d4 = case(firm=FS); ds.append(d4); run(d4, "firm", "firm.json")
    s4 = json.load(open(os.path.join(d4, "state.json"), encoding="utf-8")); s4["style"] = "白描"; s4.pop("emphasis", None)
    json.dump(s4, open(os.path.join(d4, "state.json"), "w", encoding="utf-8"), ensure_ascii=False)
    rc, o = run(d4, "render", "out.svg")
    ok(rc == 0 and "自定义风格没有用上" in o and "data-nlv-firm" not in open(os.path.join(d4, "out.svg"), encoding="utf-8").read(),
       "改成白描后：不出自定义风格，照实说", o)
finally:
    for d in ds:
        shutil.rmtree(d, ignore_errors=True)
print("\n  全部通过" if not fails else f"\n  {fails} 项不过"); sys.exit(1 if fails else 0)
