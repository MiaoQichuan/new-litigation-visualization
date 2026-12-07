# -*- coding: utf-8 -*-
"""固定流程引擎原型 E1、E2 的测试。每条防护都要「拆掉就失败」：见文末 MUTANTS。"""
import os, sys, json, tempfile, subprocess, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
NLV = os.path.join(HERE, "..", "scripts", "nlv.py")
fails = []


def run(*a):
    r = subprocess.run([sys.executable, NLV, *a], capture_output=True, text=True, encoding="utf-8")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def st(case):
    return json.load(open(os.path.join(case, ".nlv", "state.json"), encoding="utf-8"))


def expect(cond, name, detail=""):
    print(("  OK    " if cond else "  FAIL  ") + name + ("" if cond else f"  → {detail[:300]}"))
    if not cond:
        fails.append(name)


def new(kind="争议"):
    d = tempfile.mkdtemp(); run("init", d, "--kind", kind); return d


# 1 开头只问第一问，原文固定
c = new(); rc, out = run("next", c)
expect("这张图给谁看？" in out and "不要替律师答" in out, "开头给出第一问原文，并写明不要替律师答", out)

# 2 二审法官、开庭前 → 审判人员、庭前、二审 → 目标读作审查
run("said", c, "Q1", "给二审法官看"); run("said", c, "Q2", "二审开庭前"); run("said", c, "Q3", "原审认定借款已还清是错的")
s = st(c)["coords"]
expect(s["受众"]["value"] == "审判人员" and s["受众"]["source"] == "律师原话", "法官 → 审判人员，标律师原话", str(s))
expect(s["时间"]["value"] == "庭前" and s["审级"]["value"] == "二审", "开庭前 → 庭前；二审记进审级", str(s))
expect(s["目标"]["value"] == "审查", "二审给法官的目标读作审查（附件五第三节说明）", str(s.get("目标")))
expect(s["说什么"]["value"] == "原审认定借款已还清是错的", "说什么照录律师原话", str(s.get("说什么")))

# 3 含糊的回答不猜，再问
c = new(); run("said", c, "Q1", "给对方和法官看")
s = st(c)
expect("受众" not in s["coords"] and "Q1" in s["pending"], "两类受众混在一句：不归类，改问", json.dumps(s, ensure_ascii=False))
rc, out = run("next", c)
expect("可能是" in out and "审判人员" in out, "再问时列出候选", out)

# 4 你看着办 → 第三十条兜底并标明
c = new(); run("said", c, "Q1", "你看着办"); run("said", c, "Q2", "随便")
s = st(c)["coords"]
expect(s["受众"]["value"] == "审判人员" and s["受众"]["source"] == "兜底", "你看着办：受众兜底为审判人员并标兜底", str(s))
expect(s["时间"]["value"] == "庭前" and "复核" in s["时间"], "时间兜底为庭前，并记下进料后复核", str(s))

# 5 空格子不制图
c = new(); run("said", c, "Q1", "给对方看"); run("said", c, "Q2", "接受咨询的时候"); run("said", c, "Q3", "x")
rc, out = run("next", c)
expect("空格子" in out and "尚未形成对手关系" in out, "对手 × 接受咨询是空格子，说明原因", out)

# 6 受限格子先经律师确认
c = new(); run("said", c, "Q1", "发公众号给大众看"); run("said", c, "Q2", "开庭前"); run("said", c, "Q3", "x")
rc, out = run("next", c)
expect("第十五条第四项" in out, "社会大众 × 庭前要先经律师确认", out)
run("said", c, "R1", "确认，要做")
rc, out = run("next", c)
expect("必须脱敏" in out and "客户同意" in out, "给社会大众看：先问脱敏与客户同意（红线 6，第十五条第一、三项）", out)
run("said", c, "R2", "还没取得同意"); rc, out = run("next", c)
expect("先不做" in out and "脱敏确认" not in st(c)["said"], "客户还没同意：不往下走", out)
run("said", c, "R2", "客户已同意", "--改"); rc, out = run("next", c)
expect("您代理哪一方" in out and st(c)["stage"] == 1, "三问之后问代理方（与三问一起问，不算三问）", out)
run("said", c, "P", "代理原告")
rc, out = run("next", c)
expect("请把案件材料交给我" in out and st(c)["stage"] == 2, "律师确认后需求确认完成，引擎自己进到进料", out)

# 7 状态被改过：拒绝继续
c = new(); run("said", c, "Q1", "给法官看")
p = os.path.join(c, ".nlv", "state.json"); s = st(c); s["coords"]["受众"]["value"] = "自己"
json.dump(s, open(p, "w", encoding="utf-8"), ensure_ascii=False)
rc, out = run("next", c)
expect(rc != 0 and "被引擎以外的程序改过" in out, "模型直接改状态文件会被发现", out)

# 8 交易事务的时间没有兜底
c = new("交易"); rc, out = run("fallback", c, "Q2")
expect(rc != 0 and "没有兜底" in out, "交易事务的时间不兜底，必须问", out)

# 9 用量记账
lines = open(os.path.join(c, ".nlv", "用量.jsonl"), encoding="utf-8").read().splitlines()
expect(len(lines) >= 1 and all("action" in json.loads(x) for x in lines), "每个命令记一行用量", str(lines))

# 10 长句里有「不知道」照常归类，不误判为你看着办
c = new(); run("said", c, "Q1", "我也不知道法官会不会细看，先给法官")
expect(st(c)["coords"].get("受众", {}).get("source") == "律师原话", "长句不误判为你看着办", json.dumps(st(c), ensure_ascii=False))

# ---------- 环节② 进料（E3） ----------
TD = os.path.join(HERE, "testdata")
sys.path.insert(0, HERE); import _td; TDM = _td.mat_dir()


def ready():
    d = tempfile.mkdtemp(); run("init", d, "--pack", "lending")
    for q, a in (("Q1", "给法官看"), ("Q2", "开庭前"), ("Q3", "借款已经交付"), ("P", "代理原告张三")):
        run("said", d, q, a)
    run("next", d)
    return d


# 11 进料前不给材料（R0 A1）：需求确认没完，next 不出现材料原文
c = new(); run("add", c, os.path.join(TDM, "借条.txt"), "--as", "书证"); rc, out = run("next", c)
expect("今借到" not in out and "这张图给谁看" in out, "需求确认没完，不给材料原文", out)

# 12 材料类型由律师说，不猜
c = ready(); rc, out = run("add", c, os.path.join(TDM, "借条.txt"))
expect(rc != 0 and "请律师说明这几份材料是什么" in out, "不说材料类型就不收", out)
rc, out = run("add", c, os.path.join(TDM, "借条.txt"), "--as", "书证")
rc, out = run("next", c)
expect("第 0—3 行" in out and "[2] 借款人" in out and "逐字复制" in out, "一批只给几行，带行号与规矩", out)
expect(len(out) < 2000, f"给模型的一批话不长（{len(out)} 字）", "")

# 13 改了字退回，写路径与改法，计一次
rc, out = run("submit", c, os.path.join(TD, "batch_altered.json"))
expect(rc != 0 and "elements[2].recs[0]" in out and "逐字" in out, "照录改字被退回，写路径与改法", out)
expect(st(c)["retry"].get("L-01:0") == 1, "退回计次", str(st(c)["retry"]))

# 13b 只差空白（全角空格写成半角）：修错前置修好、留痕，不算模型的错（2-2）
c3 = ready(); run("add", c3, os.path.join(TDM, "借条.txt"), "--as", "书证"); run("next", c3)
rc, out = run("submit", c3, os.path.join(TD, "batch_spacing.json"))
expect(rc == 0 and st(c3)["retry"] == {} and any(x["rule"] == "照录空白与全半角" for x in st(c3).get("autofix", [])), "只差空白的被修错前置修好、留痕、不计退回", out[-200:])

# 14 引了这一批以外的行，退回
rc, out = run("submit", c, os.path.join(TD, "batch_out_of_range.json"))
expect(rc != 0 and "不在这一批" in out, "引这一批以外的行被退回", out)

# 14b 引的行在材料里、却不在这一批（第二批引第一份材料）：V0 核心查不出，引擎要拦
c2 = ready(); run("add", c2, os.path.join(TDM, "借条.txt"), os.path.join(TDM, "借条-复印件.txt"), "--as", "书证"); run("next", c2)
run("submit", c2, os.path.join(TD, "batch_good.json"))           # 第 1 批（L-01）
cross = json.load(open(os.path.join(TD, "batch_good.json"), encoding="utf-8"))
cross["elements"] = [dict(cross["elements"][2], id="F02")]      # 第 2 批（L-02）却引 L-01 第 2 行
p2 = os.path.join(c2, "cross.json"); json.dump(cross, open(p2, "w", encoding="utf-8"), ensure_ascii=False)
rc, out = run("submit", c2, p2)
expect(rc != 0 and "不在这一批" in out, "引了别的批次的行（V0 核心查不出），引擎拦下", out)

# 15 好的一批收下，进料完成后给覆盖视图
rc, out = run("submit", c, os.path.join(TD, "batch_good.json"))
expect(rc == 0 and "收下" in out and st(c)["stage"] == 3 and len(st(c)["elements"]) == 3, "好的一批收下、进到输出确认", out)
_cov = os.path.join(c, ".nlv", "out", "未引用的行.md")
expect("没有被任何元素引用" in out and "未引用的行.md" in out and len(out.split("没有被任何元素引用")[1]) < 200
       and os.path.isfile(_cov) and "[3] 保证人" in open(_cov, encoding="utf-8").read(),
       "进料完成后：没被引用的原文全文写进文件（不截断），问话只给行数与文件位置，短到模型不必缩", out)

# 16 连退三次停下，等律师；律师说重来才清零
c = ready(); run("add", c, os.path.join(TDM, "借条.txt"), "--as", "书证"); run("next", c)
for _ in range(3):
    rc, out = run("submit", c, os.path.join(TD, "batch_altered.json"))
expect("停下" in out and st(c).get("blocked"), "同一批连退三次，引擎停下", out)
rc, out = run("submit", c, os.path.join(TD, "batch_good.json"))
expect(rc != 0, "停下以后模型不能再交", out)
run("said", c, "B1", "我看过了，重来")
rc, out = run("submit", c, os.path.join(TD, "batch_good.json"))
expect(rc == 0 and "收下" in out, "律师说重来后才能再交", out)

# 17 不在进料环节交东西，拒收
c = new(); open(os.path.join(c, "x.json"), "w").write("{}")
rc, out = run("submit", c, os.path.join(c, "x.json"))
expect(rc != 0 and "没有要交回的东西" in out, "不在进料环节交东西被拒", out)

print(f"\n{len(fails)} 项未过" if fails else "\n全部通过")
sys.exit(1 if fails else 0)
