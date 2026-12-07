"""其余模块接底稿（功能 3-2）与法律分析层（1-10）的端到端测试：一份底稿 → V5、V8、V1、V6、V7 出成 → 同一编号核对通过；
再逐条改坏，看守得住不：产物少了一个标识、金额记载不一未裁决、模型起草的分析层给对外受众。"""
import json, os, re, subprocess, sys, tempfile, shutil, copy
HERE = os.path.dirname(os.path.abspath(__file__)); SCR = os.path.join(HERE, "..", "scripts"); sys.path.insert(0, SCR); SK = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "skills"))
fails = []
def expect(c, name, d=""):
    print(("  OK    " if c else "  FAIL  ") + name + ("" if c else f"  → {str(d)[:300]}"))
    if not c: fails.append(name)
def sh(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace"); return r.returncode, r.stdout + r.stderr
def chain(B, O):
    bp = os.path.join(O, "base.json"); json.dump(B, open(bp, "w", encoding="utf-8"), ensure_ascii=False)
    sh([sys.executable, f"{SCR}/project_more.py", bp, O, "V5", "V8", "V1", "V6"])
    if os.path.isfile(f"{O}/v5-case.json"): sh([sys.executable, "scripts/pipeline.py", f"{O}/v5-case.json", f"{O}/v5", "1,2"], cwd=f"{SK}/mqc-trial-confrontation-master")
    sh([sys.executable, f"{SK}/mqc-fact-chronology-master/scripts/build_page.py", f"{O}/v8-base.json", "-o", f"{O}/v8.html"])
    sh([sys.executable, "scripts/render.py", f"{O}/v1-relationship.json", f"{O}/v1"], cwd=f"{SK}/mqc-litigation-visual-redraw")
    if os.path.isfile(f"{O}/v6-waterfall.json"): sh([sys.executable, "scripts/make.py", f"{O}/v6-waterfall.json", "-o", f"{O}/v6"], cwd=f"{SK}/mqc-legal-chart-master")
    sh([sys.executable, f"{SCR}/project_more.py", bp, O, "V7"])
    sh([sys.executable, "scripts/build.py", f"{O}/v7", "--notes", "-o", f"{O}/v7/课件.pptx"], cwd=f"{SK}/mqc-legal-courseware-master")
    return sh([sys.executable, f"{SCR}/crosscheck_more.py", bp, O])

B0 = json.load(open(os.path.join(HERE, "..", "examples", "lending-analysis.nlv.json"), encoding="utf-8"))
B = copy.deepcopy(B0); B["coordinate"]["audience"] = ["团队内部"]
B["decisions"] = [{"of": "LF03", "pick": 1, "by": "律师", "why": "测试：按银行回单为准"}, {"of": "LF09", "pick": 1, "by": "律师", "why": "测试"}]
O = tempfile.mkdtemp(); rc, out = chain(B, O)
expect(rc == 0 and all(f"{m}：投影" in out for m in ("V5", "V8", "V1", "V6", "V7")) and "回不去 ['" not in out and "漏出 ['" not in out,
       "五个模块都从同一份底稿出成，产物标识全部回到底稿编号、无漏出", out)
expect(json.load(open(f"{O}/v6-waterfall.json", encoding="utf-8"))["title"] == "尚欠本金 30 万元", "瀑布图标题的数由程序算出（48−5−3−10）", "")
expect("emphasis" not in json.load(open(f"{O}/v6-waterfall.json", encoding="utf-8")), "律师没指定重点，图表不标重点", "")

# 改坏一：产物里少一个标识
svg = open(f"{O}/v1.svg", encoding="utf-8").read(); open(f"{O}/v1.svg", "w", encoding="utf-8").write(svg.replace('data-id="A03"', 'data-id="X99"', 1))
rc, out = sh([sys.executable, f"{SCR}/crosscheck_more.py", f"{O}/base.json", O])
expect(rc != 0 and "X99" in out and "A03" in out, "产物里标识被改：核对报回不去、漏出", out)

# 改坏二：金额记载不一未裁决 → 本金图不画，进取舍清单
B2 = copy.deepcopy(B); B2["decisions"] = []
O2 = tempfile.mkdtemp(); chain(B2, O2)
om = json.load(open(f"{O2}/取舍清单.json", encoding="utf-8"))
expect(not os.path.isfile(f"{O2}/v6-waterfall.json") and any(x["module"] == "V6" and "金额记载不一" in x["why"] for x in om), "金额不一未裁决：不替律师选，整张不画并写明", om)
import core
_, w = core.check(B2)
expect(any(x["rule"] == "待裁决" and "金额记载不一" in x["msg"] for x in w), "底稿核对提醒金额记载不一", "")

# 改坏三：模型起草的分析层，受众是法官 → V5 不出
B3 = copy.deepcopy(B); B3["coordinate"]["audience"] = ["审判人员"]
O3 = tempfile.mkdtemp(); chain(B3, O3)
om = json.load(open(f"{O3}/取舍清单.json", encoding="utf-8"))
expect(not os.path.isfile(f"{O3}/v5-case.json") and any(x["module"] == "V5" and "律师确认" in x["why"] for x in om), "分析层未经律师确认不上对外的图", om)
B3["analysis"]["by"] = "律师"; O4 = tempfile.mkdtemp(); chain(B3, O4)
expect(os.path.isfile(f"{O4}/v5-case.json"), "律师确认后可上对外的图", "")

# 改坏四：要件指向不存在的事实
B5 = copy.deepcopy(B); B5["analysis"]["parts"][0]["claim_bases"][0]["elements"][1]["facts_ref"] = ["LF99"]
e, _ = core.check(B5)
expect(any(x["path"].endswith("facts_ref[0]") for x in e), "要件指向不存在的事实：报错到路径", e[:2])

# 红线 12（第五十四条）：约定、推定的事不列进大事记，也不上时间轴，写进取舍清单
_O = tempfile.mkdtemp(); _bp = os.path.join(_O, "base.json")
json.dump(json.load(open(os.path.join(HERE, "..", "examples", "lending.nlv.json"), encoding="utf-8")), open(_bp, "w", encoding="utf-8"), ensure_ascii=False)
sh([sys.executable, f"{SCR}/project.py", _bp, _O])
_v4 = {f["fid"] for f in json.load(open(os.path.join(_O, "v4-casefile.json"), encoding="utf-8"))["facts"]}
_om = json.load(open(os.path.join(_O, "取舍清单.json"), encoding="utf-8"))
expect(not ({"LF04", "LF05", "LF07", "LF13"} & _v4) and any(o["id"] == "LF04" and o["module"] == "V4" and "第五十四条" in o["why"] for o in _om),
       "约定的事（借期、利率、保证）不列进大事记，写进取舍清单", sorted(_v4))
_B = json.load(open(_bp, encoding="utf-8")); _r = next(e for e in _B["elements"] if e["type"] == "法律关系"); _r["state"] = "约定"
json.dump(_B, open(_bp, "w", encoding="utf-8"), ensure_ascii=False); sh([sys.executable, f"{SCR}/project_more.py", _bp, _O, "V1"])
_e = next(x for x in json.load(open(os.path.join(_O, "v1-relationship.json"), encoding="utf-8"))["edges"] if x["from"] == _r["from"] and x["to"] == _r["to"])
expect(_e["label"].endswith("（约定）"), "V1 一律实线：约定的关系在关系名后写明「约定」，不画成已成立", _e)
shutil.rmtree(_O, ignore_errors=True)

# 金额记载不一与分项（V0 复杂材料实测：一句判决主文里的设计费、违约金、保理成本被当成记载不一，一个案子问了律师 10 处）
R_ = lambda d, a, ln=1: dict(d=d, amt=a, ln=ln)
AV = core.amount_view
expect(AV([R_("M1", 500000), R_("M2", 480000)])[0] == "不一", "两份材料金额无交集（借条 50 万、回单 48 万）：不一")
expect(AV([R_("M1", 1024001), R_("M1", 23047.05), R_("M1", 17392)])[0] == "分项", "同一句里设计费、保理成本、违约金：分项，不问律师")
expect(AV([R_("M1", 331368.2), R_("M1", 308321.15), R_("M1", 23047.05)]) == ("分项", 331368.2), "合计和它的分项：分项，用合计")
expect(AV([R_("M1", 302356), R_("M1", 302956)])[0] == "不一", "同一份材料两个金额只差一位数字：像笔误，问律师")
expect(AV([R_("M1", 1675037), R_("M2", 1675037), R_("M2", 600000)])[0] == "分项", "两份材料有共同的金额、另一份多写一项：分项")
expect(AV([R_("M1", 500000, 3), R_("M1", 450000, 9)])[0] == "不一", "同一份材料不同的两处写了不同金额、又不是合计分项：仍算不一（不改差）")
expect(AV([R_("M1", 302356, 11), R_("M1", 151352, 8), R_("M1", 151004, 8)]) == ("分项", 302356), "合计在另一行、分项在一行：分项，用合计")
expect(AV([R_("M1", 331368.2, 19), R_("M1", 308321.15, 11), R_("M1", 23047.05, 19)]) == ("分项", 331368.2), "合计与分项分在几行：分项，用合计")
expect(AV([dict(d="T", ln=3, amt=308321.15, q="合同A｜结算款｜308321.15"), dict(d="T", ln=4, amt=69300, q="合同B｜结算款｜69300"),
           dict(d="M1", ln=13, amt=308321.15), dict(d="M1", ln=13, amt=69300)])[0] == "分项", "表格各行的数（债权明细表）：分项")
expect(AV([R_("M1", 5000)]) == ("一", 5000) and AV([dict(d="M1")]) == ("无", None), "一个金额、没有金额")

for d in (O, O2, O3, O4): shutil.rmtree(d, ignore_errors=True)
print(f"\n{len(fails)} 项未过" if fails else "\n全部通过"); sys.exit(1 if fails else 0)
