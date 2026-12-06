"""核心校验的测试：好底稿必须通过；每一种坏底稿必须被拦下，且报对路径和规则（T-021 教训：评分器要用坏答案测）。"""
import copy, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import core
B = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "lending.nlv.json"), encoding="utf-8"))
ix = {e["id"]: k for k, e in enumerate(B["elements"])}
def el(b, i): return b["elements"][ix[i]]

BAD = []  # (名称, 改坏的函数, 期望规则, 期望路径前缀)
def bad(name, rule, path):
    def deco(f): BAD.append((name, f, rule, path)); return f
    return deco
@bad("事实引语改了一个字", "照录", f"elements[{ix['LF01']}].recs[0]")
def _(b): el(b, "LF01")["recs"][0]["q"] = "借款人：李四　2023年3月2日"
@bad("事实引语补了字", "照录", f"elements[{ix['LF01']}].recs[0]")
def _(b): el(b, "LF01")["recs"][0]["q"] += "（已核）"
@bad("客体引语不在原文", "照录", f"elements[{ix['O01']}].recs[0].q")
def _(b): el(b, "O01")["recs"][0]["q"] = "#借款合同"
@bad("法律关系引语不在原文", "照录", f"elements[{ix['R03']}].recs[0].q")
def _(b): el(b, "R03")["recs"][0]["q"] = "保证人：王五（承担一般保证责任）"
@bad("记载引用不存在的材料", "引用", f"elements[{ix['LF01']}].recs[0]")
def _(b): el(b, "LF01")["recs"][0]["d"] = "L-99"
@bad("类型写成二选一占位", "格式", f"elements[{ix['LF01']}].type")
def _(b): el(b, "LF01")["type"] = "事实或主体"
@bad("状态不在枚举里", "格式", f"elements[{ix['LF01']}].state")
def _(b): el(b, "LF01")["state"] = "已经发生"
@bad("客体用了主体前缀", "格式", f"elements[{ix['O01']}].id")
def _(b): el(b, "O01")["id"] = "A09"
@bad("编号重复", "编号", "elements[")
def _(b): el(b, "LF02")["id"] = "LF01"
@bad("事实参与者不是主体", "引用", f"elements[{ix['LF01']}].act[0]")
def _(b): el(b, "LF01")["act"][0] = "O01"
@bad("法律关系连到事实", "引用", f"elements[{ix['R01']}].to")
def _(b): el(b, "R01")["to"] = "LF01"
@bad("links 连到主体", "引用", "links[0]")
def _(b): b["links"][0][1] = "A01"
@bad("无条件词却标拟议", "状态", f"elements[{ix['LF01']}].state")
def _(b): el(b, "LF01")["state"] = "拟议"
@bad("裁决越界", "引用", "decisions[0].pick")
def _(b): b["decisions"] = [{"of": "LF03", "pick": 5}]
@bad("截止日手写错", "截止日", "meta.cutoff")
def _(b):
    for m in b["materials"]: m["acquired"] = "2024-10-01"
    b["meta"]["cutoff"] = "2024-09-01"
@bad("日期不是有效日期", "格式", f"elements[{ix['LF01']}].recs[0].s")
def _(b): el(b, "LF01")["recs"][0]["s"] = "2023/03/01"
@bad("日期原文不在材料里", "日期出处", f"elements[{ix['LF01']}].recs[0]")
def _(b): el(b, "LF01")["recs"][0]["raw"] = "2023年3月5日"

@bad("占位类型不再挡住同一份里其他元素的照录核对", "照录", f"elements[{ix['LF02']}].recs[0]")
def _(b):
    el(b, "LF01")["type"] = "事实或主体"
    el(b, "LF02")["recs"][0]["q"] += "（已核）"
@bad("写了行号却引错行", "照录", f"elements[{ix['LF01']}].recs[0].q")
def _(b):
    L = b["materials"][0]["lines"]; q = el(b, "LF01")["recs"][0]["q"]
    el(b, "LF01")["recs"][0]["ln"] = next(i for i, x in enumerate(L) if q not in x)
@bad("写了行号，日期原文不在那一行", "日期出处", f"elements[{ix['LF01']}].recs[0].raw")
def _(b):
    r = el(b, "LF01")["recs"][0]; L = next(m for m in b["materials"] if m["id"] == r["d"])["lines"]
    r["ln"] = next(i for i, x in enumerate(L) if r["q"] in x); r["raw"] = "2099年1月1日"
@bad("行号超出材料行数", "引用", f"elements[{ix['LF01']}].recs[0].ln")
def _(b): el(b, "LF01")["recs"][0]["ln"] = 9999

@bad("日期原文不在引语里（区间写法，V8 不查）", "日期出处", f"elements[{ix['LF01']}].recs[0].raw")
def _(b):
    r = el(b, "LF01")["recs"][0]; r["raw"] = "2023年3月1日至2024年2月29日"; r["p"] = "range"; r["q"] = "借款人：李四"

@bad("锚点指向不存在的事", "引用", f"elements[{ix['LF01']}].recs[0].anchor")
def _(b): el(b, "LF01")["recs"][0]["anchor"] = {"el": "LF99"}
@bad("说话人不是主体", "引用", f"elements[{ix['LF01']}].by[0]")
def _(b): el(b, "LF01")["by"] = ["O01"]
@bad("代理方不是主体", "引用", "coordinate.client[0]")
def _(b): b["coordinate"]["client"] = ["R01"]

@bad("争点层级成环", "引用", "elements[")
def _(b):
    b["elements"] += [{"id": "I01", "type": "争点", "text": "借款是否交付", "parent": "I02"}, {"id": "I02", "type": "争点", "text": "借款合同是否成立", "parent": "I01"}]
@bad("判了有利不利却没写代理方", "坐标", f"elements[{ix['LF01']}].assess")
def _(b): el(b, "LF01")["assess"] = {"effect": "有利", "by": "律师"}
@bad("页数对不上", "对账", "materials[0].reconcile")
def _(b): b["materials"][0]["reconcile"] = {"declared": 3, "read": 1, "unreadable": [2]}
@bad("逐句判定漏行", "逐句判定", "materials[0]")
def _(b): b["readings"] = []
@bad("判为非事实却没写理由", "逐句判定", "readings[0].why")
def _(b): b["readings"] = [{"d": "L-01", "ln": 0, "verdict": "非事实"}]
@bad("元素引的行被判为非事实", "逐句判定", f"elements[{ix['LF01']}].recs[0]")
def _(b):
    r = el(b, "LF01")["recs"][0]; L = next(m for m in b["materials"] if m["id"] == r["d"])["lines"]
    r["ln"] = next(i for i, x in enumerate(L) if r["q"] in x)
    b["readings"] = [{"d": r["d"], "ln": r["ln"], "verdict": "非事实", "why": "测试"}]

@bad("要点写错名", "要点", "checklist[0].role")
def _(b): b["checklist"] = [{"role": "借款意向", "status": "材料里没有", "by": "律师"}]
@bad("说材料里没有，底稿里却有", "要点", "checklist[0]")
def _(b): b["checklist"] = [{"role": "担保", "status": "材料里没有", "by": "律师"}]

# 12-06 底稿补齐：三码、出现时点、信息不穿越、法条出处、关系类型（功能 1-3、1-4、1-7、1-8）
@bad("人工改来源却没写理由", "可靠度", f"elements[{ix['LF01']}].source")
def _(b): el(b, "LF01")["source"] = "鉴定意见"
@bad("人工改程序确认却没写理由", "可靠度", f"elements[{ix['LF01']}].confirm")
def _(b):
    for m in b["materials"]: m["confirm"] = "已提交"
    el(b, "LF01")["confirm"] = "生效确认"
@bad("用了截止日之后形成的材料（信息穿越）", "信息不穿越", f"elements[{ix['LF01']}].recs")
def _(b):
    for m in b["materials"]: m["acquired"] = "2024-09-01"; m["dated"] = "2023-03-01"
    b["materials"][0]["dated"] = "2024-12-01"; b["meta"]["cutoff"] = "2024-09-01"
@bad("基准日之后的事实没标期后", "信息不穿越", "elements[")
def _(b): b["meta"]["baseline"] = "2023-06-30"
@bad("法条没写条号", "出处", "elements[")
def _(b): b["elements"].append({"id": "N01", "type": "规范", "text": "民法典保证期间", "cite": {"law": "中华人民共和国民法典", "version": "2021-01-01"}})
@bad("法条条号写成阿拉伯数字", "格式", "elements[")
def _(b): b["elements"].append({"id": "N01", "type": "规范", "text": "x", "cite": {"law": "中华人民共和国民法典", "article": "第692条", "version": "2021-01-01"}})
@bad("法条没写版本", "出处", "elements[")
def _(b): b["elements"].append({"id": "N01", "type": "规范", "text": "x", "cite": {"law": "中华人民共和国民法典", "article": "第六百九十二条"}})
@bad("判例没写法院", "出处", "elements[")
def _(b): b["elements"].append({"id": "N01", "type": "规范", "text": "x", "cite": {"caseNo": "（2024）甲0101刑初1号"}})

# 12-06 多案试转第 2 批补的字段
@bad("转述指向不存在的材料", "引用", f"elements[{ix['LF01']}].recs[0].via")
def _(b): el(b, "LF01")["recs"][0]["via"] = "L-99"
@bad("写了币种没写金额", "格式", f"elements[{ix['LF01']}].recs[0].cur")
def _(b): el(b, "LF01")["recs"][0]["cur"] = "USD"; el(b, "LF01")["recs"][0].pop("amt", None)
@bad("材料日期写成 2023/3", "格式", "materials[0].dated")
def _(b): b["materials"][0]["dated"] = "2023/3"
@bad("转录方式不在枚举里", "格式", "materials[0].transcribed")
def _(b): b["materials"][0]["transcribed"] = "手抄"

def run():
    fails = 0
    e, w = core.check(copy.deepcopy(B))
    ok = not e; fails += not ok
    print(("通过" if ok else "失败"), "好底稿无错误", "" if ok else e[:3])
    for name, f, rule, path in BAD:
        b = copy.deepcopy(B); f(b); e, _ = core.check(b)
        hit = [x for x in e if x["rule"] == rule and x["path"].startswith(path)]
        fails += not hit
        print(("通过" if hit else "失败"), f"坏底稿「{name}」被拦下（{rule} @ {path}）", "" if hit else [(x["rule"], x["path"]) for x in e][:4])
    # 一致性：V0 视图交给 V8 核对，与 V8 直接核对原底稿，错误与提醒一致（不多也不少）
    v8 = core._v8(core.DEFAULT_V8)
    orig = json.load(open(os.path.join(core.DEFAULT_V8, "examples", "lending.base.json"), encoding="utf-8"))
    E0, W0, _ = v8.check(orig); E1, W1, _ = v8.check(core.to_v8(B))
    same = (E0 == E1) and sorted(W0) == sorted(W1)
    fails += not same
    print(("通过" if same else "失败"), "V0 视图与 V8 原底稿的 V8 核对结果一致", "" if same else (set(W0) ^ set(W1)))
    # 要点清单在 V8 借贷范例上的实际结论：「利息约定」没有对应事实（借条里写了月利率，V8 范例没把它单列成事实）
    _, w = core.check(copy.deepcopy(B))
    miss = [x["msg"] for x in w if x["rule"] == "要点未见"]
    ok = len(miss) == 1 and "利息约定" in miss[0]; fails += not ok
    print(("通过" if ok else "失败"), "要点清单在借贷范例上只报「利息约定」未见", "" if ok else miss)
    # 程序推出的码：材料写了来源、确认、形成日期，元素就带上；改了有理由的不报
    b = copy.deepcopy(B)
    for m in b["materials"]: m["confirm"] = "已提交"; m["dated"] = "2023-03-01"
    b["materials"][1]["confirm"] = "已质证"
    D = core.derive(b); d1 = D["LF01"]
    ok = d1["appeared"] == "2023-03-01" and d1["source"] and d1["confirm"] in ("已提交", "已质证") and d1["dispute"] in ("无争议", "有争议", "待定")
    el(b, "LF01")["source"] = "鉴定意见"; el(b, "LF01")["override_why"] = "12-06 法院委托鉴定，鉴定意见已出具"
    e, _ = core.check(b); ok = ok and not [x for x in e if x["rule"] == "可靠度"]
    fails += not ok
    print(("通过" if ok else "失败"), "三码由材料推出；人工改了写理由的不报", d1)
    b = copy.deepcopy(B); b["meta"]["baseline"] = "2023-06-30"
    for e_ in b["elements"]:
        if e_["type"] == "事实" and all(r.get("s") and r["s"] > "2023-06-30" for r in e_.get("recs") or [] if r.get("s")) and any(r.get("s") for r in e_.get("recs") or []):
            e_["post"] = True
    e, _ = core.check(b); ok = not [x for x in e if x["rule"] == "信息不穿越"]; fails += not ok
    print(("通过" if ok else "失败"), "基准日之后的事实标了期后就不报", "" if ok else e[:2])
    b = copy.deepcopy(B); b["elements"].append({"id": "N01", "type": "规范", "text": "x", "cite": {"law": "中华人民共和国民法典", "article": "第六百八十八条", "clause": "第二款", "version": "2021-01-01", "verified": "已核"}})
    e, w = core.check(b); ok = not [x for x in e if x["path"].startswith(f"elements[{len(b['elements'])-1}]")]; fails += not ok
    print(("通过" if ok else "失败"), "写全的法条出处不报", "" if ok else e[:2])
    b = copy.deepcopy(B); g = next(e for e in b["elements"] if e.get("role") == "借款交付")
    g2 = copy.deepcopy(g); g2["id"] = "LF99"; g2["recs"] = [dict(g["recs"][0], amt=48)]; g["recs"] = [dict(r, amt=50) for r in g["recs"]]
    b["elements"].append(g2); _, w = core.check(b); ok = any(x["rule"] == "疑似同一笔" for x in w); fails += not ok
    print(("通过" if ok else "失败"), "两件借款交付金额不同：提醒疑似同一笔被拆开")
    print(f"\n共 {len(BAD) + 7} 项，失败 {fails} 项"); return fails
if __name__ == "__main__": sys.exit(1 if run() else 0)
