"""nlv-base/0 共用核心（原型）：底稿校验。用法：core.py 底稿.json [V8 技能目录]
三层：
  1. 格式校验（schema.json）：报字段路径；
  2. 记载核对：不另写一份，转成 v8-base/1 视图交给 V8 的 check_base.check（可合可拆纪律 1：同一功能只写一份）；
  3. V0 才有的核对：编号唯一、互相引用、状态码核、记载不一待裁决、截止日。
每条结果写：路径、规则、问题、改法。错误阻断出图；提醒不阻断。"""
import json, os, re, sys, importlib.util
try:
    from jsonschema import Draft7Validator
except ImportError:                       # 说人话，不甩堆栈
    sys.exit("底稿核对要用 jsonschema：请先运行 python -m pip install jsonschema")
HERE = os.path.dirname(os.path.abspath(__file__))
# V8 案件看板：记载核对与要点清单只有一份，在 V8 里（同一插件的兄弟目录）
DEFAULT_V8 = os.environ.get("NLV_V8", os.path.normpath(os.path.join(HERE, "..", "..", "skills", "mqc-fact-chronology-master")))
COND = ("拟", "将", "如", "若", "待", "计划", "建议", "如果", "一旦", "届时")

def _one_digit_off(a, b):
    """两个金额像是笔误：位数相同，只差一位数字，或相邻两位颠倒（302956 / 302356，1675037 / 1675937）。"""
    x, y = f"{a:.2f}", f"{b:.2f}"
    if len(x) != len(y) or x == y:
        return False
    diff = [i for i in range(len(x)) if x[i] != y[i]]
    return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1 and x[diff[0]] == y[diff[1]] and x[diff[1]] == y[diff[0]])


def amount_view(recs):
    """一件事几条记载的金额怎么看（V0 复杂材料实测：一句判决主文里的设计费、违约金、保理成本，一条合计和它的分项，
    原来只要金额不同就算「记载不一」，一个案子问了律师 10 处，8 处其实是分项）。返回 (状态, 金额)：
      ('无', None)　没有金额；('一', x)　只有一个金额；
      ('不一', 金额表)　记载不一，交律师裁决：两份材料写的金额毫无交集（借条 50 万、回单 48 万），或两个金额只差一位数字、像笔误；
      ('分项', 合计或 None)　同一份材料写了几个不同项目的金额，或一条合计和它的分项：不是记载不一，有合计就用合计。"""
    rs = [r for r in recs or [] if isinstance(r.get("amt"), (int, float))]
    vals = sorted({r["amt"] for r in rs})
    if not vals:
        return "无", None
    if len(vals) == 1:
        return "一", vals[0]
    by = {}
    for r in rs:
        by.setdefault(r.get("d"), set()).add(r["amt"])
    sets = list(by.values())
    apart = any(not (sets[i] & sets[j]) for i in range(len(sets)) for j in range(i + 1, len(sets)))
    typo = any(_one_digit_off(a, b) for i, a in enumerate(vals) for b in vals[i + 1:])
    import itertools
    tot, parts = [], set()
    for v in vals:
        for k in range(2, min(6, len(vals))):
            for c in itertools.combinations([u for u in vals if u != v], k):
                if abs(sum(c) - v) < 0.005:
                    tot.append(v); parts.update(c)
    tot = sorted(set(tot))
    # 同一份材料不同的行写了不同的金额、又不是合计与分项（合同里写 50 万、另一条写 45 万）：保守起见仍算不一。
    # 分项只认：同一句（同一行）里并列的几项；一条合计和加起来等于它的几项；表格（一行表格成一行，单元格用「｜」隔开）里各行的数
    # （V0 复杂材料实测第 2 轮：债权明细表、付款登记表每笔一行，被当成同一份材料两处金额不同）
    lines = {}
    for r in rs:
        if r["amt"] not in tot and r["amt"] not in parts and "｜" not in (r.get("q") or ""):
            lines.setdefault((r.get("d"), r.get("ln")), set()).add(r["amt"])
    spread = False
    for d in by:
        ls = [v for (dd, _), v in lines.items() if dd == d]
        if len(set().union(*ls)) > 1 if ls else False:
            spread = spread or not any(set().union(*ls) <= x for x in ls)
    if apart or typo or spread:
        return "不一", vals
    return "分项", (tot[-1] if tot else None)


def _v8(skill_dir):
    spec = importlib.util.spec_from_file_location("v8check", os.path.join(skill_dir, "scripts", "check_base.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def pack_roles(skill_dir):
    """各案件类型的要点，读 V8 的 packs.js（只有一份，不另抄）。返回 {pack: [要点…]}。"""
    src = open(os.path.join(skill_dir, "web", "src", "packs.js"), encoding="utf-8").read()
    out = {}
    # 每个包写作 name:{ n:'中文名', …, roles:[…], … }；types 里有嵌套花括号，所以按「下一个包开头」切段再找 roles
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"^\s{2}(\w+)\s*:\s*\{\s*n\s*:\s*'", src, re.M)]   # 只认顶层（两格缩进），不认 types 里的子项
    for i, (pos, name) in enumerate(starts):
        seg = src[pos: starts[i + 1][0] if i + 1 < len(starts) else len(src)]
        m = re.search(r"roles\s*:\s*\[([^\]]*)\]", seg)
        out[name] = re.findall(r"'([^']+)'", m.group(1)) if m else []
    return out

def to_v8(b):
    """nlv-base/0 → v8-base/1 视图。客体、法律关系的记载借 V8 的「需留意」核对引语。"""
    E = b["elements"]; v = {k: b["meta"].get(k) for k in ("id", "title", "cause", "pack", "program", "unit")}
    v["parties"] = b["meta"].get("parties") or []
    # V8 的程序确认词表没有「法院认定（生效待核）」：视图里降成 V8 认得的「法院认定」并在材料名后注明，底稿本身不改
    v["materials"] = [dict(m, confirm="法院认定", name=m["name"] + "（生效待核）") if m.get("confirm") == "法院认定（生效待核）" else m
                      for m in b["materials"]]
    v["actors"] = {e["id"]: e["name"] for e in E if e["type"] == "主体"}
    st = {"已发生": "occ", "约定": "agr", "推定": "est"}
    v["facts"] = [{"id": e["id"], "t": e.get("t", "other"), "title": e.get("title") or e.get("text", ""), "narr": e.get("text"),
                   "state": st.get(e.get("state"), "est"), "act": e.get("act", []), "recs": e.get("recs", [])} for e in E if e["type"] == "事实"]
    v["claims"] = [{"id": e["id"], "who": e.get("who", ""), "title": e["text"], **{k: e["recs"][0].get(k) for k in ("d", "loc", "q")}}
                   for e in E if e["type"] == "主张" and e.get("recs")]
    v["relations"] = b.get("links", [])
    att = list(b.get("attention") or [])
    for e in E:
        if e["type"] in ("客体", "法律关系", "争点", "规范", "事务"):
            for i, r in enumerate(e.get("recs") or [], 1):
                att.append({"id": f"{e['id']}#{i}", "d": r.get("d"), "q": r.get("q")})
                for j, x in enumerate(r.get("qx") or [], 1):
                    att.append({"id": f"{e['id']}#{i}x{j}", "d": r.get("d"), "q": x})
    v["attention"] = att
    for k in ("inferences", "threads", "pending"):
        if k in b: v[k] = b[k]
    return v

FIX = [  # V8 文案 → (规则, 改法)
    (r"引语在.*原文里找不到", "照录", "从材料原文逐字复制那一行或其中连续的一段，不改字、不补字"),
    (r"补充引语", "照录", "同上，补充引语也要逐字照录"),
    (r"日期原文.*找不到", "日期出处", "raw 写原文里的日期写法；是推出来的，写 inf 并在 inferences 里写依据"),
    (r"引用了不存在的材料", "引用", "改成 materials 里已有的编号，或先把那份材料加进 materials"),
    (r"不是有效日期", "日期格式", "s 写 YYYY-MM-DD；只到月写 YYYY-MM 并把 p 设为 month"),
    (r"只由副本", "副本", "改挂原件"),
]
def _path(b, msg):
    ix = {e["id"]: k for k, e in enumerate(b["elements"])}
    m = re.match(r"(\S+?) 第(\d+)条记载", msg)
    if m and m.group(1) in ix: return f"elements[{ix[m.group(1)]}].recs[{int(m.group(2))-1}]"
    m = re.match(r"需留意 ([A-Z]\d+)#(\d+)(?:x(\d+))?", msg)
    if m and m.group(1) in ix:
        p = f"elements[{ix[m.group(1)]}].recs[{int(m.group(2))-1}]"
        return p + (f".qx[{int(m.group(3))-1}]" if m.group(3) else ".q")
    m = re.match(r"主张 (C\d+)", msg)
    if m and m.group(1) in ix: return f"elements[{ix[m.group(1)]}].recs[0].q"
    m = re.match(r"(L-\d+)", msg)
    if m: return "materials[%d]" % next((k for k, x in enumerate(b["materials"]) if x["id"] == m.group(1)), -1)
    return "（整份底稿）"


SRC_BY_KIND = {"statement": "当事人自述", "record": "书证", "edata": "电子数据", "testimony": "第三方证据"}
CONFIRM_RANK = ["未被采纳", "未提交", "已提交", "已质证", "法院认定（生效待核）", "法院认定", "生效确认"]

def derive(b):
    """由程序推出的码（第三十三条、第三十五条；V0 规范 4.4「码」）：每个元素的出现时点、取得时点、来源、程序确认、
    转手程度、争议。只从材料与记载推，不让模型填（模型要填的字段越少越好，综述第五节第 1 条）。
    返回 {元素编号: {...}}；人工改过的（元素上写了 source、confirm、handling）以人工为准，另记 derived 供核对。"""
    M = {m["id"]: m for m in b["materials"]}
    out = {}
    for e in b["elements"]:
        ms = [M[r["d"]] for r in e.get("recs") or [] if r.get("d") in M]
        if not ms:
            out[e["id"]] = {}; continue
        dated = [m.get("dated") for m in ms if m.get("dated")]
        acq = [m.get("acquired") for m in ms if m.get("acquired")]
        src = sorted({m.get("source") or SRC_BY_KIND.get(m.get("kind"), "未标") for m in ms})
        cf = [m.get("confirm") for m in ms if m.get("confirm")]
        hd = sorted({m.get("handling") or "原文" for m in ms})
        days = {r["s"] for r in e.get("recs") or [] if r.get("p") == "day" and r.get("s")}
        sides = {m.get("side") for m in ms if m.get("side")}
        dispute = "有争议" if len(days) > 1 else ("无争议" if len(sides) >= 2 else "待定")
        out[e["id"]] = dict(appeared=min(dated) if dated else None, acquired=min(acq) if acq else None,
                            source=src, confirm=max(cf, key=CONFIRM_RANK.index) if cf else None,
                            confirm_all=sorted(set(cf), key=CONFIRM_RANK.index), handling=hd, dispute=dispute,
                            secondhand=all((m.get("handling") == "二手概括") for m in ms),
                            transcribed=sorted({m["transcribed"] for m in ms if m.get("transcribed")}),
                            unproofed=all(m.get("transcribed") == "OCR未校对" and not m.get("proofread") for m in ms),
                            via=sorted({r["via"] for r in e.get("recs") or [] if r.get("via")}))
    return out

def check(b, v8dir=DEFAULT_V8):
    errs, warns = [], []
    def add(lst, path, rule, msg, fix): lst.append({"path": path, "rule": rule, "msg": msg, "fix": fix})
    # 1. 格式
    sch = json.load(open(os.path.join(HERE, "..", "schema.json"), encoding="utf-8"))
    for e in sorted(Draft7Validator(sch).iter_errors(b), key=lambda e: list(e.absolute_path)):
        p = "".join(f"[{x}]" if isinstance(x, int) else f".{x}" for x in e.absolute_path).lstrip(".") or "（顶层）"
        add(errs, p, "格式", e.message, "按 schema.json 改：枚举只能取列出的值，编号前缀要与类型一致")
    # 格式不对的元素不再往下核，但其余元素照核（真实错误测试 12-05：一份底稿里只要有一个占位类型，
    # 原来整份都停在格式这一关，同一份里引错行、改字的元素被一并放过）
    bad = {int(m.group(1)) for x in errs for m in [re.match(r"elements\[(\d+)\]", x["path"])] if m}
    top = [x for x in errs if not x["path"].startswith("elements[")]
    if top: return errs, warns            # 顶层格式不对（缺材料、缺 meta），后面的核对没有意义
    full = b; b = dict(b); b["elements"] = [e for k, e in enumerate(full["elements"]) if k not in bad]
    back = [k for k in range(len(full["elements"])) if k not in bad]   # 过滤后序号 → 原序号
    nfmt = len(errs)
    E = b["elements"]; ids = {}
    # 3a. 编号唯一
    for k, e in enumerate(E):
        if e["id"] in ids: add(errs, f"elements[{k}].id", "编号", f"编号 {e['id']} 与 elements[{ids[e['id']]}] 重复", "编号一经分配不再变动，新元素取下一个未用过的号")
        ids.setdefault(e["id"], k)
    T = {e["id"]: e["type"] for e in E}
    # 3b. 互相引用
    for k, e in enumerate(E):
        for j, a in enumerate(e.get("act") or []):
            if T.get(a) != "主体": add(errs, f"elements[{k}].act[{j}]", "引用", f"{a} 不是已有的主体", "改成 elements 里主体的编号（A01…）")
        if e["type"] == "法律关系":
            for end in ("from", "to"):
                if T.get(e[end]) not in ("主体", "客体"):
                    add(errs, f"elements[{k}].{end}", "引用", f"法律关系的一端 {e[end]} 不是主体或客体", "法律关系只连主体或客体；连事实的写进 links")
    for j, l in enumerate(b.get("links") or []):
        for x in l[:2]:
            if T.get(x) != "事实": add(errs, f"links[{j}]", "引用", f"{x} 不是已有的事实", "links 只连事实与事实")
    for k, e in enumerate(E):
        for j, w in enumerate(e.get("by") or []):
            if w != "法院" and T.get(w) != "主体":
                add(errs, f"elements[{k}].by[{j}]", "引用", f"说话人 {w} 不是已有的主体", "写主体编号，或「法院」")
    for j, w in enumerate((b.get("coordinate") or {}).get("client") or []):
        if T.get(w) != "主体":
            add(errs, f"coordinate.client[{j}]", "引用", f"代理方 {w} 不是已有的主体", "写上律师代理的那一方的主体编号")
    for j, d in enumerate(b.get("decisions") or []):
        if d["of"] not in T: add(errs, f"decisions[{j}].of", "引用", f"裁决指向不存在的元素 {d['of']}", "改成要裁决的事实编号")
        elif d["pick"] >= len(E[ids[d["of"]]].get("recs") or []):
            add(errs, f"decisions[{j}].pick", "引用", f"{d['of']} 只有 {len(E[ids[d['of']]].get('recs') or [])} 条记载，pick 越界", "pick 从 0 起数")
    # 3h. 争点层级：上一级必须是已有争点，不得成环
    for k, e in enumerate(E):
        if "parent" in e:
            if T.get(e["parent"]) != "争点" or e["type"] != "争点":
                add(errs, f"elements[{k}].parent", "引用", f"{e['id']} 的上一级 {e['parent']} 不是已有的争点（或本身不是争点）", "parent 只用于争点，指向上一级争点")
            else:
                seen, cur = {e["id"]}, e["parent"]
                while cur and cur not in seen:
                    seen.add(cur); cur = next((x.get("parent") for x in E if x["id"] == cur), None)
                if cur in seen:
                    add(errs, f"elements[{k}].parent", "引用", f"争点层级成环：{e['id']} 绕回了自己", "改掉其中一处 parent")
        if e.get("assess", {}).get("by") == "模型建议" and e["assess"].get("effect") in ("有利", "不利"):
            add(warns, f"elements[{k}].assess", "待律师确认", f"{e['id']} 的有利、不利是模型的建议", "律师确认后把 by 改为「律师」")
        if e.get("assess") and not (b.get("coordinate") or {}).get("client"):
            add(errs, f"elements[{k}].assess", "坐标", "判了有利、不利，却没写律师代理哪一方", "需求确认时在 coordinate.client 写明代理方")
    # 3i. 完备性对账：声明的页数 = 读了的页数 + 读不出的页数
    for j, m in enumerate(b["materials"]):
        pg = m.get("reconcile")
        if not pg: continue
        un = pg.get("unreadable") or []
        if pg["read"] + len(un) != pg["declared"]:
            add(errs, f"materials[{j}].reconcile", "对账", f"{m['id']} 声明 {pg['declared']} 页，读了 {pg['read']} 页、读不出 {len(un)} 页，对不上", "补读漏掉的页，或把读不出的页号写进 unreadable")
        if un:
            add(warns, f"materials[{j}].reconcile.unreadable", "对账", f"{m['id']} 第 {'、'.join(map(str, un))} 页读不出，图上不会有这几页的内容", "交付时向律师披露；能补扫的补扫")
    # 3j. 逐句判定：每行都要有判定；判为事实的要对到元素；判为非事实的要写理由；元素引的行要被判为事实
    if b.get("readings") is not None:
        R = {}
        for j, r in enumerate(b["readings"]):
            key = (r["d"], r["ln"])
            if key in R: add(errs, f"readings[{j}]", "逐句判定", f"{r['d']} 第 {r['ln']} 行判定了两次", "一行只判一次，几件事写进 els")
            R[key] = (j, r)
            if r["verdict"] == "事实":
                if not r.get("els"): add(errs, f"readings[{j}].els", "逐句判定", f"{r['d']} 第 {r['ln']} 行判为事实，却没对到元素", "写出对应的元素编号；一行几件事就写几个")
                for x in r.get("els") or []:
                    if x not in T: add(errs, f"readings[{j}].els", "引用", f"{x} 不是已有的元素", "改成已有的元素编号")
            elif not r.get("why"):
                add(errs, f"readings[{j}].why", "逐句判定", f"{r['d']} 第 {r['ln']} 行判为{r['verdict']}，没写理由", "一句话写明为什么不算事实（如「法院说理」「程序性表述」）")
        for m in b["materials"]:
            if m.get("background"): continue
            miss = [i for i, t in enumerate(m["lines"]) if t.strip() and (m["id"], i) not in R]
            if miss:
                add(errs, f"materials[{[x['id'] for x in b['materials']].index(m['id'])}]", "逐句判定",
                    f"{m['id']} 有 {len(miss)} 行没有判定（第 {'、'.join(map(str, miss[:12]))}{' 等' if len(miss) > 12 else ''} 行），可能漏了事实", "逐行判定：是事实就对到元素，不是就写理由")
        for k, e in enumerate(E):
            for i, r in enumerate(e.get("recs") or []):
                if "ln" not in r: continue
                j_r = R.get((r["d"], r["ln"]))
                if j_r and j_r[1]["verdict"] != "事实":
                    add(errs, f"elements[{k}].recs[{i}]", "逐句判定", f"{e['id']} 引了 {r['d']} 第 {r['ln']} 行，但那一行判为{j_r[1]['verdict']}", "两处对齐：要么改判定，要么改引用")
                elif j_r and e["type"] == "事实" and e["id"] not in (j_r[1].get("els") or []):
                    add(warns, f"elements[{k}].recs[{i}]", "逐句判定", f"{e['id']} 引了 {r['d']} 第 {r['ln']} 行，那一行的判定里没列它", "把它加进那一行的 els")
    # 3k. 要点清单：本类案件的每个要点，要么底稿里有对应的事实，要么律师写明「材料里没有」或「不适用」
    roles = pack_roles(v8dir).get(b["meta"].get("pack"), [])
    have = {e.get("role") for e in E if e["type"] == "事实" and e.get("role")}
    told = {}
    for j, x in enumerate(b.get("checklist") or []):
        if x["role"] not in roles:
            add(errs, f"checklist[{j}].role", "要点", f"「{x['role']}」不是本类案件的要点", f"可用：{'、'.join(roles)}")
        told[x["role"]] = x
        if x["role"] in have and x["status"] == "材料里没有":
            add(errs, f"checklist[{j}]", "要点", f"写了「{x['role']}」材料里没有，底稿里却有这个要点的事实", "两处对齐：删掉这条结论，或改事实的要点")
        if x["by"] != "律师":
            add(warns, f"checklist[{j}]", "待律师确认", f"「{x['role']}」{x['status']}是模型的建议", "律师确认后把 by 改为「律师」")
    for r in roles:
        if r not in have and r not in told:
            add(warns, "elements", "要点未见", f"本类案件的要点「{r}」底稿里没有对应的事实", "回材料里找；确实没有，请律师在 checklist 里写明「材料里没有」或「不适用」")
    # 3c. 状态码核：没有条件词、状态词的，不得标拟议（V0 规范 4.4）
    for k, e in enumerate(E):
        if e.get("state") == "拟议":
            txt = (e.get("text") or "") + "".join(r.get("q", "") + "".join(r.get("qx") or []) for r in e.get("recs") or [])
            if not any(w in txt for w in COND):
                add(errs, f"elements[{k}].state", "状态", f"{e['id']} 标为拟议，但正文和引语里没有条件词或状态词", "按原文改状态（已发生、约定、推定、拟议、假设），或把带「拟」「将」「如」等词的那段放进引语；不要把这件事删掉")
    # 3d. 记载不一，待律师裁决（投影试验第三节第 2 条）
    decided = {d["of"] for d in b.get("decisions") or []}
    for k, e in enumerate(E):
        if e["type"] != "事实": continue
        ss = sorted({r["s"] for r in e["recs"] if r.get("p") == "day" and r.get("s")})
        if len(ss) > 1 and e["id"] not in decided:
            add(warns, f"elements[{k}].recs", "待裁决", f"{e['id']} 的日期记载不一：{'、'.join(ss)}", "请律师在 decisions 里选一条；未裁决前，投影不替律师选，这件事进取舍清单（规范第四十八条）")
    # 3d2. 金额记载不一（E5 两轮被测模型都指出、引擎没列：借条 50 万元，回单 48 万元）
    for k, e in enumerate(E):
        if e["type"] != "事实": continue
        kind_, am = amount_view(e.get("recs"))
        if kind_ == "不一" and e["id"] not in decided:
            add(warns, f"elements[{k}].recs", "待裁决", f"{e['id']} 的金额记载不一：{'、'.join(f'{x:g}' for x in am)}", "请律师在 decisions 里选一条；未裁决前，算数的图（如金额瀑布图）不用这件事的金额（第四十八条、第五十三条）")
    # 3d3. 疑似同一笔被拆成几件事（E5 第 3 轮：借条 50 万、回单 48 万被抽成两件「借款交付」，引擎看不见记载不一）
    give = [e for e in E if e["type"] == "事实" and e.get("role") == "借款交付" and e.get("state") == "已发生"]
    amts = {e["id"]: sorted({r["amt"] for r in e.get("recs") or [] if isinstance(r.get("amt"), (int, float))}) for e in give}
    if len(give) > 1 and len({tuple(v) for v in amts.values() if v}) > 1:
        ids_ = "、".join(e["id"] for e in give)
        add(warns, "elements[*].role", "疑似同一笔", f"{ids_} 都是借款交付，金额不同（{'；'.join(f'{k} {v}' for k, v in amts.items() if v)}）：若是同一笔，应合成一件事、几条记载并列，交律师裁决",
            "请律师看是不是同一笔；是的，把记载并到一件事下（第四十八条）")
    # 3e. 截止日：取材料取得时点的最晚者（规范第二十条）
    acq = [m.get("acquired") for m in b["materials"]]
    if all(acq):
        if b["meta"].get("cutoff") != max(acq):
            add(errs, "meta.cutoff", "截止日", f"资料截止日应为 {max(acq)}（材料取得时点的最晚者）", "由程序填，不手写")
    else:
        add(warns, "materials[*].acquired", "截止日", f"{sum(1 for a in acq if not a)} 份材料没有取得时点，信息不穿越无法机检", "律师补取得时点（我方拿到材料的日期）")
    # 3f. 逐行核：记载写了行号的，引语与日期原文都须在那一行里
    M = {m["id"]: m for m in b["materials"]}
    nz = lambda x: re.sub(r"\s", "", x or "")
    for k, e in enumerate(E):
        for i, r in enumerate(e.get("recs") or []):
            if r.get("lns") and r.get("d") in M:         # 表格类：几行合起来是一件事（第 91 项）；每段引语各在其中一行，不许跨行拼
                L = M[r["d"]]["lines"]; bad_ = [n for n in r["lns"] if n >= len(L)]
                if bad_:
                    add(errs, f"elements[{k}].recs[{i}].lns", "引用", f"{r['d']} 只有 {len(L)} 行，第 {bad_[0]} 行不存在", "改成所引那几行的行号"); continue
                LS = [nz(L[n]) for n in r["lns"]]
                for key, xs in (("q", [r.get("q")]), ("qx", r.get("qx") or []), ("raw", [r.get("raw")] if r.get("raw") else [])):
                    for j, x in enumerate(xs):
                        if x and not any(nz(x) in l_ for l_ in LS):
                            add(errs, f"elements[{k}].recs[{i}].{key}" + (f"[{j}]" if key == "qx" else ""), "照录", f"引语不在 {r['d']} 第 {'、'.join(map(str, r['lns']))} 行的任何一行里", "每段从其中一行逐字复制，不跨行拼接")
                continue
            if "ln" not in r or r.get("d") not in M: continue
            L = M[r["d"]]["lines"]
            if r["ln"] >= len(L):
                add(errs, f"elements[{k}].recs[{i}].ln", "引用", f"{r['d']} 只有 {len(L)} 行，第 {r['ln']} 行不存在", "改成引语所在的行号（从 0 起）"); continue
            line = nz(L[r["ln"]])
            if nz(r.get("q")) not in line:
                add(errs, f"elements[{k}].recs[{i}].q", "照录", f"引语不在 {r['d']} 第 {r['ln']} 行里（可能引错行、跨行拼接或改了字）", "从那一行逐字复制；跨行的事拆成几条记载")
            for j, x in enumerate(r.get("qx") or []):
                if nz(x) not in line:
                    add(errs, f"elements[{k}].recs[{i}].qx[{j}]", "照录", f"内容引语不在 {r['d']} 第 {r['ln']} 行里（可能引错行、跨行拼接或改了字）", "从那一行逐字复制")
            if r.get("raw") and nz(r["raw"]) not in line and re.search(r"\d|[〇一二三四五六七八九十]+[年月日]|腊月|正月|当日|当天|次日|翌日|同日", r["raw"]):   # 「未载明日期」之类不是日期原文
                add(errs, f"elements[{k}].recs[{i}].raw", "日期出处", f"日期原文「{r['raw']}」不在 {r['d']} 第 {r['ln']} 行里", "日期在别的行，就引那一行；是推出来的，写 inf")
    # 3g. 日期挂靠（真实错误测试 12-05：13 处日期挂错，原有核对只拦下 2 处）
    #   一、日期原文不在引语里：V8 只对能解析成年月日的日期查，「2022年9月28日至2025年9月27日」「2024/3/5 10:40」漏过；这里不论格式都查；
    #   二、引语里有两个以上日期：挂的是哪一个须律师确认（如「6月1日发消息，请于6月15日前还款」）；
    #   三、相对日期（当日、次日、此时……）没写推定依据：须写清相对于哪一天。
    MON = "January|February|March|April|May|June|July|August|September|October|November|December"
    DT = re.compile(r"(?:\d{4}年)?\d{1,2}月\d{1,2}日|\d{4}[/.\-]\d{1,2}[/.\-]\d{1,2}|\d{4}年\d{1,2}月|腊月[^\s，。、]{1,3}|正月[^\s，。、]{1,3}"
                    rf"|\d{{1,2}}\s?(?:{MON})\s?\d{{4}}|(?:{MON})\s?\d{{1,2}},?\s?\d{{4}}")    # 外文日期（第 91 项）
    REL = re.compile(r"^(当日|当天|同日|次日|翌日|此时|当时|同月|当月|次月|前一日|同年|当年)$")
    for k, e in enumerate(E):
        for i, r in enumerate(e.get("recs") or []):
            raw = r.get("raw")
            if not raw: continue
            q = nz(r.get("q")) + "".join(nz(x) for x in r.get("qx") or [])
            if (nz(raw) not in q and not REL.match(raw) and r.get("p") not in ("day", "month")
                    and (DT.search(raw) or re.search(r"\d", raw))):        # 「未载明日期」之类不是日期原文，不查
                add(errs, f"elements[{k}].recs[{i}].raw", "日期出处", f"日期原文「{raw}」不在这条记载的引语里，读者看不到日期从哪来，也可能挂错了事", "把含这个日期的那一段放进 q 或 qx；日期属于别的事，就改挂到那件事上")
            # 有内容引语的，只数内容引语里的日期：q 是整行，一行里常有好几件事的日期（多案试转 12-05：
            # 按整行数，两份判决各报十几条，几乎都是别的事的日期）
            ds = {nz(x) for x in DT.findall("".join(r.get("qx") or []) or (r.get("q") or ""))}
            if len(ds) >= 2 and nz(raw) in ds:
                add(warns, f"elements[{k}].recs[{i}].raw", "多日期", f"引语里有 {len(ds)} 个日期（{'、'.join(sorted(ds))}），这件事挂的是「{raw}」", "请律师确认挂的是事情发生那天，不是期限或另一件事的日期")
            an = r.get("anchor")
            if an:
                tgt = next((x for x in E if x["id"] == an["el"]), None)
                if tgt is None or an.get("rec", 0) >= len(tgt.get("recs") or []):
                    add(errs, f"elements[{k}].recs[{i}].anchor", "引用", f"锚点 {an['el']} 不存在或没有第 {an.get('rec', 0)} 条记载", "锚点指向相对日期所依据的那件事")
                elif not tgt["recs"][an.get("rec", 0)].get("s"):
                    add(warns, f"elements[{k}].recs[{i}].anchor", "相对日期", f"锚点 {an['el']} 那条记载本身没有日期，推不出", "先给锚点那件事补上日期，或换锚点")
            if REL.match(raw) and not r.get("inf") and not an:
                add(warns, f"elements[{k}].recs[{i}].raw", "相对日期", f"日期写的是「{raw}」，没写相对于哪一天", "在 inf 里写推定依据（如「当日＝上一句的 2023年3月1日」），或请律师确认")
    # 3l. 三码与出现时点（功能 1-3、1-4；附件二第二步、第四步）
    D = derive(b)
    nodate = [m["id"] for m in b["materials"] if not m.get("dated")]
    if nodate:
        add(warns, "materials[*].dated", "出现时点", f"{len(nodate)} 份材料没写形成日期（{'、'.join(nodate[:8])}），引它们的元素推不出出现时点", "补材料的形成日期（落款日、发送日、出具日）")
    nosrc = [m["id"] for m in b["materials"] if not m.get("confirm")]
    if nosrc:
        add(warns, "materials[*].confirm", "可靠度", f"{len(nosrc)} 份材料没写程序确认（未提交、已提交、已质证……）", "按附件三第二节写；不知道的写未提交，并请律师确认")
    for k, e in enumerate(E):
        d_ = D.get(e["id"]) or {}
        if e["type"] != "主体" and not e.get("recs") and e["type"] not in ("争点", "规范", "事务"):
            add(warns, f"elements[{k}].recs", "出处", f"{e['id']} 没有出处", "每个元素要有出处（第三十三条）；律师补充的标「律师陈述」并加一份陈述材料")
        for key, label in (("source", "来源"), ("confirm", "程序确认"), ("handling", "转手程度")):
            if key in e:
                got = d_.get(key); same = (e[key] in got) if isinstance(got, list) else (e[key] == got)
                if not same and not e.get("override_why"):
                    add(errs, f"elements[{k}].{key}", "可靠度", f"{e['id']} 的{label}写的是「{e[key]}」，按所引材料推出的是「{got}」，改了却没写理由", "写 override_why（时间、原因和依据，第三十五条），或删掉这个字段由程序推")
        # 信息不穿越（红线，第七条、第二十条）：资料截止日之后形成的材料不得用
        co = b["meta"].get("cutoff")
        if co and d_.get("appeared") and d_["appeared"] > co:
            add(errs, f"elements[{k}].recs", "信息不穿越", f"{e['id']} 所引材料形成于 {d_['appeared']}，晚于资料截止日 {co}", "资料截止日以后的材料不能用；要用，就把截止日改到交付时点并重新出方案（第七条）")
        bl = b["meta"].get("baseline")
        if bl and e["type"] == "事实" and e.get("state") == "已发生" and not e.get("post"):
            late = sorted({r["s"] for r in e.get("recs") or [] if r.get("s") and r["s"][:len(bl)] > bl})
            if late and all(r.get("s") and r["s"][:len(bl)] > bl for r in e.get("recs") or [] if r.get("s")):
                add(errs, f"elements[{k}].post", "信息不穿越", f"{e['id']} 发生在 {late[0]}，晚于状态基准日 {bl}，不能改写基准日的状态", "标 post: true 作为期后事项另行标注（第七条）")
    # 3l2. 转述与币种（多案试转第 2 批）
    MID = {m["id"] for m in b["materials"]}
    for k, e in enumerate(E):
        for i, r in enumerate(e.get("recs") or []):
            if r.get("via") and r["via"] not in MID:
                add(errs, f"elements[{k}].recs[{i}].via", "引用", f"转述的一手出处 {r['via']} 不是已有的材料", "写一手材料的编号；一手材料没拿到的，先把它列进材料（读不出也列）")
            if r.get("via") == r.get("d"):
                add(errs, f"elements[{k}].recs[{i}].via", "引用", "转述的一手出处不能是同一份材料", "via 写被转述的那份材料")
            if r.get("cur") and not isinstance(r.get("amt"), (int, float)):
                add(errs, f"elements[{k}].recs[{i}].cur", "格式", "写了币种没写金额", "amt 写数，cur 写币种")
        curs = {r.get("cur") or "默认" for r in e.get("recs") or [] if isinstance(r.get("amt"), (int, float))}
        if len(curs) > 1:
            add(warns, f"elements[{k}].recs", "币种", f"{e['id']} 几条记载的币种不同（{'、'.join(sorted(curs))}），金额不能直接比", "换算须写汇率与日期，由程序算")
    # 3l3. 第 91 项：日期不详按先后排、期限一类、译文与译者、识读稿未校对
    T_ = {e["id"]: e for e in E}
    for k, e in enumerate(E):
        oa = e.get("order_after")
        if oa:
            if T_.get(oa, {}).get("type") != "事实":
                add(errs, f"elements[{k}].order_after", "引用", f"{oa} 不是已有的事实", "写排在它之后的那件事的编号")
            else:
                seen_, cur = {e["id"]}, oa
                while cur and cur in T_ and cur not in seen_:
                    seen_.add(cur); cur = T_[cur].get("order_after")
                if cur in seen_:
                    add(errs, f"elements[{k}].order_after", "引用", f"{e['id']} 的先后关系绕成了圈", "日期不详的事只能挂在有先后的链上")
            if any(r.get("p") == "day" for r in e.get("recs") or []):
                add(warns, f"elements[{k}].order_after", "日期不详", f"{e['id']} 有到日的日期，又写了排在 {oa} 之后", "有日期就按日期，删掉 order_after")
        if e["type"] == "期限":
            if not e.get("due"):
                add(errs, f"elements[{k}].due", "期限", f"{e['id']} 是期限，没写届满日", "写 due（2026-06-30）")
            if not e.get("basis"):
                add(errs, f"elements[{k}].basis", "期限", f"{e['id']} 没写依据", "法定、约定、单方要求、内部安排（第九十三条）")
            if not e.get("recs"):
                add(errs, f"elements[{k}].recs", "出处", f"{e['id']} 期限没有出处", "引写明期限的那一句")
        for i, r in enumerate(e.get("recs") or []):
            m_ = M.get(r.get("d")) or {}
            if r.get("tr") and not m_.get("translator"):
                add(errs, f"elements[{k}].recs[{i}].tr", "译文", f"{r['d']} 用了译文，材料没写译者", "在材料上写 translator；模型译的写「模型译，待律师核」")
    ocr = [m["id"] for m in b["materials"] if m.get("transcribed") == "OCR未校对" and not m.get("proofread")]
    if ocr:
        add(warns, "materials[*].transcribed", "识读稿", f"{len(ocr)} 份材料是未校对的识读稿（{'、'.join(ocr[:6])}）：照录以原件为准，引它们的事不上对外的图", "人工逐字校对后写 proofread: true")
    # 3m. 规范、判例的结构化出处（功能 1-8）
    for k, e in enumerate(E):
        if e["type"] != "规范": continue
        c = e.get("cite")
        if not c:
            add(warns, f"elements[{k}].cite", "出处", f"{e['id']} 是规范，没有结构化出处", "法条写 law、article（第X条）、version；判例写 caseNo、court")
            continue
        if c.get("law") and not c.get("article"):
            add(errs, f"elements[{k}].cite.article", "出处", f"{e['id']} 写了法名没写条号", "写「第X条」，用汉字")
        if c.get("law") and not c.get("version"):
            add(errs, f"elements[{k}].cite.version", "出处", f"{e['id']} 没写版本（施行或修正日期）", "法条以基准日有效的文本为准，写版本日期")
        if c.get("caseNo") and not c.get("court"):
            add(errs, f"elements[{k}].cite.court", "出处", f"{e['id']} 写了案号没写法院", "补法院名称")
        if not c.get("law") and not c.get("caseNo"):
            add(errs, f"elements[{k}].cite", "出处", f"{e['id']} 的出处既无法名也无案号", "写 law 或 caseNo")
        if c.get("verified") != "已核":
            add(warns, f"elements[{k}].cite.verified", "未核", f"{e['id']} 的条号、案号还没对官方文本核过", "核对基准日有效的官方文本后写「已核」；没核的上图写「未核」")
    # 3n. 法律关系类型与照录用词（功能 1-7）：类型只供联动与法律核对，不决定线型（第六十八条）
    KW = {"担保": ("保证", "担保", "抵押", "质押", "质权", "留置"), "持股": ("持股", "股权", "股东", "出资", "%"),
          "任职": ("董事", "经理", "法定代表人", "监事", "任职", "员工", "职工"), "亲属": ("夫妻", "配偶", "父", "母", "子", "女", "兄", "弟", "姐", "妹", "亲属")}
    for k, e in enumerate(E):
        if e["type"] != "法律关系": continue
        if not e.get("kind"):
            add(warns, f"elements[{k}].kind", "关系类型", f"{e['id']} 没写法律关系类型", "按第七十五条取：持股、债权、担保、任职、亲属、合同当事人、代理、标的、其他")
            continue
        words = KW.get(e["kind"])
        txt = (e.get("label") or "") + "".join(r.get("q", "") + "".join(r.get("qx") or []) for r in e.get("recs") or [])
        if words and not any(w in txt for w in words):
            add(warns, f"elements[{k}].kind", "关系类型", f"{e['id']} 标为「{e['kind']}」，照录用词和引语里没有对应的词", "核对类型是否标错；确属此类的，请律师确认")
    # 3o. 法律分析层（功能 1-10）：要件指回底稿；模型起草的只是建议
    an = b.get("analysis")
    if an:
        if an.get("by") != "律师":
            add(warns, "analysis.by", "待律师确认", "法律分析层是模型的建议（请求权基础、要件、举证责任、前景）", "律师逐项看过后把 by 改为「律师」；未确认前不上对外的图")
        for pi, part in enumerate(an.get("parts") or []):
            for ci, cb in enumerate(part.get("claim_bases") or []):
                for j, x in enumerate(cb.get("basis_ref") or []):
                    if T.get(x) != "规范":
                        add(errs, f"analysis.parts[{pi}].claim_bases[{ci}].basis_ref[{j}]", "引用", f"{x} 不是已有的规范", "先在 elements 里建规范（N01…，写 cite），再引用")
                for ei, el_ in enumerate(cb.get("elements") or []):
                    base = f"analysis.parts[{pi}].claim_bases[{ci}].elements[{ei}]"
                    for j, x in enumerate(el_.get("facts_ref") or []):
                        if T.get(x) != "事实":
                            add(errs, f"{base}.facts_ref[{j}]", "引用", f"{x} 不是已有的事实", "要件只指向底稿里的事实编号")
                    for j, x in enumerate(el_.get("evidence_ref") or []):
                        if x not in {m["id"] for m in b["materials"]}:
                            add(errs, f"{base}.evidence_ref[{j}]", "引用", f"{x} 不是已有的材料", "证据指向 materials 的编号")
                    if el_.get("dispute") == "有争议待证" and not el_.get("facts_ref"):
                        add(errs, f"{base}.facts_ref", "出处", f"{el_.get('id')} 是有争议的要件，没有指回任何事实", "写 facts_ref；材料里没有的，写进待补（todo）并标未核")
    # 2. 记载核对：交给 V8
    E8, W8, _ = _v8(v8dir).check(to_v8(b))
    for lst, src in ((errs, E8), (warns, W8)):
        for msg in src:
            rule, fix = next(((r, f) for pat, r, f in FIX if re.search(pat, msg)), ("V8 核对", "见问题描述"))
            add(lst, _path(b, msg), rule, msg, fix)
    # 过滤后的序号换回原底稿的序号，路径才对得上律师看到的那份底稿
    def remap(x):
        x["path"] = re.sub(r"^elements\[(\d+)\]", lambda m: f"elements[{back[int(m.group(1))]}]", x["path"])
        x["msg"] = re.sub(r"elements\[(\d+)\]", lambda m: f"elements[{back[int(m.group(1))]}]", x["msg"])
        return x
    errs = errs[:nfmt] + [remap(x) for x in errs[nfmt:]]
    warns = [remap(x) for x in warns]
    return errs, warns

def main():
    if len(sys.argv) < 2: print(__doc__); sys.exit(2)
    b = json.load(open(sys.argv[1], encoding="utf-8"))
    errs, warns = check(b, *(sys.argv[2:3]))
    for tag, lst in (("错误", errs), ("提醒", warns)):
        for x in lst: print(f"{tag}｜{x['path']}｜{x['rule']}｜{x['msg']}｜改法：{x['fix']}")
    print(f"错误 {len(errs)} 条，提醒 {len(warns)} 条"); sys.exit(1 if errs else 0)
if __name__ == "__main__": main()
