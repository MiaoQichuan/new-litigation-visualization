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

for d in (O, O2, O3, O4): shutil.rmtree(d, ignore_errors=True)
print(f"\n{len(fails)} 项未过" if fails else "\n全部通过"); sys.exit(1 if fails else 0)
