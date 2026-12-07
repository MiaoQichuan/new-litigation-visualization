# -*- coding: utf-8 -*-
"""E5 第 1 轮查出的引擎缺陷，逐条的测试（12-06）：
1 律师对记载不一说「你看着办」→ 先不定；律师对材料类型说「你看着办」→ 模型建议、待律师确认，方案里请律师一并确认
2 律师在同意处提修改 → 认出改哪一问就重记、方案重拟再问；认不出就说清各项怎么改
3 有图没出成 → 同一编号核对不崩，已出的照核，没出成的写明不核
4 同一份材料（按内容）不收两次"""
import os, sys, json, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
NLV = os.path.join(HERE, "..", "scripts", "nlv.py"); TD = os.path.join(HERE, "testdata")
sys.path.insert(0, HERE); import _td; TDM = _td.mat_dir(); fails = []


def run(*a):
    r = subprocess.run([sys.executable, NLV, *a], capture_output=True, text=True, encoding="utf-8")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def st(c):
    return json.load(open(os.path.join(c, ".nlv", "state.json"), encoding="utf-8"))


def expect(cond, name, detail=""):
    print(("  OK    " if cond else "  FAIL  ") + name + ("" if cond else f"  → {str(detail)[:300]}"))
    if not cond:
        fails.append(name)


def sim(case, **env):
    e = dict(os.environ, **env)
    return subprocess.run([sys.executable, os.path.join(HERE, "sim_lending.py"), case], capture_output=True, text=True, encoding="utf-8", env=e)


# 1a 记载不一「你看着办」→ 先不定，不替律师选
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1", SIM_LEAVE_D="1")
s = st(c)
expect(all(d["of"] != "LF06" for d in s.get("decisions", [])), "记载不一说你看着办：不替律师选", s.get("decisions"))
expect(s["said"]["D-LF06"][-1].get("读作", "").startswith("先不定"), "记下律师原话，并写明读作先不定", s["said"].get("D-LF06"))
rc, out = run("next", c)
expect("同意按这个方案出图吗" in out, "不再卡在这一问，走到方案", out[-300:])

# 1b 材料类型「你看着办」
c = tempfile.mkdtemp(); run("init", c); [run("said", c, q, t) for q, t in (("Q1", "法官"), ("Q2", "庭前"), ("Q3", "借款已交付"), ("P", "原告"))]; run("next", c)
rc, out = run("add", c, os.path.join(TDM, "借条.txt"), "--as", "你看着办")
expect(rc != 0 and "--by 模型" in out and not st(c)["materials"], "材料类型你看着办：请模型提一个，带 --by 模型", out)
rc, out = run("add", c, os.path.join(TDM, "借条.txt"), "--as", "书证", "--by", "模型")
expect(rc == 0 and st(c)["materials"][0]["kind_by"] == "模型建议、待律师确认", "模型提的类型标明待律师确认", st(c)["materials"])
rc, out = run("add", c, os.path.join(TDM, "借条-复印件.txt"), "--as", "书证", "--by", "随便")
expect(rc != 0, "--by 只收律师、模型", out)

c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1", SIM_MODEL_KIND="1")
rc, out = run("next", c)
expect("材料类型是模型建议的" in out and "L-01" in out, "方案里集中列出模型建议的材料类型，请律师确认", out[-500:])
fp0 = st(c)
rc, out = run("said", c, "OK", "L-01 改成陈述")
s = st(c); m1 = s["materials"][0]
expect(m1["kind"] == "statement" and m1["kind_by"] == "律师" and "approval" not in s, "律师在同意处改材料类型：照改、标律师，不算同意", m1)
rc, out = run("said", c, "OK", "同意")
s = st(c)
expect(s.get("approval") and all(m["kind_by"] != "模型建议、待律师确认" for m in s["materials"]), "同意方案即确认其余模型建议的类型", [m["kind_by"] for m in s["materials"]])
rc, out = run("next", c)
expect(st(c)["stage"] == 4 and st(c).get("ledger"), "确认类型不改方案指纹，同意后直接出图", out[-300:])

# 2 同意处提修改
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1")
rc, out = run("said", c, "OK", "受众改成客户")
s = st(c)
expect(s["coords"]["受众"]["value"] == "客户" and "approval" not in s, "「受众改成客户」：重记受众，不算同意", s["coords"].get("受众"))
expect(s["said"].get("改动") and s["said"]["改动"][-1]["q"] == "Q1", "改动留痕", s["said"].get("改动"))
rc, out = run("next", c)
expect("同意按这个方案出图吗" in out and "给客户看" in out, "方案按新受众重拟，再请律师同意", out[-400:])
rc, out = run("said", c, "OK", "改成庭审时用")
expect(st(c)["coords"]["时间"]["value"] == "庭审时", "「改成庭审时用」：重记时间", st(c)["coords"].get("时间"))
rc, out = run("said", c, "OK", "重点改成第一笔交付")
expect(st(c)["said"]["K"][-1]["text"] == "重点改成第一笔交付", "改重点：重记重点", st(c)["said"].get("K"))
rc, out = run("said", c, "OK", "这里不太对，再看看")
expect(rc != 0 and "Q1" in out and "D-编号" in out, "认不出改哪一项：不猜，说清各项怎么改", out)

# 3 有图没出成：核对不崩
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1")
run("said", c, "D-LF06", "以还款转账记录为准")     # 上简表后 V4 判据 X8 拦下（见 test_e4 第 4 项）
run("said", c, "OK", "同意"); rc, out = run("next", c)
s = st(c); led = {x["m"]: x for x in s.get("ledger", [])}
expect(led.get("V4") and not led["V4"]["ok"], "前提：V4 没出成", s.get("ledger"))
expect("没出成的不核：V4" in (s.get("crosscheck") or "") and "已出的图全部回到底稿编号" in s["crosscheck"], "已出的照核，没出成的写明不核", s.get("crosscheck"))

# 4 同一份材料不收两次
c = tempfile.mkdtemp(); run("init", c); [run("said", c, q, t) for q, t in (("Q1", "法官"), ("Q2", "庭前"), ("Q3", "借款已交付"), ("P", "原告"))]; run("next", c)
run("add", c, os.path.join(TDM, "借条.txt"), "--as", "书证")
d2 = tempfile.mkdtemp(); p2 = os.path.join(d2, "另一个名字.txt"); open(p2, "w", encoding="utf-8").write(open(os.path.join(TDM, "借条.txt"), encoding="utf-8").read() + "\n\n")
rc, out = run("add", c, p2, "--as", "书证")
expect(rc != 0 and "内容相同" in out and len(st(c)["materials"]) == 1, "换了文件名、内容相同：不收", out)
rc, out = run("add", c, os.path.join(TDM, "借条-复印件.txt"), os.path.join(TDM, "借条-复印件.txt"), "--as", "书证")
expect(rc != 0 and len(st(c)["materials"]) == 1, "一次加两份相同的：一份都不加", out)

# 5（第 2 轮查出）文字稿没有页码：引擎按行号补定位，V4 不再因缺定位拒绝出表
c = tempfile.mkdtemp(); sim(c)
s = st(c); led = {x["m"]: x for x in s.get("ledger", [])}
b = json.load(open(os.path.join(c, ".nlv", "base.json"), encoding="utf-8"))
expect(all(r.get("loc") for e in b["elements"] for r in e.get("recs") or [] if isinstance(r.get("ln"), int)), "写了行号的记载都有定位", "")
expect("A2" not in (led.get("V4") or {}).get("note", ""), "V4 不再报缺定位", led.get("V4"))
# 6 fallback 用在三问以外：说清怎么办，不报堆栈
c = tempfile.mkdtemp(); run("init", c)
rc, out = run("fallback", c, "V1")
expect(rc != 0 and "said" in out and "Traceback" not in out, "fallback 用错问题号：说清用 said 照记", out)

# 7（第 2 轮被测模型指出）金额记载不一也问律师；同一句里的两个日期提示可能是期间起止
c = tempfile.mkdtemp(); r = sim(c, STOP_BEFORE_OK="1")
expect("D-LF09" in st(c)["said"] and "金额记载不一" in r.stdout, "金额记载不一（现金还款 2 万、3 万）也逐条问律师", r.stdout[-300:])
sys.path.insert(0, os.path.join(HERE, "..", "scripts")); import nlv as N
fake = {"mname": {"L-01": "借条"}, "elements": [{"id": "F01", "type": "事实", "text": "借期"}]}
same = [(0, {"d": "L-01", "ln": 0, "q": "自2023年3月1日至2024年2月29日", "p": "day", "s": "2023-03-01"}), (1, {"d": "L-01", "ln": 0, "q": "自2023年3月1日至2024年2月29日", "p": "day", "s": "2024-02-29"})]
expect("同一句" in N.conflict_text(fake, "F01", same), "两条记载引同一句：提示可能是期间起止", "")

# 8 其余模块进流程（3-2）：给团队内部看、金额裁决过 → 方案多出本金去向图与案件看板，V1 列为落选的候选画法；出图后同一编号核对覆盖它们
c = tempfile.mkdtemp(); r = sim(c, STOP_BEFORE_OK="1", SIM_TEAM="1")
rc, out = run("next", c)
expect("V6 本金去向图" in out and "V8 案件看板" in out and "落选的候选画法：V1" in out, "方案列出 V6、V8，V1 写成落选的候选画法及理由", out[-600:])
run("said", c, "OK", "同意"); rc, out = run("next", c)
s = st(c); led = {x["m"]: x for x in s.get("ledger", [])}
expect(led.get("V6", {}).get("ok") and led.get("V8", {}).get("ok"), "V6、V8 由引擎出成并记账", s.get("ledger"))
expect("回到底稿编号" in (s.get("crosscheck") or "") and "未通过" not in s["crosscheck"] and {"V6", "V8"} <= set(s.get("crosscheck_mods") or []),
       "同一编号核对含 V6、V8 并通过", (s.get("crosscheck"), s.get("crosscheck_mods")))
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1"); rc, out = run("next", c)
expect("V8" not in out, "给法官看的方案里没有案件看板（探索式不给对外受众）", out[-400:])

# 8b 引擎自己拼底稿时，有行号没定位的记载一律补「第 N 行」（修错前置之外的第二道，管引擎内部合并的记载）
fake = {"coords": {}, "materials": [], "elements": [{"id": "F01", "type": "事实", "recs": [{"d": "L-01", "ln": 4, "q": "x"}]}], "inferences": {}, "links": []}
expect(N.base_of(fake)["elements"][0]["recs"][0].get("loc") == "第 5 行", "底稿里有行号没定位的记载，引擎补定位", N.base_of(fake)["elements"][0])

# 9 重点只来自律师，且真的画到图上（第五十七条；R0：AI 自定深红）；风格由律师选、不选用默认并标明（第十条）
c0 = tempfile.mkdtemp(); r_ = sim(c0, STOP_BEFORE_OK="1")
expect("图用什么风格" in r_.stdout and "S" not in (st(c0).get("pending") or {}) and st(c0).get("style"), "出图前问风格", r_.stdout[-300:])
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1", SIM_K="1、2、3")
expect(st(c).get("k_pending", "").startswith("重点至多两处"), "律师说了三处重点：不收，再问", st(c).get("k_pending"))
rc, out = run("said", c, "K", "R03")
expect(st(c).get("focus") == ["R03"], "说编号：记成重点", st(c).get("focus"))
run("said", c, "S", "默认"); rc, out = run("next", c)
expect("重点：R03" in out and "风格：奇川风" in out, "方案写明重点与风格", out[-400:])
s_ = st(c); expect(s_["style"]["source"].startswith("默认"), "律师说默认：风格标「默认（律师没选）」", s_.get("style"))
run("said", c, "OK", "同意"); run("next", c)
ch = json.load(open(os.path.join(c, ".nlv", "out", "v3-choice.json"), encoding="utf-8"))
expect(ch["emphasis"]["edges"] and ch["label"] == "律师指定", "关系图的重点来自律师指定的那条关系", ch)
svg = open(next(os.path.join(c, ".nlv", "out", "v3", f) for f in os.listdir(os.path.join(c, ".nlv", "out", "v3")) if f.endswith(".svg")), encoding="utf-8").read()
expect('data-nlv-style="奇川风"' in svg, "关系图按所选风格出", "")
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1", SIM_STYLE="用歸藏风")
run("said", c, "OK", "同意"); run("next", c)
svg = open(next(os.path.join(c, ".nlv", "out", "v3", f) for f in os.listdir(os.path.join(c, ".nlv", "out", "v3")) if f.endswith(".svg")), encoding="utf-8").read()
expect('data-nlv-style="歸藏风"' in svg and st(c)["style"]["source"] == "律师原话", "律师选歸藏风：关系图按歸藏风出", "")
m2 = json.load(open(os.path.join(c, ".nlv", "out", "v2-map.json"), encoding="utf-8"))
expect(not any(e.get("emphasis") for e in m2["events"]), "律师没指定重点：时间轴一处不标", "")

# 10 代理方（缪律师 12-06 定 A）：律师说名称或身份，进料后对到底稿主体；对不上就列主体再问；你看着办记未说明，不猜
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1")
b_ = N.base_of(st(c))
expect(st(c).get("client") == ["A01"] and b_["coordinate"]["client"] == ["A01"], "「代理原告张三」对到 A01，进底稿坐标", st(c).get("client"))
c = tempfile.mkdtemp(); r_ = sim(c, STOP_BEFORE_OK="1", SIM_P="代理赵六")
expect("client" not in st(c) and "对不上底稿里的哪一方" in r_.stdout, "名称对不上：列出主体再问，不猜", r_.stdout[-300:])
rc, out = run("said", c, "P", "2"); run("next", c)
expect(st(c).get("client") == ["A02"], "律师说序号：对到那一方", st(c).get("client"))
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1", SIM_P="你看着办")
expect(st(c).get("client") == [], "你看着办：代理方记未说明，不替律师定", st(c).get("client"))

# 11（第 3 轮）出图被 V4 按事项名拦下：引擎让模型改事项名、改完重出图；只改概括类文字，留痕；改到第 3 次仍不过就交律师
c = tempfile.mkdtemp(); sim(c)
f_ = next(e["id"] for e in st(c)["elements"] if e.get("type") == "事实" and e["id"] in {x for x in json.load(open(os.path.join(c, ".nlv", "out", "ids.json"), encoding="utf-8")).get("V4", {})})
rc, out = run("retitle", c, f_, "签署借条并约定违约责任"); rc, out = run("next", c)
expect("事项名不合规" in out and f_ in out and "retitle" in out, "V4 按事项名拦下：让模型改事项名，说清哪件、为什么", out[-400:])
rc, out = run("retitle", c, f_, "王五签署保证条款"); rc, out = run("next", c)
s_ = st(c); led = {x["m"]: x for x in s_["ledger"]}
expect(led["V4"]["ok"] and len(s_["retitles"]) == 2 and s_["retitles"][-1]["after"] == "王五签署保证条款", "改好后重出图，V4 出成，改动留痕", led["V4"])
rc, out = run("retitle", c, "F99", "x")
expect(rc != 0, "不存在的事实不改", out)
rc, out = run("retitle", c, f_, "这是一个超过二十四个字的非常非常非常长的事项名称写法啊")
expect(rc != 0, "事项名过长不收", out)

# 12（第 3 轮）同一笔被拆成两件「借款交付」、金额不同：方案里请律师留意（引擎看不见记载不一时的兜底）
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1")
s_ = N.load(c)            # 测试用引擎自己的读写（带封签），模拟「模型把同一笔抽成了两件事」
g = next(e for e in s_["elements"] if e.get("role") == "借款交付"); g2 = json.loads(json.dumps(g)); g2["id"] = "LF98"
g["recs"] = [dict(r, amt=50) for r in g["recs"]]; g2["recs"] = [dict(g2["recs"][0], amt=48)]; s_["elements"].append(g2)
N.save(c, s_)
rc, out = run("next", c)
expect("请您留意" in out and "LF98" in out and "同一笔" in out, "两件借款交付金额不同：方案里请律师看是不是同一笔", out[-500:])

# 13（第 4 轮）同一件事日期、金额都不一（借条 3 月 1 日 50 万，回单 3 月 3 日 48 万）：两样一并问，不让日期挡住金额
both = {"mname": {"L-01": "借条", "L-02": "银行转账回单"}, "elements": [{"id": "F01", "type": "事实", "text": "出借", "recs": [
    {"d": "L-01", "ln": 0, "q": "今借到", "p": "day", "s": "2023-03-01", "amt": 500000},
    {"d": "L-02", "ln": 1, "q": "金额 480,000", "p": "day", "s": "2023-03-03", "amt": 480000},
    {"d": "L-02", "ln": 2, "q": "附言", "amt": 480000}]}]}
cf = dict(N.conflicts(both)); t_ = N.conflict_text(both, "F01", cf["F01"]) if "F01" in cf else ""
expect("日期和金额记载不一" in t_ and "500000" in t_ and "480000" in t_ and "2023-03-03" in t_ and "时间轴和算数的图" in t_,
       "日期与金额都不一：一并列出，各条的日期与金额都给律师看", t_)
expect(len(cf.get("F01") or []) == 3 and "未写日期" in t_, "只记了金额的那条也列进来，日期写「未写日期」", t_)
only_d = {"mname": both["mname"], "elements": [{"id": "F01", "type": "事实", "text": "出借", "recs": [dict(r, amt=500000) for r in both["elements"][0]["recs"][:2]]}]}
t2 = N.conflict_text(only_d, "F01", dict(N.conflicts(only_d))["F01"])
expect("的日期记载不一" in t2 and "金额" not in t2.split("以哪一条")[0], "只有日期不一：照旧只问日期", t2)

# 14（第 6 轮）一件事的记载超过 8 条：不崩，序号接着编；律师说「⑨」「第 10 条」都认得
many = {"mname": {f"L-{k:02d}": f"材料{k}" for k in range(1, 23)}, "elements": [{"id": "F01", "type": "事实", "text": "出借", "recs": [
    {"d": f"L-{k:02d}", "ln": 0, "q": "x", "p": "day", "s": f"2023-03-{k:02d}", "amt": 1000 * k} for k in range(1, 23)]}]}
try:
    t_ = N.conflict_text(many, "F01", dict(N.conflicts(many))["F01"])
except Exception as e_:
    t_ = f"崩了：{type(e_).__name__}"
expect("⑨ 材料9" in t_ and "⑳ 材料20" in t_ and "（22） 材料22" in t_, "记载超过 8 条：不崩，二十条后用（21）这样的序号", t_[:200])

# 15（功能 1-11）律师的决定与质检结论进底稿：走完全程后，底稿 base.json 里有每一问的律师原话、同意方案、出图台账与同一编号核对，核对器认它
c = tempfile.mkdtemp(); sim(c)
bp = os.path.join(c, ".nlv", "base.json")
b_ = json.load(open(bp, encoding="utf-8")) if os.path.isfile(bp) else {}
kinds = {x["kind"] for x in b_.get("changes") or []}
qs = {x.get("q") for x in b_.get("changes") or [] if x["kind"] == "律师答"}
expect({"律师答", "同意方案"} <= kinds and {"Q1", "Q2", "Q3", "P", "K", "S", "OK"} <= qs, "底稿 changes 记下每一问的律师原话与同意方案", sorted(qs))
expect(any(x["kind"] == "出图" for x in b_.get("qc") or []) and any(x["kind"] == "同一编号核对" for x in b_.get("qc") or []),
       "底稿 qc 记下出图台账与同一编号核对", b_.get("qc"))
import core as C_
expect(not C_.check(b_)[0], "带留痕与质检的底稿过核对器", C_.check(b_)[0][:2])

# 16（功能 3-9）律师点名也出落选的画法：「关系图也出 V1」→ 方案加上 V1、重请同意；同意后 V1 出成，同一编号核对覆盖它
c = tempfile.mkdtemp(); sim(c, STOP_BEFORE_OK="1")
rc, out = run("next", c)
expect("也出 V1" in out, "方案里列出落选画法 V1 及怎么点名", out[-400:])
rc, out = run("said", c, "OK", "关系图也出 V1")
s_ = st(c)
expect("V1" in (s_.get("extra") or []) and "approval" not in s_, "点名也出：记下，不当作同意", s_.get("extra"))
rc, out = run("next", c)
expect("Graphviz" in out and "律师点名也出" in out and "同意按这个方案出图吗" in out, "重拟的方案把 V1 列进要出的图，再请律师同意", out[-500:])
run("said", c, "OK", "同意"); rc, out = run("next", c)
led = {x["m"]: x for x in st(c).get("ledger") or []}
expect(led.get("V1", {}).get("ok") and "V1" in (st(c).get("crosscheck_mods") or []) and st(c).get("crosscheck", "").startswith("全部回到"),
       "同意后 V1 出成，同一编号核对覆盖它", (led.get("V1"), st(c).get("crosscheck_mods"), st(c).get("crosscheck")))

# 17（V0 总验收 L-B）答复记错了问题号：认不出的号拒；记到别的一问时照收，但说清引擎还在等哪一问
c = tempfile.mkdtemp(); run("init", c, "--pack", "lending", "--title", "测试")
for q_, a_ in (("Q1", "一审法官"), ("Q2", "开庭前"), ("Q3", "借款已交付")):
    run("said", c, q_, a_)
rc, out = run("next", c)
expect("代理哪一方" in out, "前提：引擎在等代理方 P", out[-200:])
rc, out = run("said", c, "X9", "原告张三")
expect(rc != 0 and "没有 X9 这一问" in out and "said 案件目录 P" in out, "认不出的问题号：不记，说清该用 P", out)
rc, out = run("said", c, "Q3", "原告张三")
expect(rc != 0 and "已经答过" in out and "said 案件目录 P" in out and st(c)["said"]["Q3"][-1]["text"] == "借款已交付",
       "记到已答过的一问（V0 复杂材料实测：V1 的答复覆盖了 P）：不记，说清该记到 P、真要改加 --改", out)
rc, out = run("said", c, "R1", "书证")
expect(rc != 0 and "还没问过 R1" in out and "R1" not in st(c)["said"], "记到还没问过的一问（实测第 2 轮：材料类型的答复记到了 R1）：不记，说清该记到 P", out)
rc, out = run("said", c, "Q3", "借款已交付，也已部分还款", "--改")
expect(rc == 0 and "引擎现在等律师答的是 P" in out and st(c)["said"]["Q3"][-1]["text"].startswith("借款已交付，也"), "加 --改：照收，并说清引擎还在等 P", out)

# 18（V0 复杂材料实测）非诉题包按争议建了案，律师答「谈判前」：说清像交易事务的时间、请律师确认；改成交易事务后按交易的时间重问
c = tempfile.mkdtemp(); run("init", c, "--title", "测试")
run("said", c, "Q1", "给客户管理层看")
rc, out = run("said", c, "Q2", "谈判前"); rc, nx = run("next", c)
expect("像是交易（非诉）事务的时间" in nx and "改成交易事务" in nx and st(c)["kind"] == "争议", "答了交易的时间：不猜，请律师确认案件类型", nx[-300:])
rc, out = run("said", c, "Q2", "改成交易事务"); rc, nx = run("next", c)
expect(st(c)["kind"] == "交易" and "谈判" in nx and "已改按交易事务" in nx, "律师说改成交易事务：改类型，按交易的时间重问", nx[-300:])
rc, out = run("said", c, "Q2", "谈判前")
expect(st(c)["coords"].get("时间", {}).get("value") == "谈判", "再答「谈判前」：认作谈判", st(c)["coords"].get("时间"))
# 「听证前」认作庭前（再审审查的听证）
c = tempfile.mkdtemp(); run("init", c, "--title", "测试"); run("said", c, "Q1", "给再审审查的法官看")
run("said", c, "Q2", "再审审查期间、听证前")
expect(st(c)["coords"].get("时间", {}).get("value") == "庭前", "「听证前」认作庭前", st(c)["coords"].get("时间"))

# 19 给同行看（会诊）：出图用脱敏后的底稿，产物里查不到原名；方案列红线清单（附件一、第九十六条、第一百零一条第三项）
c = tempfile.mkdtemp(); r_ = sim(c, SIM_Q1="给同行会诊看", SIM_Q2="开庭前")
s_ = st(c); led = {x["m"]: x for x in s_.get("ledger") or []}
names = [e["name"] for e in s_["elements"] if e.get("type") == "主体"]
outd = os.path.join(c, ".nlv", "out")
blob = "".join(open(os.path.join(a, f), encoding="utf-8", errors="ignore").read() for a, _, fs in os.walk(outd) for f in fs if f.endswith((".svg", ".json", ".html")))
expect(s_["coords"]["受众"]["value"] == "同行" and "脱敏确认" in s_["said"], "前提：受众是同行，律师答了客户已同意", s_["coords"].get("受众"))
expect(led.get("脱敏", {}).get("ok") and not any(n in blob for n in names) and "自然人A" in blob, "产物里没有原名，换成了代称；台账记脱敏核对通过", (led.get("脱敏"), [n for n in names if n in blob]))
expect(led.get("V2", {}).get("ok") and s_.get("crosscheck", "").startswith("全部回到") or s_.get("crosscheck", "").startswith("已出的图"), "脱敏后照常出图、同一编号核对通过", (led, s_.get("crosscheck")))
base = json.load(open(os.path.join(c, ".nlv", "base.json"), encoding="utf-8"))
expect(any(n in json.dumps(base, ensure_ascii=False) for n in names), "底稿本身全真（不脱敏，第三十二条）", "")
expect("说明图，不是证据" in open(os.path.join(outd, "v2.svg"), encoding="utf-8").read(), "时间轴图下标明「说明图，不是证据」（第六十条）", "")
expect("红线（附件一" in r_.stdout and "请您判断" in r_.stdout and "6 脱敏" in r_.stdout, "方案列红线清单：程序查的、请律师判断的", r_.stdout[-600:])
import importlib.util as _iu
_sp = _iu.spec_from_file_location("desens", os.path.join(HERE, "..", "..", "scripts", "desens.py")); D = _iu.module_from_spec(_sp); _sp.loader.exec_module(D)
_case, _idn, _tel = "（20" + "23）京0105民" + "初12345号", "1101011990" + "01011234", "138" + "0013" + "8000"   # 拼起来，免得仓库的脱敏扫描把测试样本当真
_t = D.sub_text(f"{_case}，身份证{_idn}，电话{_tel}", {})
expect("12345" not in _t and _idn not in _t and _tel not in _t, "案号、身份证号、手机号换成〔已脱敏〕", _t)
_d = tempfile.mkdtemp(); open(os.path.join(_d, "x.svg"), "w", encoding="utf-8").write("<text>张三</text>")
expect(D.scan(_d, {"张三": "自然人A"}) == [("x.svg", "张三")], "产物里漏了原名：查得出", D.scan(_d, {"张三": "自然人A"}))

# 20（V0 终验）取舍清单按理由归并：上百条不再逐条列进方案（被测模型转给律师时会自行缩略）；V4 自检不过时台账写明哪条判据
_pl = dict(coords={"受众": "客户"}, target=None, charts=[], omit=[dict(module="V2", id=f"F{i:02d}", why="没有到日的日期") for i in range(1, 41)]
           + [dict(module="V4", id=f"F{i:02d}", why=f"事项名「第{i}件」里没有动词表的词") for i in range(41, 61)], focus=None, fp="x")
_t = N.plan_text(_pl)
expect(len(_t.splitlines()) < 12 and "共 60 条" in _t and "等 40 条" in _t and "等 20 条" in _t and "取舍清单.json" in _t,
       "取舍清单按理由归并，方案不逐条列上百行，指明逐条清单在哪", _t)
# 21（V0 复杂材料实测）按字数分批：识读稿一行几个字，不再按 40 行一批排出上百批；长行照旧至少 40 行一批
_short = dict(materials=[dict(id="L-01", lines=["第几页"] * 400)]); _long = dict(materials=[dict(id="L-02", lines=["字" * 400] * 100)])
expect(len(N.batches(_short)) == 2 and len(N.batches(_long)) == 3, "短行按字数并批（400 行 → 2 批），长行至少 40 行一批（100 行 → 3 批）",
       (len(N.batches(_short)), len(N.batches(_long))))
# 22（12-07）被退回的那份留档：原样存进 .nlv/退回/，问题清单带路径与规则，供统计哪类错多
c2 = tempfile.mkdtemp(); run("init", c2, "--pack", "lending", "--title", "测试")
for q_, a_ in (("Q1", "一审法官"), ("Q2", "开庭前"), ("Q3", "x"), ("P", "代理原告张三")):
    run("said", c2, q_, a_)
_md = tempfile.mkdtemp(); _mf = os.path.join(_md, "借条.txt"); open(_mf, "w", encoding="utf-8").write("今借到张三人民币伍拾万元整。\n借款人：李四\n")
run("add", c2, _mf, "--as", "书证"); run("next", c2)
_bad = os.path.join(_md, "b.json"); open(_bad, "w", encoding="utf-8").write('{"elements": [{"id": "F01", "type": "事实", "text": "借款", "state": "已发生", "recs": [{"d": "L-01", "ln": 0, "q": "今借到王五"}]}]}')
run("submit", c2, _bad)
_rd2 = os.path.join(c2, ".nlv", "退回"); _fs = sorted(os.listdir(_rd2)) if os.path.isdir(_rd2) else []
_pj = [f for f in _fs if f.endswith("-问题.json")]
_ok = len(_fs) == 2 and _pj and json.load(open(os.path.join(_rd2, _pj[0]), encoding="utf-8"))[0].get("path")
expect(_ok and open(os.path.join(_rd2, [f for f in _fs if not f.endswith("-问题.json")][0]), encoding="utf-8").read() == open(_bad, encoding="utf-8").read(),
       "被退回的那份原样留档，问题清单带路径", _fs)
# 23（精修 12-07）不许以删代改：被退回那份里有的事，再交时不见了要退回；写进 dropped 说明理由的放行并留痕
c3 = tempfile.mkdtemp(); run("init", c3, "--pack", "lending", "--title", "测试")
for q_, a_ in (("Q1", "一审法官"), ("Q2", "开庭前"), ("Q3", "x"), ("P", "代理原告张三")):
    run("said", c3, q_, a_)
_md3 = tempfile.mkdtemp(); _mf3 = os.path.join(_md3, "借条.txt")
open(_mf3, "w", encoding="utf-8").write("今借到张三人民币伍拾万元整。\n借款人李四承诺按月付息。\n")
run("add", c3, _mf3, "--as", "书证"); run("next", c3)
def _sub(obj):
    f_ = os.path.join(_md3, "x.json"); json.dump(obj, open(f_, "w", encoding="utf-8"), ensure_ascii=False); return run("submit", c3, f_)
_e1 = {"id": "F01", "type": "事实", "text": "借到五十万元", "title": "借到五十万元", "state": "已发生", "recs": [{"d": "L-01", "ln": 0, "q": "今借到张三人民币伍拾万元整"}]}
_e2 = {"id": "F02", "type": "事实", "text": "承诺按月付息", "title": "承诺按月付息", "state": "拟议", "recs": [{"d": "L-01", "ln": 1, "q": "借款人李四承诺按月付息"}]}
rc1, o1 = _sub({"elements": [_e1, _e2]})
rc2, o2 = _sub({"elements": [_e1]})
expect("不见了" in o2 and "F02" in o2 and "dropped" in o2, "被退回后把那件事删掉再交：退回，说清是要改不是删", o2[-300:])
rc3, o3 = _sub({"elements": [_e1], "dropped": {"F02": "测试：确实不算一件事"}})
_ch = [x for x in json.load(open(os.path.join(c3, ".nlv", "state.json"), encoding="utf-8")).get("dropped") or []]
expect(_ch and _ch[0]["id"] == "F02" and "不见了" not in o3, "写进 dropped 说明理由：放行，并留痕", (o3[-200:], _ch))
# 24（精修第 2 轮）同一份材料两行、日期金额都不同：疑似几件事并成一件，退回要拆；同一件事不同材料的说法照收
c4 = tempfile.mkdtemp(); run("init", c4, "--pack", "lending", "--title", "测试")
for q_, a_ in (("Q1", "一审法官"), ("Q2", "开庭前"), ("Q3", "x"), ("P", "代理原告张三")):
    run("said", c4, q_, a_)
_md4 = tempfile.mkdtemp(); _mf4 = os.path.join(_md4, "流水.txt")
open(_mf4, "w", encoding="utf-8").write("2023-10-08 转出 50,000.00\n2024-03-12 转出 100,000.00\n")
run("add", c4, _mf4, "--as", "书证"); run("next", c4)
_bad4 = os.path.join(_md4, "b.json"); json.dump({"elements": [{"id": "F01", "type": "事实", "text": "两次转出", "title": "转出款项", "state": "已发生", "recs": [
    {"d": "L-01", "ln": 0, "q": "2023-10-08 转出 50,000.00", "p": "day", "s": "2023-10-08", "raw": "2023-10-08", "amt": 50000},
    {"d": "L-01", "ln": 1, "q": "2024-03-12 转出 100,000.00", "p": "day", "s": "2024-03-12", "raw": "2024-03-12", "amt": 100000}]}]}, open(_bad4, "w", encoding="utf-8"), ensure_ascii=False)
rc, o4 = run("submit", c4, _bad4)
expect(rc != 0 and "像是几件事并成了一件" in o4, "同一份材料两行、日期金额都不同：退回，请拆成几件事", o4[-300:])
_ok4 = os.path.join(_md4, "g.json"); json.dump({"elements": [
    {"id": "F01", "type": "事实", "text": "转出五万元", "title": "转出五万元", "state": "已发生", "recs": [{"d": "L-01", "ln": 0, "q": "2023-10-08 转出 50,000.00", "p": "day", "s": "2023-10-08", "raw": "2023-10-08", "amt": 50000}]},
    {"id": "F02", "type": "事实", "text": "转出十万元", "title": "转出十万元", "state": "已发生", "recs": [{"d": "L-01", "ln": 1, "q": "2024-03-12 转出 100,000.00", "p": "day", "s": "2024-03-12", "raw": "2024-03-12", "amt": 100000}]}],
    "dropped": {}}, open(_ok4, "w", encoding="utf-8"), ensure_ascii=False)
rc, o5 = run("submit", c4, _ok4)
expect(rc == 0, "拆成两件再交：收下", o5[-300:])
print(f"\n{len(fails)} 项未过" if fails else "\n全部通过")
sys.exit(1 if fails else 0)
