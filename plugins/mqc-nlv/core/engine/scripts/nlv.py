# -*- coding: utf-8 -*-
"""V0 规范引擎：把《诉讼可视化表达规范》做成能跑的流程，程序驱动整件案子从材料到出图，模型只在固定点填空。

程序按七个环节推进；每一步只给模型一件事、几句话；模型交回的东西过校验才算数；
该律师定的事，程序问、程序记，模型不能替。

用法：
  nlv.py init   案件目录 [--kind 争议|交易] [--pack lending……] [--title 案名]  建案件（只建引擎自己的 .nlv 目录）
  nlv.py next   案件目录                         现在该做的一件事
  nlv.py said   案件目录 问题号 "律师原话" [--改] 记律师的话（问题号见 next 的输出；改已答过的一问要加 --改）
  nlv.py fallback 案件目录 问题号                律师说「你看着办」或答不了：程序按第三十条兜底并标明
  nlv.py add    案件目录 文件…… --as 书证        加材料（陈述、书证、电子数据、证言；收 .txt .md .docx .doc 与有文字层的 PDF）
  nlv.py submit 案件目录 文件                    交回模型做的东西（环节②：一批抽取结果）
  nlv.py status 案件目录                         七个环节各到哪一步、等谁
  nlv.py retitle 案件目录 F04 "新事项名"         出图被拦后改事项名（只改概括类文字），next 重出图
  nlv.py waiting 案件目录                        只读：引擎正在等律师答哪一问（问题号），不等律师则空
"""
import json, shutil, os, sys, time, hashlib, re

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec_tables as T
# 底稿核心（核对器、修错前置、投影、同一编号核对）在插件的 core 目录，只有一份
SKILLS = os.environ.get("NLV_SKILLS", os.path.normpath(os.path.join(HERE, "..", "..", "..", "skills")))
V0 = os.environ.get("NLV_CORE", os.path.normpath(os.path.join(HERE, "..", "..", "scripts")))
sys.path.insert(0, V0)

STAGES = ["⓪ 预置", "① 需求确认", "② 进料汇总", "③ 输出确认", "④ 分发生成", "⑤ 依法修改", "⑥ 质检交付"]
MAX_RETRY = 3        # 同一处错退回三次即停（R0：同一步报错 12 次）
BATCH = 40           # 环节②每批至少给模型的行数（短材料一批到底）
BATCH_CHARS = 3000   # 每批字数上限：识读稿常是一行几个字（V0 复杂材料实测：13 份再审材料按 40 行一批排出 186 批），按字数切
BATCH_MAX = 200      # 每批行数上限

# 环节②给模型的话：只放这一步用得着的（2-8 机器版规范：每步几百字，desc_check 管 800 字以内）
# 第 3 条后半的来历：E5 第 4 轮被测模型找不到「诉请」这一档；第 5 轮我写成「一方的说法记成主张」说宽了，
# 起诉状、答辩状里的事实经过被记成主张，与书证的记载不一就比不出来，于是收窄成现在这样。
INGEST_RULES = """规矩（违反的会被退回）：
1. 只抽上面这几行里有的；引语 q、qx 从原文逐字复制连续的一段，不改字、不补字；ln 写所引行的行号。
2. 主体 A、客体 O、事实 F、法律关系 R、主张 C，编号接着下面给的编；已建过的主体用原编号，不重建。
3. 事实写 state：已发生、约定、推定、拟议、假设；承诺、约定不写成已发生（第五十四条）。诉讼请求、抗辩记成主张 C，不写 state。
4. 同一件事几处记载不一（日期、金额不同；诉状、答辩状所述也算），几条记载都放进这一件事的 recs，不拆成几件事、不替律师选（第四十八条）；金额写 amt。不同的事不并成一件：两个日期说的是两件事（如签约与成立、决议与付款），各记一件。
5. 日期写 s（如 2023-03-01）与 p（day、month、approx……）；不确定就写 p: none，不猜。
6. 推出来的日期（没写年份、相对日期、农历），记载里写 inf 代号，并在 inferences 里写依据：{"Y": {"n": "原文未载年份", "basis": "……"}}。
格式：{"elements": [ {"id":"A01","type":"主体","name":"……"}, {"id":"R01","type":"法律关系","from":"A01","to":"A02","label":"……","state":"已发生","recs":[……]},
 {"id":"F05","type":"事实","text":"……","title":"动词开头的事项名","state":"已发生","recs":[{"d":"L-01","ln":3,"q":"……","p":"day","s":"2023-03-01","raw":"2023年3月1日","amt":50}]},
 {"id":"C01","type":"主张","text":"判令……","recs":[……]} ]}"""

# 环节①的三问，原文固定（第三十条）。模型只能原样转给律师。
QUESTIONS = {
    "Q1": ("受众", "这张图给谁看？（例如：法官、对方、客户、团队内部、自己、社会大众……）"),
    "Q2": ("时间", "什么时候看？（例如：接受咨询时、谈案、开庭前、庭审时、庭后、结案后；是一审还是二审、再审？）"),
    "Q3": ("说什么", "最想让看图的人记住哪一件事？（一句话即可；说不上来也可以，后面再定）"),
}

# 律师原话 → 规范用语。只做字面对照，对不上就再问，不猜。
AUD_WORDS = [("审判人员", ["法官", "审判", "合议庭", "法院", "仲裁庭"]), ("办案人员", ["检察", "公安", "仲裁员", "警察"]),
             ("对手", ["对方", "对手", "被告律师", "原告律师"]), ("顾问单位", ["顾问单位", "常年顾问", "董事会", "股东会"]),
             ("客户", ["客户", "委托人"]), ("咨询人", ["咨询人", "来咨询"]), ("同行", ["同行", "律师同行", "会诊"]),
             ("社会大众", ["公众", "大众", "社会", "公众号", "媒体"]), ("团队内部", ["团队", "同事", "内部", "助理"]),
             ("自己", ["自己", "我自己"]), ("审核机关", ["证监会", "交易所", "审核机关", "反垄断"])]
TIME_WORDS = [("接受咨询", ["咨询"]), ("谈案", ["谈案"]), ("庭前", ["庭前", "开庭前", "起诉前", "起诉时", "立案", "听证前"]),
              ("庭审时", ["庭审", "开庭时", "当庭", "庭上"]), ("庭后", ["庭后", "开庭后", "代理词"]),
              ("结案后", ["结案", "判决后", "判了"]), ("被评价后", ["评价"])]
LEVEL_WORDS = [("再审", ["再审"]), ("二审", ["二审", "上诉"]), ("一审", ["一审"])]
DESENS = {"同行", "社会大众"}      # 案件以外的人：必须脱敏（第十五条第一项、红线 6）
LEAVE_IT = ["你看着办", "你定", "随便", "都行", "不知道", "你决定"]


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


# ---------- 状态：只有引擎写；写时记指纹，读时核对 ----------

def _dir(case):
    return os.path.join(case, ".nlv")


def _digest(st):
    return hashlib.sha256(json.dumps(st, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load(case):
    p = os.path.join(_dir(case), "state.json")
    if not os.path.isfile(p):
        raise SystemExit(f"这个目录还没建案件：先跑 nlv.py init {case}")
    st = json.load(open(p, encoding="utf-8"))
    seal = open(os.path.join(_dir(case), "seal"), encoding="utf-8").read().strip()
    if _digest(st) != seal:
        # 状态被引擎以外改过（R0 B11：AI 在律师目录里留脚本、改文件）
        raise SystemExit("状态文件被引擎以外的程序改过，不能继续。请把 .nlv/state.json 恢复成引擎写的样子，"
                         "或删掉 .nlv 重新 init。律师的话只能经 said 命令记。")
    return st


def save(case, st):
    os.makedirs(_dir(case), exist_ok=True)
    json.dump(st, open(os.path.join(_dir(case), "state.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(_dir(case), "seal"), "w", encoding="utf-8").write(_digest(st))


def meter(case, action, **kw):
    """用量记账（2-10）：每次命令一行。"""
    rec = dict(t=now(), action=action, **kw)
    with open(os.path.join(_dir(case), "用量.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ---------- 环节① ----------

def match(text, table):
    hits = [k for k, ws in table if any(w in text for w in ws)]
    return hits


def coords_done(st):
    c = st["coords"]
    return all(k in c for k in ("受众", "时间", "说什么"))


def target_of(st):
    """查附件五默认目标表；返回 (目标或 None, 说明, 是否受限)。"""
    c = st["coords"]
    aud, tm = c["受众"]["value"], c["时间"]["value"]
    if st["kind"] == "争议":
        if aud == "审核机关":
            return None, "争议事务的默认目标表没有审核机关一行，按受众档位与第二十六条推导，请律师定", False
        row = T.DISPUTE_TARGETS[aud]
        cell = row[T.DISPUTE_TIMES.index(tm)]
        if cell.startswith("同"):          # 客户同顾问单位、自己同团队、办案人员同审判人员
            ref = {"同顾问单位": "顾问单位", "同团队": "团队内部", "同审判人员": "审判人员"}[cell]
            cell = T.DISPUTE_TARGETS[ref][T.DISPUTE_TIMES.index(tm)]
        if cell.startswith("空"):
            why = T.DISPUTE_EMPTY_WHY.get((aud, tm)) or (cell.split("×", 1)[1] if "×" in cell else "附件五第三节")
            return None, f"「{aud} × {tm}」是空格子（{why}），按第三十一条不应当制图，请律师换一个受众或时间", False
        lvl = c.get("审级", {}).get("value")
        if lvl in ("二审", "再审") and aud in ("审判人员", "办案人员"):
            cell = cell.replace("裁断（一审）/ 审查（二审、再审）", "审查").replace("裁断", "审查")
            return cell, f"附件五第三节；审级为{lvl}，「裁断」读作「审查」", (aud, tm) in T.RESTRICTED
        if lvl == "一审" and aud in ("审判人员", "办案人员"):
            cell = cell.replace("裁断（一审）/ 审查（二审、再审）", "裁断").replace("裁断 / 审查", "裁断")
            return cell, "附件五第三节；审级为一审", (aud, tm) in T.RESTRICTED
        return cell, "附件五第三节", (aud, tm) in T.RESTRICTED
    row = T.DEAL_TARGETS.get(aud)
    if not row:
        return None, "交易事务的默认目标表（试行）只列常用格，这一类受众按受众档位与第二十六条推导，请律师定", False
    cell = row[T.DEAL_TIMES.index(tm)]
    if cell.startswith("空"):
        return None, f"「{aud} × {tm}」是空格子（附件五第四节），请律师换一个受众或时间", False
    return cell, "附件五第四节（试行）", False


def next_task(st):
    """现在该做的一件事。只返回几句话。"""
    if st["stage"] == 1:
        for q, (key, text) in QUESTIONS.items():
            if key not in st["coords"]:
                pend = st["pending"].get(q)
                if pend:
                    return dict(who="律师", ask=q, say=pend,
                                how=f"把上面这句原样转给律师；律师回答后跑：nlv.py said 案件目录 {q} \"律师原话\"")
                return dict(who="律师", ask=q, say=text,
                            how=f"把上面这句原样转给律师，不要替律师答；律师回答后跑：nlv.py said 案件目录 {q} \"律师原话\"。"
                                f"律师说「你看着办」或答不了，跑 nlv.py fallback 案件目录 {q}")
        tgt, basis, restricted = target_of(st)
        if tgt is None:
            return dict(who="律师", ask="Q1", say=basis,
                        how="把上面这句原样转给律师；律师改了受众或时间后，用 said 重记那一问（会覆盖原来的）")
        if restricted and "受限确认" not in st["said"]:
            return dict(who="律师", ask="R1", say=f"给社会大众、案件审理中（{st['coords']['时间']['value']}）的图，"
                        "按第十五条第四项要先经您确认，并遵守执业规范对案件评论的限制。确认要做吗？",
                        how="原样转给律师；律师确认后跑：nlv.py said 案件目录 R1 \"律师原话\"")
        if st["coords"]["受众"]["value"] in DESENS and "脱敏确认" not in st["said"]:
            if st.get("desens_blocked"):
                return dict(who="律师", ask="R2", say=st["desens_blocked"], how="原样转给律师；律师回答后跑：nlv.py said 案件目录 R2 \"律师原话\"")
            return dict(who="律师", ask="R2", say=f"给{st['coords']['受众']['value']}看的图必须脱敏（红线 6，第十五条第一项）。"
                        "程序会把主体名称换成代称（自然人A、单位A……），案号、身份证号、手机号、银行卡号换成〔已脱敏〕，出图后再查一遍；"
                        "简称、地址、职务、照片里的字程序认不全，出图后请您过目。分享的若是客户的案件，须先取得客户同意（第十五条第三项）。"
                        "请回答：客户已同意 / 不是客户的案件 / 还没取得同意",
                        how="原样转给律师；律师回答后跑：nlv.py said 案件目录 R2 \"律师原话\"")
        if "P" not in st["said"]:
            # 代理方：与三问一起问，不算三问（缪律师 12-06 定 A）。有利不利、我方对方都由它推出
            return dict(who="律师", ask="P", say="您代理哪一方？（例如：原告张三、被告一方、出借人；还没起诉的说是哪一方）",
                        how="原样转给律师；律师回答后跑：nlv.py said 案件目录 P \"律师原话\"")
        return dict(who="引擎", say="需求确认已完成。", how="", advance=2)
    if st["stage"] == 2:
        if not st.get("materials"):
            return dict(who="律师", ask="MAT", say="请把案件材料交给我（文字稿、Word、有文字层的 PDF；扫描件先读成文字稿），并说明每份是什么：陈述、书证、电子数据、证言。",
                        how="律师给了文件后跑：nlv.py add 案件目录 文件…… --as 类型；律师说「你看着办」，由你按内容提一个类型，加 --by 模型")
        if st.get("blocked"):
            return dict(who="律师", ask="B1", say=st["blocked"],
                        how="原样转给律师；律师说重来，跑：nlv.py said 案件目录 B1 \"律师原话\"")
        b = next_batch(st)
        if b is None:
            return dict(who="引擎", say="进料完成。", how="", advance=3)
        return dict(who="模型", say=batch_task(st, b),
                    how=f"把结果写进一个文件，跑：nlv.py submit 案件目录 文件。只交这一批，不读别的材料")
    if st["stage"] == 3:
        tgt, basis, _ = target_of(st)
        if tgt is None and not st["coords"].get("目标", {}).get("value"):
            return dict(who="律师", ask="Q1", say=basis,
                        how="把上面这句原样转给律师；律师改了受众或时间后，用 said 重记那一问")
        if "client" not in st:
            ids, why = resolve_client(st)
            if ids is None:
                subs = [e for e in st["elements"] if e.get("type") == "主体"]
                lst = "；".join(f"{n}. {e['name']}" for n, e in enumerate(subs, 1))
                return dict(who="律师", ask="P", say=f"{why}请说您代理的是哪一个（说序号或名称，可以几个）：{lst}",
                            how="原样转给律师；律师回答后跑：nlv.py said 案件目录 P \"律师原话\"")
        if "V1" not in st["said"]:
            return dict(who="律师", ask="V1", say=coverage_text(st) + "\n扫读完了吗？有漏抽的，请说是哪几行。",
                        how="原样转给律师；律师回答后跑：nlv.py said 案件目录 V1 \"律师原话\"")
        for f, opts in conflicts(st):
            if f"D-{f}" not in st["said"]:
                return dict(who="律师", ask=f"D-{f}", say=conflict_text(st, f, opts),
                            how=f"原样转给律师；律师回答后跑：nlv.py said 案件目录 D-{f} \"律师原话\"")
        if "K" not in st["said"] or st.get("k_pending"):
            cands = focus_candidates(st)
            lst = "；".join(f"{n}. {t}" for n, (i, t) in enumerate(cands, 1))
            head = st.get("k_pending") or "图上要不要重点标出哪件事？至多两处；不指定就不标（第五十七条）。"
            return dict(who="律师", ask="K", say=f"{head}\n可选（说序号或事项名）：{lst}",
                        how="原样转给律师；律师回答后跑：nlv.py said 案件目录 K \"律师原话\"")
        if not st.get("style"):
            return dict(who="律师", ask="S", say="图用什么风格？奇川风（默认）、白描（黑白，只用于关系图）、歸藏风。风格只换配色字体，不换规矩（第十条）。",
                        how="原样转给律师；律师回答后跑：nlv.py said 案件目录 S \"律师原话\"")
        pl = plan(st)
        ok = st.get("approval", {}).get("fp") == pl["fp"]
        if not ok:
            if st.get("approval"):
                st["approval_void"] = "方案改过，原来的同意作废"
            return dict(who="律师", ask="OK", say=plan_text(pl) + "\n\n同意按这个方案出图吗？",
                        how="原样转给律师；律师不论是同意、不同意还是要改什么（如「受众改成客户」「重点改成第一笔」），都原样跑："
                            "nlv.py said 案件目录 OK \"律师原话\"，由引擎改了再拟方案。不要自己追问或解释律师的话。律师没明说同意，就不出图")
        return dict(who="引擎", say="律师已同意方案。", how="", advance=4)
    if st["stage"] == 4:
        fx = v4_title_faults(st)
        if fx and st.get("fix_tries", 0) < MAX_RETRY:
            lst = "；".join(f"{f}：{why}" for f, why in fx)
            return dict(who="模型", ask="FIX", say=f"大事记简表没出成，下面几件事的事项名不合规（V4 判据）：{lst}。"
                        "请改事项名：动词开头、不带定性词（责任、违约、恶意……）、书名号成对、照录的内容不改。",
                        how="每件跑：nlv.py retitle 案件目录 事实编号 \"新事项名\"；改完跑 next，引擎重出图")
        if not st.get("ledger"):
            return dict(who="引擎", say="正在出图……", how="", render=True)
        return dict(who="律师", say=ledger_text(st) + "\n（依法修改、质检交付这两个环节尚未实现）", how="")
    return dict(who="引擎", say=f"{STAGES[st['stage']]} 尚未实现。", how="")


# ---------- 环节② ----------

def batches(st):
    out = []
    for m in st["materials"]:
        n = len(m["lines"])
        a = 0
        while a < n:
            b, chars = a, 0
            while b < n and b - a < BATCH_MAX and (b - a < BATCH or chars + len(m["lines"][b]) <= BATCH_CHARS):
                chars += len(m["lines"][b]); b += 1
            out.append(dict(key=f"{m['id']}:{a}", d=m["id"], a=a, b=b - 1))
            a = b
    return out


def next_batch(st):
    for b in batches(st):
        if b["key"] not in st["done"]:
            return b
    return None


def next_ids(st):
    nxt = {}
    for pre, typ in (("A", "主体"), ("O", "客体"), ("F", "事实"), ("R", "法律关系"), ("C", "主张")):
        nums = [int(re.sub(r"\D", "", e["id"]) or 0) for e in st["elements"] if e.get("type") == typ]
        nxt[pre] = f"{pre}{(max(nums) + 1 if nums else 1):02d}"
    return nxt


def batch_task(st, b):
    m = next(x for x in st["materials"] if x["id"] == b["d"])
    k = [x["key"] for x in batches(st)].index(b["key"]) + 1
    lines = "\n".join(f"[{i}] {m['lines'][i]}" for i in range(b["a"], b["b"] + 1))
    ids = next_ids(st)
    subs = "、".join(f"{e['id']} {e['name']}" for e in st["elements"] if e.get("type") == "主体") or "无"
    facts = "\n".join(f"  {e['id']} {(e.get('text') or e.get('label') or e.get('name') or '')[:30]}"
                       for e in st["elements"] if e.get("type") in ("事实", "法律关系", "客体", "主张")) or "  无"
    return (f"请抽第 {k}/{len(batches(st))} 批：材料 {m['id']}《{m['name']}》第 {b['a']}—{b['b']} 行（行号从 0 起）。\n"
            f"{lines}\n\n已有主体：{subs}\n已有的事（这一批里再出现的，只补记载：放进 add_recs，如 {{\"F03\": [记载]}}）：\n{facts}\n编号接着用：{'、'.join(ids.values())}\n{INGEST_RULES}")


def with_loc(els):
    """记载写了行号、没写定位的，由引擎补「第 N 行」（E5 第 2 轮：文字稿没有页码，V4 判据 A2 要定位，
    模型不该编，引擎按行号写，与 V0 的逐行核对同一个行号）。"""
    out = []
    for e in els:
        if any(isinstance(r.get("ln"), int) and not r.get("loc") for r in e.get("recs") or []):
            e = dict(e, recs=[dict(r, loc=f"第 {r['ln'] + 1} 行") if isinstance(r.get("ln"), int) and not r.get("loc") else r for r in e["recs"]])
        out.append(e)
    return out


def base_of(st, extra=()):
    c = st["coords"]
    return dict(schema="nlv-base/0", meta=dict(id="case", title=st.get("title") or "案件", pack=st.get("pack", "general")),
                coordinate=dict(client=st.get("client") or None, audience=[c["受众"]["value"]] if c.get("受众", {}).get("value") else None, stage=c.get("时间", {}).get("value"),
                                goals=[c["目标"]["value"]] if c.get("目标", {}).get("value") else [],
                                thesis=c.get("说什么", {}).get("value"), assumptions=[]),
                materials=[dict(id=m["id"], name=m["name"], kind=m["kind"], lines=m["lines"]) for m in st["materials"]],
                elements=with_loc(list(st["elements"]) + list(extra)),
                inferences=st.get("inferences", {}), links=st.get("links", []),
                **({"focus": st["focus"]} if st.get("focus") else {}),
                **({"style": st["style"]["value"]} if st.get("style") else {}),
                decisions=list(st.get("decisions") or []), changes=trail(st), qc=qc_of(st))


def trail(st):
    """律师在引擎里的每个决定与改动留痕（功能 1-11）：每一问的律师原话（及程序读作什么）、改事项名、同意方案。
    写进底稿的 changes，谁在什么时候定了什么，底稿里查得到，不只在引擎状态里。"""
    out = [dict(t=x.get("t"), kind="律师答", q=q, said=x.get("text"), **({"读作": x["读作"]} if x.get("读作") else {}))
           for q, xs in (st.get("said") or {}).items() for x in xs]
    out += [dict(t=r.get("t"), kind="改事项名", of=r.get("id"), before=r.get("before"), after=r.get("after"))
            for r in st.get("retitles") or []]
    out += [dict(t=None, kind="模型删去", batch=x.get("batch"), of=x.get("id"), why=x.get("why")) for x in st.get("dropped") or []]
    out += [dict(t=None, kind="修错前置", batch=m.get("batch"), of=m.get("path"), rule=m.get("rule"), before=m.get("before"), after=m.get("after"))
            for m in st.get("autofix") or [] if isinstance(m, dict)]
    if st.get("approval"):
        a = st["approval"]
        out.append(dict(t=a.get("t"), kind="同意方案", fp=a.get("fp"), said=a.get("said")))
    return sorted(out, key=lambda x: x.get("t") or "")


def qc_of(st):
    """质检结论进底稿（功能 1-11）：出图台账（每个模块出没出成、为什么）与同一编号核对的结论。"""
    out = [dict(kind="出图", module=x.get("m"), ok=bool(x.get("ok")), note=x.get("note") or "") for x in st.get("ledger") or []]
    if st.get("crosscheck"):
        out.append(dict(kind="同一编号核对", modules=list(st.get("crosscheck_mods") or []), msg=st["crosscheck"]))
    return out


MAT_KINDS = {"陈述": "statement", "书证": "record", "电子数据": "edata", "证言": "testimony"}


def _cell(v):
    import datetime
    if v is None:
        return ""
    if isinstance(v, datetime.datetime):
        return v.strftime("%Y-%m-%d") if (v.hour, v.minute, v.second) == (0, 0, 0) else v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, datetime.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".") if abs(v) < 1e15 else str(v)
    return re.sub(r"\s+", " ", str(v)).strip()


def _serial_date(v):
    import datetime
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 32874 <= v <= 73415 and float(v).is_integer():
        return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(v))).strftime("%Y-%m-%d")
    return _cell(v)


def read_table(f):
    """表格 → 行（V0 复杂材料实测：付款登记表、债权计算表是 Excel，原来不收，表里的金额、日期都进不了图）。
    一行表格成一行，单元格用「｜」隔开，每张工作表前加一行表名；公式取算出的值（文件里存的最后计算结果）。
    合并单元格只在左上格有值，不补写，免得一个数被当成几条记载。"""
    name = os.path.basename(f)
    rows = []
    if f.lower().endswith(".csv"):
        import csv
        raw = open(f, "rb").read()
        for enc in ("utf-8-sig", "gbk"):
            try:
                txt = raw.decode(enc); break
            except UnicodeDecodeError:
                txt = None
        if txt is None:
            raise SystemExit(f"{name}：认不出编码（只认 UTF-8 与 GBK），请另存为 UTF-8 的 .csv 或 .xlsx")
        rows = ["｜".join(_cell(c) for c in r).strip("｜") for r in csv.reader(txt.splitlines())]
    else:
        try:
            import openpyxl
        except ImportError:
            raise SystemExit(f"{name}：读 .xlsx 要装 openpyxl（pip install openpyxl），或在 Excel 里另存为 .csv 再加进来")
        try:
            wb = openpyxl.load_workbook(f, data_only=True, read_only=True)
        except Exception as e:
            raise SystemExit(f"{name}：打不开（{type(e).__name__}），请在 Excel 里另存为 .xlsx 或 .csv 再加进来")
        for ws in wb.worksheets:
            body, datecols = [], set()
            for r in ws.iter_rows(values_only=True):
                # 表头里写着日期、时间的列：没设成日期格式的单元格存的是 Excel 的日期序号（如 43711），按日期读出
                # （V0 复杂材料实测：债权计算表的日期显示成 43711、43812）。表头认法：一行里至少两格是短文字（≤12 字），
                # 其中有写「日期」「时间」的；表的第一行常是标题，所以不按「第一行」认。只认这几列、只认 1990—2100 年的整数序号，金额列不动
                short = [i for i, c in enumerate(r) if isinstance(c, str) and 0 < len(c.strip()) <= 12]
                hit = {i for i in short if re.search(r"日期|时间|年月日", r[i])}
                if len(short) >= 2 and hit:
                    datecols = hit
                    cells = [_cell(c) for c in r]
                else:
                    cells = [_serial_date(c) if i in datecols else _cell(c) for i, c in enumerate(r)]
                while cells and not cells[-1]:
                    cells.pop()
                if any(cells):
                    body.append("｜".join(cells))
            if body:
                rows.append(f"【工作表：{ws.title}】"); rows += body
        wb.close()
    rows = [r for r in rows if r.strip()]
    if not rows:
        raise SystemExit(f"{name}：表里没有内容")
    return rows


def read_lines(f):
    """材料 → 行。文字稿（.txt、.md）按行读；Word（.docx、.doc）与有文字层的 PDF，用时间轴大师的读取器
    （读取规矩只有一份，不另写）：抽出文字、清掉页码与断行，再按段落成行。扫描件、照片没有文字层，说清怎么办。
    行号是后面引语、定位、逐行核对的依据，读法定下后同一份材料每次读出的行一样。"""
    ext = os.path.splitext(f)[1].lower()
    if ext in (".xlsx", ".xlsm", ".csv"):
        return read_table(f)
    if ext not in (".txt", ".md", ".docx", ".doc", ".pdf"):
        raise SystemExit(f"{os.path.basename(f)}：只收文字稿（.txt、.md）、Word（.docx、.doc）、表格（.xlsx、.csv）与有文字层的 PDF。"
                         "图片、扫描件请先逐页读成文字稿（.txt），作为识读稿加进来；旧版 .xls 请另存为 .xlsx")
    v2 = os.path.normpath(os.path.join(SKILLS, "mqc-timeline-master", "scripts"))
    if v2 not in sys.path:
        sys.path.insert(0, v2)
    try:
        import read_source as RS
    except ImportError:
        RS = None
    if ext in (".txt", ".md"):
        # 文字稿只认编码（UTF-8，或中文 Windows 记事本默认的 GBK），不清页码、不并行：律师给的行就是行
        if RS is not None:
            try:
                raw, _ = RS.read_plain(f)
            except ValueError as e:
                raise SystemExit(f"{os.path.basename(f)}：{e}")
        else:
            try:
                raw = open(f, encoding="utf-8-sig").read()
            except UnicodeDecodeError:
                raise SystemExit(f"{os.path.basename(f)}：不是 UTF-8 编码。请用记事本「另存为」选 UTF-8 后再加")
        return [l.rstrip() for l in raw.splitlines() if l.strip()]
    if RS is None:
        raise SystemExit("读 Word、PDF 要用时间轴大师的读取器，同一插件里没找到它。请先把材料存成 .txt 再加")
    try:
        text, _ = RS.normalise(RS._read_raw(f))
    except Exception as e:                         # 扫描件（没有文字层）、加密、损坏
        why = str(e).splitlines()[0] if str(e) else type(e).__name__
        raise SystemExit(f"{os.path.basename(f)} 读不出文字（{why}）。扫描件、照片请先逐页读成文字稿（.txt），作为识读稿加进来")
    return [l.strip() for l in text.splitlines() if l.strip()]


def do_add(case, files):
    st = load(case)
    if "--as" not in files:
        raise SystemExit("请律师说明这几份材料是什么：陈述（起诉状、答辩状、委托人陈述）、书证、电子数据、证言。"
                         "然后跑：nlv.py add 案件目录 文件…… --as 书证")
    k = files.index("--as"); kind_cn = files[k + 1] if k + 1 < len(files) else ""
    files = files[:k] + files[k + 2:]
    by = "律师"
    if "--by" in files:
        j = files.index("--by"); by = files[j + 1] if j + 1 < len(files) else ""
        files = files[:j] + files[j + 2:]
        if by not in ("律师", "模型"):
            raise SystemExit("--by 只能是 律师 或 模型")
    if any(w in kind_cn for w in LEAVE_IT):
        raise SystemExit("律师让模型定材料类型：请按文件内容提一个类型（陈述、书证、电子数据、证言），"
                         "跑 nlv.py add 案件目录 文件…… --as 书证 --by 模型。程序会标「模型建议、待律师确认」，出图前在方案里请律师一并确认")
    if kind_cn not in MAT_KINDS:
        raise SystemExit(f"--as 只能是：{'、'.join(MAT_KINDS)}")
    seen = {hashlib.sha256("\n".join(m["lines"]).encode()).hexdigest(): m for m in st["materials"]}
    for f in files:
        if not os.path.isfile(f):
            raise SystemExit(f"找不到文件：{f}")
        lines = read_lines(f)
        h = hashlib.sha256("\n".join(lines).encode()).hexdigest()
        if h in seen:
            # 同一份材料不收两次（E5 缺陷 4）：按内容比，文件名不同也算重复
            raise SystemExit(f"{os.path.basename(f)} 与已加的 {seen[h]['id']}《{seen[h]['name']}》内容相同，不重复收。本次一份都没加")
        if not lines:
            raise SystemExit(f"{os.path.basename(f)} 是空的")
        mid = f"L-{len(st['materials']) + 1:02d}"
        st["materials"].append(dict(id=mid, name=os.path.splitext(os.path.basename(f))[0], kind=MAT_KINDS[kind_cn], lines=lines,
                                    kind_by=("律师" if by == "律师" else "模型建议、待律师确认")))
        seen[h] = st["materials"][-1]
        st.setdefault("mname", {})[mid] = st["materials"][-1]["name"]
    save(case, st); meter(case, "add", n=len(files))
    return st


def do_submit(case, path):
    st = load(case)
    if st["stage"] != 2:
        meter(case, "submit", stage=st["stage"], ok=False, why="不在进料环节")
        raise SystemExit(f"现在是{STAGES[st['stage']]}，没有要交回的东西。先跑 nlv.py next")
    b = next_batch(st)
    if b is None or st.get("blocked"):
        raise SystemExit("这一环节没有待交的批次；先跑 nlv.py next")
    try:
        got = json.load(open(path, encoding="utf-8"))
        els = got.get("elements", [])
        add = got.get("add_recs", {})        # 前面批次已有的那件事，在这一批里又有记载：只补记载，不另立一条
        infs = got.get("inferences", {})     # 推定日期的依据
        lks = got.get("links", [])           # 事与事之间的先后、因果（如「催告 → 起诉」）
        assert isinstance(els, list) and isinstance(add, dict) and isinstance(infs, dict) and isinstance(lks, list)
    except Exception as ex:
        return reject(case, st, b, [dict(path="（整份）", msg=f"不是要求的格式：{type(ex).__name__}", fix='写成 {"elements": [...]} 的 JSON')], path)
    # 修错前置（2-2）：只差空白、全半角的引语，日期写法，补行号、定位——修了留痕，不计退回
    import autofix
    tmp = base_of(st, els); fixed, flog = autofix.fix(tmp)
    if flog:
        n0_ = len(st["elements"]); els = fixed["elements"][n0_:]
        st.setdefault("autofix", []).extend(dict(batch=b["key"], **x) for x in flog if int(re.match(r"elements\[(\d+)\]", x["path"]).group(1)) >= n0_)
    problems = []
    # 不许以删代改（精修 12-07：「拟议」被退回后，被测模型把四件事整条删掉再交，底稿就少了四件事，是「说少」）。
    # 上次被退回的那份里有的事，这次不见了的，要么照退回意见改了交回，要么写进 dropped 说明为什么不算一件事
    gone = [i for i in (st.get("rejected_ids") or {}).get(b["key"], []) if i not in {e.get("id") for e in els}
            and i not in (got.get("dropped") or {}) and i not in {e["id"] for e in st["elements"]}]
    if gone:
        problems.append(dict(path="elements", msg=f"上次退回的那份里有 {'、'.join(gone)}，这次不见了。退回是要改，不是删",
                             fix='照退回意见改了交回；确实不该算一件事的，写进 "dropped": {"编号": "为什么不算"}'))
    elif got.get("dropped"):
        st.setdefault("dropped", []).extend(dict(batch=b["key"], id=k, why=v) for k, v in got["dropped"].items())
    # 疑似几件事并成一件（精修第 2 轮 12-07）：同一份材料里两行各有到日的日期和金额，日期、金额都不同——
    # 多半是几笔付款、付款与开票被并成一件（借贷案「两次还款」、0025「三笔付款」「付款与开票」）；当天全部底稿离线查过：4 处全是，误报 0
    for i, e in enumerate(els):
        if e.get("type") != "事实":
            continue
        rs = [r for r in e.get("recs") or [] if r.get("p") == "day" and r.get("s") and isinstance(r.get("amt"), (int, float))]
        two = next(((a_, b_) for x_, a_ in enumerate(rs) for b_ in rs[x_ + 1:] if a_.get("d") == b_.get("d") and a_.get("ln") != b_.get("ln")
                    and a_["s"] != b_["s"] and a_["amt"] != b_["amt"]), None)
        if two:
            problems.append(dict(path=f"elements[{i}].recs", rule="疑似几件事",
                                 msg=f"{e.get('id')} 在 {two[0]['d']} 里有两条记载，日期（{two[0]['s']}、{two[1]['s']}）和金额（{two[0]['amt']:g}、{two[1]['amt']:g}）都不同，像是几件事并成了一件",
                                 fix="拆成几件事，各记各的日期与金额；同一件事的不同说法（如借条写 3 月 1 日、回单写 3 月 3 日）才放进一件"))
    # 只许引这一批给的几行（R0 A1：不读别的材料）
    for i, e in enumerate(els):
        for j, r in enumerate(e.get("recs") or []):
            if r.get("d") != b["d"] or not isinstance(r.get("ln"), int) or not (b["a"] <= r["ln"] <= b["b"]):
                problems.append(dict(path=f"elements[{i}].recs[{j}]", msg=f"引了 {r.get('d')} 第 {r.get('ln')} 行，不在这一批（{b['d']} 第 {b['a']}—{b['b']} 行）",
                                     fix="只引这一批给的行，并写 ln"))
    known = {e["id"]: k for k, e in enumerate(st["elements"])}
    for eid, recs in add.items():
        if eid not in known:
            problems.append(dict(path=f"add_recs.{eid}", msg=f"{eid} 不是前面批次已有的元素", fix="新的事放进 elements；补记载只对已有编号"))
            continue
        for j, r in enumerate(recs):
            if r.get("d") != b["d"] or not isinstance(r.get("ln"), int) or not (b["a"] <= r["ln"] <= b["b"]):
                problems.append(dict(path=f"add_recs.{eid}[{j}]", msg=f"引了 {r.get('d')} 第 {r.get('ln')} 行，不在这一批", fix="只引这一批给的行，并写 ln"))
    merged = json.loads(json.dumps(st["elements"]))
    for eid, recs in add.items():
        if eid in known:
            merged[known[eid]].setdefault("recs", []).extend(recs)
    for k_, v_ in infs.items():
        if k_ in st["inferences"] and st["inferences"][k_] != v_:
            problems.append(dict(path=f"inferences.{k_}", msg=f"推定依据 {k_} 前面批次已定义过，内容不同", fix="换一个代号，或沿用前面的"))
    if add:   # 补进已有元素的记载也先修错前置（只修本批补的那几条）
        fm, flog2 = autofix.fix(dict(base_of(st), elements=merged))
        for x in flog2:
            k_ = int(re.match(r"elements\[(\d+)\]", x["path"]).group(1))
            if merged[k_]["id"] in add:
                st.setdefault("autofix", []).append(dict(batch=b["key"], **x))
        merged = [fm["elements"][k_] if merged[k_]["id"] in add else merged[k_] for k_ in range(len(merged))]
    st2 = dict(st, elements=merged, inferences={**st["inferences"], **infs}, links=st["links"] + lks)
    import core
    errs, _ = core.check(base_of(st2, els))
    before = {(x["path"], x["msg"]) for x in core.check(base_of(st))[0]}
    n0 = len(st["elements"])
    for x in errs:
        m = re.match(r"elements\[(\d+)\]", x["path"])
        if m and int(m.group(1)) >= n0:
            x = dict(x, path=re.sub(r"elements\[(\d+)\]", lambda g: f"elements[{int(g.group(1)) - n0}]", x["path"], count=1))
            problems.append(x)
        elif m and st["elements"][int(m.group(1))]["id"] in add and (x["path"], x["msg"]) not in before:
            problems.append(dict(x, path=f"add_recs.{st['elements'][int(m.group(1))]['id']}"))
        elif (x["path"], x["msg"]) not in before and not m:
            # 加了这一批才出现、又不落在这一批元素上的（如编号与前批重复、链接指向不存在的元素），算这一批的
            problems.append(x)
    # 引擎自己拼的底稿若本来就有错，是引擎的毛病，不算模型的、不计退回次数
    eng = [x for x in core.check(base_of(st))[0]]
    if eng:
        raise SystemExit("引擎内部错误（不是模型的问题，不计退回）：" + "；".join(f"{x['path']} {x['msg']}" for x in eng[:3]))
    if problems:
        return reject(case, st, b, problems, path, ids=[e.get("id") for e in els if e.get("id")])
    # 补的记载如果引错，报在已有元素的位置上：落在 add_recs 涉及的元素上的错，也算这一批的
    st["elements"] = merged; st["inferences"] = st2["inferences"]; st["links"] = st2["links"]
    st["elements"].extend(els); st["done"].append(b["key"]); st["retry"].pop(b["key"], None)
    save(case, st); meter(case, "submit", stage=2, batch=b["key"], ok=True, n=len(els))
    return st, []


def keep_rejected(case, b, n, path, problems):
    """退回留档（12-07）：被退回的那份原样存进 .nlv/退回/，连同每条问题的路径、规则与说法。
    原来模型改了草稿就把被退回的那份覆盖掉，事后无从统计哪类错多、修错前置该补哪条；这份数据只在本机，不外传。"""
    d = os.path.join(_dir(case), "退回"); os.makedirs(d, exist_ok=True)
    stem = f"{b['key'].replace(':', '_')}-第{n}次"
    try:
        shutil.copyfile(path, os.path.join(d, stem + ".json"))
    except OSError:
        pass
    json.dump([dict(path=x.get("path"), rule=x.get("rule"), msg=x.get("msg")) for x in problems],
              open(os.path.join(d, stem + "-问题.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def reject(case, st, b, problems, path=None, ids=None):
    n = st["retry"].get(b["key"], 0) + 1
    st["retry"][b["key"]] = n
    if ids:      # 记下被退回那份里有哪些事，下一次交回时核对有没有被删（不许以删代改）
        st.setdefault("rejected_ids", {})[b["key"]] = sorted(set(st.get("rejected_ids", {}).get(b["key"], [])) | set(ids))
    if path:
        keep_rejected(case, b, n, path, problems)
    if n >= MAX_RETRY:
        st["blocked"] = (f"第 {b['key']} 批连续退回 {n} 次，引擎停下，不再让模型重试（R0：同一步报错 12 次）。"
                         f"最近一次的问题：{problems[0]['path']} {problems[0]['msg']}")
    save(case, st); meter(case, "submit", stage=2, batch=b["key"], ok=False, n_problems=len(problems), retry=n)
    return st, problems


# ---------- 环节③ ----------

def text_of(st, eid):
    e = next(x for x in st["elements"] if x["id"] == eid)
    return (e.get("title") or e.get("text") or e.get("label") or e.get("name") or "")[:30]


ROLE_WORDS = ["原告", "被告", "第三人", "上诉人", "被上诉人", "申请人", "被申请人", "出借人", "借款人", "保证人", "发包人", "承包人",
              "买受人", "出卖人", "出租人", "承租人"]


def resolve_client(st):
    """律师说的代理方 → 主体编号。名称或身份词对上、且只对上同一方的，才算；对不上、对上几方的再问，不猜。
    律师说「你看着办」的，记成未说明（规范第三十条没有代理方的兜底），有利不利就不判。返回 (编号列表 | None, 再问的话)。"""
    xs = st["said"].get("P") or []
    if not xs:
        return None, "还不知道您代理哪一方。"
    text = xs[-1]["text"]
    if len(text) <= 8 and any(w in text for w in LEAVE_IT):
        return [], None
    subs = [e for e in st["elements"] if e.get("type") == "主体"]
    nums = [int(n) for n in re.findall(r"\d+", text) if 1 <= int(n) <= len(subs)]
    if nums and re.fullmatch(r"[\d\s、，,和与及第个号]+", text):
        return [subs[n - 1]["id"] for n in dict.fromkeys(nums)], None
    hit = [e["id"] for e in subs if re.sub(r"（.*", "", e["name"]) and re.sub(r"（.*", "", e["name"]) in text]
    if not hit:
        roles = [w for w in ROLE_WORDS if w in text]
        hit = [e["id"] for e in subs if roles and any(w in e["name"] for w in roles) and not any(("被" + w) in e["name"] for w in roles if not w.startswith("被"))]
    if hit:
        return hit, None
    return None, f"「{text}」对不上底稿里的哪一方。"


def focus_candidates(st):
    """可以作重点的：要上图的事实与法律关系（编号、名称）。"""
    out = []
    for e in st["elements"]:
        if e.get("type") in ("事实", "法律关系"):
            out.append((e["id"], (e.get("title") or e.get("text") or e.get("label") or "")[:24]))
    return out[:30]


def parse_focus(st, text):
    """律师的话 → 重点编号。序号、编号、事项名都认；认不出、多于两处就再问，不猜。返回 (编号列表 | None, 再问的话)。"""
    if any(w in text for w in ["不用", "没有", "不标", "不指定", "不要"]) or (len(text) <= 8 and any(w in text for w in LEAVE_IT)):
        return [], None
    cands = focus_candidates(st)
    picked = [i for i, t in cands if re.search(rf"(?<![A-Z0-9]){i}(?![0-9])", text)]
    rest = text
    for i, _ in cands:
        rest = rest.replace(i, " ")                 # 编号里的数字不当序号
    for n in re.findall(r"\d+", rest):
        k = int(n)
        if 1 <= k <= len(cands):
            picked.append(cands[k - 1][0])
    if not picked:
        picked = [i for i, t in cands if t and (t in text or text.strip("重点改成标出：:，。 ") in t)]
    picked = list(dict.fromkeys(picked))
    if not picked:
        return None, f"「{text}」对不上哪一件事，请说序号"
    if len(picked) > 2:
        return None, f"重点至多两处（第五十七条），您说的对上了 {len(picked)} 处，请减到两处"
    return picked, None


def conflicts(st):
    """记载不一：同一件事几条按日记载的日期不同（与 project.py 的判法一致），或几条记载的金额不同（与 core 3d2 一致）。"""
    import core
    out = []
    for e in st["elements"]:
        if e.get("type") != "事实":
            continue
        opts = [(i, r) for i, r in enumerate(e.get("recs") or []) if r.get("p") == "day" and r.get("s")]
        am = [(i, r) for i, r in enumerate(e.get("recs") or []) if isinstance(r.get("amt"), (int, float))]
        dd, da = len({r["s"] for _, r in opts}) > 1, core.amount_view(e.get("recs"))[0] == "不一"   # 分项、合计不算不一（与 core 3d2 同一函数）
        if dd and da:
            # 日期、金额都不一：一并列出（E5 第 4 轮：原来先问日期就不问金额，借条 50 万与回单 48 万律师始终没被问到）。
            # 律师选的是哪一条记载，日期与金额随之一起定；「先不定」则两样都不替律师选
            ix = sorted({i for i, _ in opts} | {i for i, _ in am})
            out.append((e["id"], [(i, (e.get("recs") or [])[i]) for i in ix]))
        elif dd:
            out.append((e["id"], opts))
        elif da:
            out.append((e["id"], am))
    return out


CIRC = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"


def mark(n):
    """记载的序号：二十条以内用圈码，再多用（21）这样的写法（E5 第 6 轮：日期、金额一并列出后一件事超过 8 条，原来只备了 8 个圈码，崩了）。"""
    return CIRC[n] if n < len(CIRC) else f"（{n + 1}）"


def conflict_text(st, f, opts):
    """把几条记载列给律师。日期不同说日期，金额不同说金额；几条引的是同一句话的，提示可能是期间起止或期限，不是记载不一
    （E5 第 2 轮：借期起止日、催款期限被当成两条日期记载）。"""
    dates = len({r.get("s") for _, r in opts if r.get("p") == "day"}) > 1
    amts = len({r["amt"] for _, r in opts if isinstance(r.get("amt"), (int, float))}) > 1
    what = "日期和金额" if dates and amts else ("日期" if dates else "金额")
    _d = lambda r: (r.get("raw") or r.get("s")) if r.get("p") == "day" and r.get("s") else "未写日期"
    _a = lambda r: f"{r['amt']:g}" if isinstance(r.get("amt"), (int, float)) else "未写金额"
    val = (lambda r: f"{_d(r)}，{_a(r)}") if dates and amts else (_d if dates else _a)
    lst = "；".join(f"{mark(n)} {st['mname'][r['d']]}：{val(r)}" for n, (i, r) in enumerate(opts))
    same = len({(r["d"], r.get("ln"), r.get("q")) for _, r in opts}) == 1
    hint = "（这几条引的是同一份材料的同一句，可能是一个期间的起止或一个期限，不是记载不一；请您看一眼）" if same else ""
    return f"{f}「{text_of(st, f)}」的{what}记载不一：{lst}。以哪一条为准？{hint}也可以说「先不定」，这件事就先不上{('时间轴和算数的图' if dates and amts else ('时间轴' if dates else '算数的图'))}（第四十八条，不替您选）。"


LIMITS = {"紧": {"时间轴": 10, "主体": 7, "关系": 9}, "最紧": {"时间轴": 6, "主体": 5, "关系": 6},
          "中": {"时间轴": 12, "主体": 9, "关系": 12}, "宽": {"时间轴": None, "主体": 9, "关系": 12}}   # 附件四


def dry_project(st):
    """先按底稿试投影一次（project.py，与出图同一份代码），方案里的张数、上图的、没上图的及理由都取自它，
    律师看到的方案就是将要画的（第四十八条取舍留痕）。"""
    import subprocess, tempfile
    d = tempfile.mkdtemp(); bp = os.path.join(d, "base.json")
    B = base_of(st); B["decisions"] = st.get("decisions", [])
    json.dump(B, open(bp, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, os.path.join(V0, "project.py"), bp, d], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        return None, None
    # 其余模块（3-2）：同一份底稿再投 V8、V1、V6，方案里的张数与取舍也取自它
    subprocess.run([sys.executable, os.path.join(V0, "project_more.py"), bp, d, "V8", "V1", "V6"], capture_output=True, text=True, encoding="utf-8")
    ids = json.load(open(os.path.join(d, "ids.json"), encoding="utf-8"))
    omit = json.load(open(os.path.join(d, "取舍清单.json"), encoding="utf-8"))
    return ids, omit


def plan(st):
    """方案（第一百零一条）。图种怎么选是 Claude 的推演，待规范的「坐标到图」写定后替换。"""
    import core
    c = st["coords"]
    aud = c["受众"]["value"]; att = T.AUDIENCE_LEVELS.get(aud, ("", "", "中"))[2]; lim = LIMITS[att]
    ids, omit = dry_project(st)
    ids = ids or {}
    subs = [e["id"] for e in st["elements"] if e.get("type") == "主体"]
    rels = [e["id"] for e in st["elements"] if e.get("type") == "法律关系"]
    charts = []
    n2 = len(ids.get("V2", {}))
    if n2 >= 2:
        over = lim["时间轴"] is not None and n2 > lim["时间轴"]
        charts.append(dict(m="V2", name="时间轴", n=f"{n2} 件事", note=(f"超出附件四上限（{att}档 ≤{lim['时间轴']}），出图后请您定拆图或取舍" if over else "")))
    if len(rels) >= 2:
        over = len(subs) > lim["主体"] or len(rels) > lim["关系"]
        charts.append(dict(m="V3", name="法律关系图", n=f"{len(subs)} 个主体、{len(rels)} 条关系",
                           note=(f"超出附件四上限（{att}档 主体 ≤{lim['主体']}、关系 ≤{lim['关系']}）" if over else "")))
    charts.append(dict(m="V4", name="大事记简表", n=f"{len(ids.get('V4', {}))} 件事", note=""))
    if "V6" in ids:
        charts.append(dict(m="V6", name="本金去向图", n=f"{len([k for k in ids['V6'] if k not in ('start', 'end')])} 笔还款", note="图上的数由程序算出"))
    if set(st["coords"]["受众"]["value"] and [st["coords"]["受众"]["value"]]) <= {"团队内部", "自己"} and "V8" in ids:
        charts.append(dict(m="V8", name="案件看板", n=f"{len(ids['V8'])} 件事", note="探索式，只给团队内部、自己（第三十四条）"))
    alt = [dict(m="V1", name="法律关系图（Graphviz 画法）", why="与 V3 是同一组关系；V3 按规范排法并有交叉、绕远判据，默认用 V3。要比较两种画法可以说「也出 V1」")] \
        if "V3" in {x["m"] for x in charts} and "V1" in ids else []
    # 律师点名也出的落选画法（功能 3-9）：移进要出的图，不再列为候选
    for a in [a for a in alt if a["m"] in (st.get("extra") or [])]:
        charts.append(dict(m=a["m"], name=a["name"], n="同一组关系", note="律师点名也出，供与默认画法比较"))
        alt.remove(a)
    focus = "、".join(f"{i} {dict(focus_candidates(st)).get(i, '')}" for i in st.get("focus") or []) or None
    want = {x["m"] for x in charts}
    body = dict(coords={k: c[k]["value"] for k in ("受众", "时间", "说什么") if k in c}, target=c.get("目标", {}).get("value"),
                notices=[w["msg"] for w in core.check(base_of(st))[1] if w["rule"] == "疑似同一笔"],
                charts=charts, alternatives=alt, omit=[o for o in (omit or []) if o["module"] in want],
                decisions=[dict(of=d["of"], pick=d["pick"]) for d in st.get("decisions", [])], focus=focus,
                style=(st.get("style") or {}).get("value"),
                kinds_to_confirm=[dict(d=m["id"], name=m["name"], kind=m["kind"]) for m in st["materials"] if m.get("kind_by", "律师") != "律师"],
                base=hashlib.sha256(json.dumps(st["elements"], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12])
    body["redlines"] = redlines_of(aud, want)
    body["fp"] = hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return body


def redlines_of(aud, want):
    """红线清单（附件一、第九十六条、第一百零一条第三项）：哪几条程序查、哪几条请律师判断、哪几条本次不涉及。
    同意方案即视为律师对「请您判断」各条作了确认；程序查的，出图后结果记进台账。"""
    machine = ["1 照录逐行核对原文、信息不穿越（材料取得时点不晚于截止日）", "11 图上的数由程序算出、记载不一的不替您选",
               "12 约定、推定、假设、诉请不上时间轴当作已发生", "10 放不下不截断（各模块自检）"]
    if aud in DESENS:
        machine.append("6 脱敏：主体换成代称，出图后查产物里有没有原名、案号、证件号、手机号")
    human = ["2 不违背法律工作者的身份", "3 不低俗", "4 不虚假陈述、不刻意误导（对方不知道的不利事实可以不提，但不作相反陈述）",
             "4 说明图标明性质：时间轴、关系图下已标「说明图，不是证据」；其余的图交付时请在图注写明（第六十条）"]
    if aud in ("审判人员", "办案人员", "对手"):
        human.append("5 对抗程序中不作不利自认（调解、和解所用的图另说）")
    if aud in ("审判人员", "办案人员", "客户"):
        human.append("7 不利的法律依据不回避")
    if aud == "社会大众":
        human.append("8 公开评论遵守执业规范对案件评论的限制")
    if aud in DESENS:
        human.append("6 简称、地址、职务、照片里的字已脱敏")
    na = "9、13、14、15 本次不出示意图、位置图、证据图像，不涉及" if not ({"V1"} & set(want)) else \
         "13 本次不在证据图像上标注；9、14、15 若 V1 重画的是示意图，请标明性质与视角"
    return dict(machine=machine, human=human, na=na)


def plan_text(pl):
    c = pl["coords"]
    out = [f"方案（编号 {pl['fp']}）", f"  坐标：给{c.get('受众')}看，{c.get('时间')}；目标 {pl['target'] or '待定'}",
           f"  想让看图的人记住：{c.get('说什么') or '（待起草）'}", "  出这几张图〔图种由坐标与底稿推出，Claude 推演〕："]
    for x in pl["charts"]:
        out.append(f"    {x['m']} {x['name']}（{x['n']}）" + (f"　{x['note']}" if x["note"] else ""))
    for n in pl.get("notices") or []:
        out.append(f"  请您留意：{n}")
    for a in pl.get("alternatives") or []:
        out.append(f"  落选的候选画法：{a['m']} {a['name']}——{a['why']}（第一百零一条第二项）")
    out.append(f"  重点：{pl['focus'] or '不标'}")
    if pl.get("style"):
        out.append(f"  风格：{pl['style']}")
    if pl.get("kinds_to_confirm"):
        cn = {v: k for k, v in MAT_KINDS.items()}
        out.append("  材料类型是模型建议的，请您一并确认（同意方案即视为确认；要改请说哪份改成什么）：")
        for m in pl["kinds_to_confirm"]:
            out.append(f"    {m['d']}《{m['name']}》：{cn.get(m['kind'], m['kind'])}")
    rl = pl.get("redlines")
    if rl:
        out.append("  红线（附件一；红线不过不交付，第九十六条）：")
        out.append("    程序查：" + "；".join(rl["machine"]))
        out.append("    请您判断（同意方案即视为您已确认）：" + "；".join(rl["human"]))
        out.append("    " + rl["na"])
    if pl["omit"]:
        # 按理由归并：同一理由的编号列在一行（V0 终验：0025 一案 125 条逐条列，被测模型转给律师时自行缩成一句，律师是看着缩略稿同意的）
        out.append(f"  没上图的（取舍清单，共 {len(pl['omit'])} 条，第四十八条；逐条见案件目录 .nlv/out/取舍清单.json）：")
        groups = {}
        for o in pl["omit"]:
            why = re.sub(r"「[^」]*」", "", re.sub(r"[A-Z]*F\d+|\d{4}-\d{2}-\d{2}", "…", o["why"]))
            groups.setdefault((o["module"], why), []).append(o["id"])
        for (mod, why), ids in groups.items():
            out.append(f"    {mod} {('、'.join(ids[:12]) + (f' 等 {len(ids)} 条' if len(ids) > 12 else ''))}：{why}")
    return "\n".join(out)


def ledger_text(st):
    out = ["已出图（台账由引擎记）："]
    for x in st["ledger"]:
        out.append(f"  {x['m']} {x['name']}：{'已出' if x['ok'] else '没出成'}　{x['files']}" + (f"　{x['note']}" if x.get("note") else ""))
    if st.get("crosscheck"):
        out.append("  同一编号核对：" + st["crosscheck"])
    return "\n".join(out)


def v4_title_faults(st):
    """V4 拒绝出表、且原因是事项名的（C 类判据：定性词、书名号、动词……），列出 (事实编号, 原因)；其余原因不在此修。"""
    led = {x["m"]: x for x in st.get("ledger", [])}
    v4 = led.get("V4")
    if not v4 or v4.get("ok"):
        return []
    return re.findall(r"FAIL C\d+\s+([A-Z]*F\d+)\s+([^\n]+)", st.get("v4_report", ""))


def do_retitle(case, fid, title):
    """环节⑤依法修改（原型）：模型改事项名；只改概括类文字 title，照录的引语不动；留痕后重出图。"""
    st = load(case)
    if st["stage"] != 4:
        raise SystemExit("现在不在出图之后，不改事项名")
    e = next((x for x in st["elements"] if x["id"] == fid), None)
    if e is None or e.get("type") != "事实":
        raise SystemExit(f"{fid} 不是已有的事实")
    if not title.strip() or len(title) > 24:
        raise SystemExit("事项名不能空，不超过 24 个字")
    st.setdefault("retitles", []).append(dict(t=now(), id=fid, before=e.get("title"), after=title))
    e["title"] = title
    st["fix_pending"] = True
    save(case, st); meter(case, "retitle", id=fid)
    return st


def render(case, st):
    """环节④：投影、出图、记账。全由程序调用，模型不碰。"""
    import subprocess
    SK = SKILLS
    out = os.path.join(_dir(case), "out"); os.makedirs(out, exist_ok=True)
    bp = os.path.join(_dir(case), "base.json")
    B = base_of(st); B["decisions"] = st.get("decisions", [])
    dmap = None
    if (st["coords"].get("受众") or {}).get("value") in DESENS:
        import desens
        B, dmap = desens.apply(B)                       # 出图用脱敏后的底稿；全真的底稿另存，不进 out
        st["desens_n"] = len(set(dmap.values()))
    json.dump(B, open(bp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    def sh(cmd, cwd=None):
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    rc, o = sh([sys.executable, os.path.join(V0, "project.py"), bp, out])
    pl = plan(st); want = {x["m"]: x for x in pl["charts"]}
    led = []
    if rc != 0:
        led.append(dict(m="投影", name="底稿投影", ok=False, files="", note=o.strip()[-200:]))
    else:
        if "V2" in want:
            r2, o2 = sh([sys.executable, f"{SK}/mqc-timeline-master/scripts/render_figure.py", f"{out}/v2-map.json", f"{out}/v2.svg"])
            led.append(dict(m="V2", name="时间轴", ok=r2 == 0, files="v2.svg", note=want["V2"]["note"] or ("" if r2 == 0 else o2.strip()[-150:])))
        if "V3" in want:
            r3, o3 = sh([sys.executable, f"{SK}/mqc-legal-relation-master/scripts/make.py", f"{out}/v3-relations.json", "--out", f"{out}/v3", "--choice", f"{out}/v3-choice.json"])
            fails = re.findall(r"FAIL\s+(G\d+)", o3)
            led.append(dict(m="V3", name="法律关系图", ok=r3 == 0, files="v3/",
                            note=(want["V3"]["note"] + ("；判据未过：" + "、".join(fails) if fails else "")).strip("；")))
        r4, o4 = sh([sys.executable, f"{SK}/mqc-chronicle-master/scripts/pipeline.py", "v4-casefile.json", "v4-sources.json", "v4"], cwd=out)
        _f4 = list(dict.fromkeys(re.findall(r"FAIL\s+([A-Z]+\d+)\s+([^\n]+)", o4)))
        led.append(dict(m="V4", name="大事记简表", ok=r4 == 0, files="v4/", note="" if r4 == 0 else
                        (("自检未过：" + "；".join(f"{k} {v.strip()}" for k, v in _f4[:4])) if _f4 else o4.strip()[-150:])))
        st["v4_report"] = "" if r4 == 0 else o4
        if "V6" in want or "V8" in want or "V1" in want:
            sh([sys.executable, os.path.join(V0, "project_more.py"), bp, out, *[m for m in ("V6", "V8", "V1") if m in want]])
        if "V1" in want:
            r1, o1 = sh([sys.executable, "scripts/render.py", f"{out}/v1-relationship.json", f"{out}/v1"], cwd=f"{SK}/mqc-litigation-visual-redraw")
            led.append(dict(m="V1", name="法律关系图（Graphviz 画法）", ok=r1 == 0 and os.path.isfile(f"{out}/v1.svg"), files="v1.svg",
                            note=want["V1"]["note"] if r1 == 0 else o1.strip()[-150:]))
        if "V6" in want:
            st6 = (st.get("style") or {}).get("value")
            r6, o6 = sh([sys.executable, "scripts/make.py", f"{out}/v6-waterfall.json", "-o", f"{out}/v6",
                         *(["--style", st6] if st6 in ("奇川风", "歸藏风") else [])], cwd=f"{SK}/mqc-legal-chart-master")
            led.append(dict(m="V6", name="本金去向图", ok=r6 == 0, files="v6.svg", note="" if r6 == 0 else o6.strip()[-150:]))
        if "V8" in want:
            r8, o8 = sh([sys.executable, f"{SK}/mqc-fact-chronology-master/scripts/build_page.py", f"{out}/v8-base.json", "-o", f"{out}/v8.html"])
            led.append(dict(m="V8", name="案件看板", ok=r8 == 0, files="v8.html", note="" if r8 == 0 else o8.strip()[-150:]))
        okm = {x["m"] for x in led if x["ok"]}
        tr = [f for f in os.listdir(f"{out}/v3") if f.endswith("-trace.json")] if os.path.isdir(f"{out}/v3") else []
        args = [sys.executable, os.path.join(V0, "crosscheck.py"), bp, out,
                f"{out}/v2.svg" if "V2" in okm else "-",
                f"{out}/v3/{tr[0]}" if "V3" in okm and tr else "-",
                f"{out}/v4" if "V4" in okm else "-"]
        rc5, o5 = sh(args)
        lost = re.findall(r"回不去 (\S+)；漏出 (\S+)", o5)
        skipped = re.findall(r"^(V\d)：没出成，不核", o5, re.M)
        covered = re.findall(r"^(V\d)(?: 母表| Word| 简表)?：投影", o5, re.M)
        if "V6" in want or "V8" in want or "V1" in want:
            rc6, o6 = sh([sys.executable, os.path.join(V0, "crosscheck_more.py"), bp, out])
            covered += re.findall(r"^(V\d)：投影", o6, re.M)
            l6 = re.findall(r"回不去 (\S+)；漏出 (\S+)", o6)
            if rc6 != 0 or any(a != "无" or b != "无" for a, b in l6):
                rc5 = 1; o5 += "\n" + (o6.strip().splitlines() or ["其余模块核对未通过"])[-1]
        st["crosscheck_mods"] = sorted(set(covered))
        if rc5 == 0 and lost and all(a == "无" and b == "无" for a, b in lost):
            st["crosscheck"] = "全部回到底稿编号、无漏出" if not skipped else \
                f"已出的图全部回到底稿编号、无漏出；没出成的不核：{'、'.join(skipped)}"
        elif rc5 == 0 and not lost:
            st["crosscheck"] = "没有出成的图，未核"
        else:
            st["crosscheck"] = "未通过：" + ((o5.strip().splitlines() or ["（无输出）"])[-1])[:200]
    if dmap is not None:
        import desens
        hits = desens.scan(out, dmap)
        led.append(dict(m="脱敏", name="脱敏核对（红线 6）", ok=not hits, files="",
                        note=(f"产物里还有 {len(hits)} 处原名或号码：" + "；".join(f"{f}「{k}」" for f, k in hits[:5]) + "。不交付，请先处理")
                             if hits else f"{st.get('desens_n', 0)} 个主体已换成代称，产物里查不到原名、案号、证件号、手机号；简称、地址、照片里的字请您过目"))
    st["ledger"] = led
    # 出图与核对之后再写一次底稿，把这一次的台账与核对结论记进 qc（功能 1-11）
    json.dump(base_of(st), open(bp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    save(case, st); meter(case, "render", charts=[x["m"] for x in led], ok=all(x["ok"] for x in led))
    return st


_CASE = None


def coverage_text(st):
    """覆盖视图（功能 4-10）：原文里没有被任何引语用到的行，留给律师扫读，防漏抽。
    精修第 2 轮（12-07）：原来只列前 12 行、每行截 40 字，其余写「……」；被测模型转给律师时还会再缩，几轮里有的只转了一句
    「扫读完了吗」，一行都没给律师看（0025：259 行；9 万字判决：60 行）。现在没引用的行全文写进案件目录的一个文件，
    问话里只给行数、各材料各几行和文件位置，短到模型不必缩。"""
    used = {(r["d"], r["ln"]) for e in st["elements"] for r in e.get("recs") or [] if isinstance(r.get("ln"), int)}
    tot = sum(len(m["lines"]) for m in st["materials"])
    miss = [(m["id"], i, m["lines"][i]) for m in st["materials"] for i in range(len(m["lines"])) if (m["id"], i) not in used]
    rel = os.path.join(".nlv", "out", "未引用的行.md")
    if _CASE:
        os.makedirs(os.path.join(_dir(_CASE), "out"), exist_ok=True)
        with open(os.path.join(_CASE, rel), "w", encoding="utf-8") as f:
            f.write(f"# 没有被任何元素引用的原文（{len(miss)} 行，共 {tot} 行）\n\n请逐行扫读，看有没有该抽而没抽的事。行号从 0 起，与底稿记载的 ln 一致。\n")
            for m in st["materials"]:
                rows = [(i, t) for d, i, t in miss if d == m["id"]]
                if rows:
                    f.write(f"\n## {m['id']}《{m['name']}》（{len(rows)} 行）\n\n" + "".join(f"- [{i}] {t}\n" for i, t in rows))
    per = "、".join(f"{m['id']} {sum(1 for d, _, _ in miss if d == m['id'])} 行" for m in st["materials"] if any(d == m["id"] for d, _, _ in miss))
    return (f"底稿共 {len(st['elements'])} 条元素；原文 {tot} 行里有 {len(miss)} 行没有被任何元素引用（{per or '无'}），"
            f"全文在案件目录的 {rel}，请打开逐行扫读有没有漏抽。")


def change_of(st, text):
    """律师在同意处说的修改，认出改的是哪一问；认不出返回 None，不猜。"""
    if "重点" in text:
        return "K"
    if "说什么" in text or "想说" in text or "核心观点" in text:
        return "Q3"
    aud = set(match(text, AUD_WORDS)); tm = set(match(text, TIME_WORDS)) if st["kind"] == "争议" else set()
    if ("受众" in text or "给" in text or aud) and len(aud) == 1 and not tm:
        return "Q1"
    if ("时间" in text or "阶段" in text or tm) and len(tm) == 1 and not aud:
        return "Q2"
    return None


ONE_ANSWER = {"Q1", "Q2", "Q3", "P", "R1", "R2", "B1", "V1", "K", "S"}   # 一问一答的坐标与决定；OK、MAT、FIX、D-* 是同一处可反复答的


def do_said(case, q, text, amend=False):
    st = load(case)
    text = text.strip()
    if not text:
        raise SystemExit("律师原话是空的。请照律师说的话原样记下。")
    # 记到哪一问（V0 总验收 L-B：模型把「代理哪一方」的答复记到了前面一问 R1 上，引擎照收，又一直重问 P，流程卡死）。
    # 重记前面已答过的一问是正当用法（律师改主意），所以不拒；但问题号认不出的拒，
    # 记的不是引擎正在等的那一问时，照收并说清引擎还在等哪一问、该怎么记
    t_ = next_task(st)
    want = t_.get("ask") if t_.get("who") == "律师" else None
    known = {"Q1", "Q2", "Q3", "P", "MAT", "R1", "R2", "B1", "FIX", "V1", "K", "S", "OK"}
    if q not in known and not q.startswith("D-"):
        raise SystemExit(f"没有记下：没有 {q} 这一问。" + (f"引擎现在等律师答的是 {want}：nlv.py said 案件目录 {want} \"律师原话\"" if want else "跑 nlv.py next 看下一步"))
    if want and q != want and q in ONE_ANSWER and not st["said"].get(q) and not amend:
        # V0 复杂材料实测第 2 轮：律师答材料类型的话被记到了还没问过的 R1 上。没问过的一问不收
        raise SystemExit(f"没有记下：引擎还没问过 {q}，现在等的是 {want}。律师这句话是答 {want} 的，请跑：nlv.py said 案件目录 {want} \"律师原话\"")
    if want and q != want and q in ONE_ANSWER and st["said"].get(q) and not amend:
        # V0 复杂材料实测：律师答 V1 的话被记到了已答过的 P 上，P 的答复被覆盖，图按错的代理方出。已答过的一问不经说明不许改
        raise SystemExit(f"没有记下：{q} 律师已经答过（「{st['said'][q][-1]['text'][:30]}」），引擎现在等的是 {want}。"
                         f"律师这句话是答 {want} 的，请跑：nlv.py said 案件目录 {want} \"律师原话\"；"
                         f"律师确实要改 {q} 的答复，加 --改：nlv.py said 案件目录 {q} \"律师原话\" --改")
    if want and q != want:
        print(f"注意：引擎现在等律师答的是 {want}，这句话记到了 {q}（当作改了 {q} 的答复）。"
              f"律师这句话如果是答刚才那一问，请再跑：nlv.py said 案件目录 {want} \"律师原话\"", file=sys.stderr)
    st["said"].setdefault(q, []).append(dict(t=now(), text=text))
    if q == "V1":
        save(case, st); meter(case, "said", q=q, ok=True)
        return st
    if q == "P":
        st.pop("client", None)                     # 改了就重新对
        save(case, st); meter(case, "said", q=q, ok=True)
        return st
    if q == "K":
        ids, again = parse_focus(st, text)
        if ids is None:
            st["k_pending"] = again
            save(case, st); meter(case, "said", q=q, ok=False)
            raise SystemExit(again)
        st["focus"] = ids; st.pop("k_pending", None)
        save(case, st); meter(case, "said", q=q, ok=True)
        return st
    if q == "S":
        stl = next((x for x in ("奇川风", "白描", "歸藏风", "归藏风") if x in text), None)
        if stl is None and (len(text) <= 8 and any(w in text for w in LEAVE_IT) or "默认" in text):
            st["style"] = dict(value="奇川风", source="默认（律师没选）", said=text)
        elif stl:
            st["style"] = dict(value=stl.replace("归", "歸"), source="律师原话", said=text)
        else:
            save(case, st); meter(case, "said", q=q, ok=False)
            raise SystemExit("对不上是哪一种风格。请律师说：奇川风、白描（只用于关系图）、歸藏风；或说「默认」")
        save(case, st); meter(case, "said", q=q, ok=True)
        return st
    if q.startswith("D-"):
        f = q[2:]
        opts = dict(conflicts(st)).get(f)
        if opts is None:
            raise SystemExit(f"{f} 没有待裁决的记载不一")
        leave = len(text) <= 8 and any(w in text for w in LEAVE_IT)
        if "先不定" in text or "不定" in text or leave:
            # 律师让引擎定：按第四十八条不替律师选，记成「先不定」，这件事先不上时间轴（E5 缺陷 1）
            st["decisions"] = [d for d in st.get("decisions", []) if d["of"] != f]
            if leave:
                st["said"][q][-1]["读作"] = "先不定（第四十八条：记载不一不替律师选）"
        else:
            idx = [n for n, ch in enumerate(CIRC) if ch in text] or \
                  [int(x) - 1 for x in re.findall(r"第(\d+)条|（(\d+)）", text) for x in x if x]
            names = [n for n, (k, r) in enumerate(opts) if st["mname"][r["d"]] in text]
            if not idx and len(names) > 1:
                # 律师说的材料在单子上不止一条（E5 第 4 轮：回单一条只记金额、一条日期金额都记）。
                # 这几条彼此不矛盾（写了的日期、金额都一样）才算选的是这份材料，取写得最全的那条；彼此矛盾的仍请律师说序号
                rs = [opts[n][1] for n in names]
                ds = {r.get("s") for r in rs if r.get("p") == "day" and r.get("s")}
                ams = {r["amt"] for r in rs if isinstance(r.get("amt"), (int, float))}
                if len(ds) <= 1 and len(ams) <= 1:
                    full = lambda r: (r.get("p") == "day" and bool(r.get("s"))) + isinstance(r.get("amt"), (int, float))
                    names = [max(names, key=lambda n: (full(opts[n][1]), -n))]
            pick = idx or names
            if len(set(pick)) != 1 or pick[0] >= len(opts):
                st["said"].pop(q, None)
                save(case, st); meter(case, "said", q=q, ok=False)
                raise SystemExit("对不上律师选的是哪一条，请律师说「①」「②」这样的序号，或说材料名；也可以说「先不定」")
            st.setdefault("decisions", [])
            st["decisions"] = [d for d in st["decisions"] if d["of"] != f] + \
                              [dict(of=f, pick=opts[pick[0]][0], by="律师", why=text)]
        save(case, st); meter(case, "said", q=q, ok=True)
        return st
    if q == "OK":
        yes = any(w in text for w in ["同意", "可以", "行", "好", "出图", "按这个"])
        no = any(w in text for w in ["不同意", "不行", "不好", "改", "等等", "先别"])
        if yes and not no:
            st["approval"] = dict(fp=plan(st)["fp"], said=text, t=now())
            for m in st["materials"]:
                if m.get("kind_by", "律师") != "律师":
                    m["kind_by"] = "律师确认（同意方案时）"
            save(case, st); meter(case, "said", q=q, ok=True)
        else:
            # 律师在同意处提修改：能认出改的是哪一项的，直接重记那一项，方案随之重拟、再请律师同意（E5 缺陷 2）
            mk = [(m, k) for m in st["materials"] if m.get("kind_by", "律师") != "律师" and (m["id"] in text or m["name"] in text)
                  for k in MAT_KINDS if k in text]
            if len(mk) == 1:
                m, k = mk[0]
                m["kind"] = MAT_KINDS[k]; m["kind_by"] = "律师"; m["kind_said"] = text
                st["said"].setdefault("改动", []).append(dict(t=now(), at="OK", q="材料类型", text=text))
                save(case, st); meter(case, "said", q=q, ok=False, why="律师改材料类型")
                return st
            # 律师点名也出落选的画法（功能 3-9）：「也出 V1」「关系图两种都出」→ 加进方案，重拟后再请律师同意
            alts = [a for a in plan(st).get("alternatives") or []
                    if (a["m"] in text or "两种都出" in text or "Graphviz" in text) and any(w in text for w in ("也出", "都出", "加上", "也要"))]
            if alts:
                st["extra"] = sorted(set(st.get("extra") or []) | {a["m"] for a in alts})
                st["said"].setdefault("改动", []).append(dict(t=now(), at="OK", q="也出", text=text))
                save(case, st); meter(case, "said", q=q, ok=False, why="律师点名也出落选画法")
                return st
            ch = change_of(st, text)
            if ch:
                save(case, st); meter(case, "said", q=q, ok=False, why=f"律师要改{ch}")
                st = do_said(case, ch, text, amend=True)
                st = load(case); st["said"].setdefault("改动", []).append(dict(t=now(), at="OK", q=ch, text=text))
                save(case, st)
                return st
            save(case, st); meter(case, "said", q=q, ok=False)
            raise SystemExit("律师没有明说同意，不出图（R0：「你看着办」被当成同意）。"
                             "律师要改的话：改给谁看跑 said 案件目录 Q1，改什么时候看跑 Q2，改想说的话跑 Q3，"
                             "改重点跑 K，改记载不一的取舍跑 D-编号，各带律师原话；改完再请律师同意")
        return st
    if q == "B1":
        # 律师看过停下的那一批，说重来：清掉退回次数，再让模型做一次
        if not st.get("blocked"):
            raise SystemExit("现在没有停下的批次")
        st.pop("blocked"); st["retry"] = {}
        save(case, st); meter(case, "said", q=q, ok=True)
        return st
    if q == "R2":
        if re.search(r"还没|没有取得|未取得|不同意|没同意", text):
            st["desens_blocked"] = ("客户还没同意，这张给案件以外的人看的图先不做（第十五条第三项）。取得客户同意后请说「客户已同意」；"
                                    "也可以改给别的受众看，请说「受众改成……」")
            st["said"].setdefault("R2", []).append(dict(t=now(), text=text))
        elif re.search(r"受众改成|改给", text):
            st.pop("desens_blocked", None); st["coords"].pop("受众", None); st["coords"].pop("目标", None)
            st["pending"]["Q1"] = "那这张图给谁看？"
        else:
            st.pop("desens_blocked", None)
            st["said"]["脱敏确认"] = [dict(t=now(), text=text)]
        save(case, st); meter(case, "said", q=q, ok="脱敏确认" in st["said"])
        return st
    if q == "R1":
        if any(w in text for w in ["不", "算了", "不要"]) and not any(w in text for w in ["确认", "要做", "可以"]):
            st["pending"]["Q1"] = "社会大众这张图先不做。那这张图给谁看？"
            st["coords"].pop("受众", None)
        else:
            st["said"]["受限确认"] = [dict(t=now(), text=text)]
        save(case, st); meter(case, "said", q=q, ok=True)
        return st
    if q not in QUESTIONS:
        raise SystemExit(f"没有问题号 {q}。可用的：{'、'.join(QUESTIONS)}、R1")
    key = QUESTIONS[q][0]
    # 「你看着办」类：整句很短、只表示让引擎定的，才兜底；长句里夹着这几个字的照常归类
    if key != "说什么" and len(text) <= 8 and any(w in text for w in LEAVE_IT):
        save(case, st); meter(case, "said", q=q, ok=False, why="律师让引擎定")
        return do_fallback(case, q, note=text)
    lv = match(text, LEVEL_WORDS)
    if lv and key in ("受众", "时间"):
        st["coords"]["审级"] = dict(value=lv[0], source="律师原话", said=text)
    if key == "受众":
        hits = match(text, AUD_WORDS)
        if len(set(hits)) != 1:
            opts = "、".join(T.AUDIENCES)
            st["pending"][q] = (f"您说的「{text}」我对不上一类受众" if not hits else
                                f"您说的「{text}」可能是{'、'.join(dict.fromkeys(hits))}") + f"。请从这几类里选一个：{opts}"
            st["coords"].pop(key, None)
        else:
            st["coords"][key] = dict(value=hits[0], source="律师原话", said=text)
            st["pending"].pop(q, None)
    elif key == "时间":
        # 律师说这是交易（非诉）事务、或争议事务（V0 复杂材料实测：跨境投资的题包按争议建了案，律师答「谈判前」，
        # 引擎只认争议的七段，一直重问）：改案件类型，时间重问
        want_kind = "交易" if re.search(r"交易事务|非诉", text) else ("争议" if re.search(r"争议事务|诉讼案件", text) else None)
        if want_kind and want_kind != st["kind"]:
            st["kind"] = want_kind
            st["coords"].pop(key, None); st["coords"].pop("目标", None)
            st["pending"][q] = f"已改按{want_kind}事务。请再说一次什么时候看：{'、'.join(T.DISPUTE_TIMES if want_kind == '争议' else T.DEAL_TIMES)}"
            save(case, st); meter(case, "said", q=q, ok=False, why=f"改成{want_kind}事务")
            return st
        times = T.DISPUTE_TIMES if st["kind"] == "争议" else T.DEAL_TIMES
        hits = [h for h in dict.fromkeys(match(text, TIME_WORDS))] if st["kind"] == "争议" else \
               [t for t in times if t in text or t.split("、")[0] in text]
        other = [t for t in (T.DEAL_TIMES if st["kind"] == "争议" else T.DISPUTE_TIMES) if t.split("、")[0] in text]
        if len(hits) != 1 and other:
            # 说的是另一类事务的时间段：不猜，请律师确认案件类型（诉讼里也会谈判、调解，所以不自动改）
            st["pending"][q] = (f"您说的「{text}」像是{'交易（非诉）' if st['kind'] == '争议' else '争议'}事务的时间（{'、'.join(other)}）。"
                                f"本案现在按{st['kind']}事务建的。如果本案是{'交易（非诉）' if st['kind'] == '争议' else '争议'}事务，"
                                f"请说「改成{'交易' if st['kind'] == '争议' else '争议'}事务」；不是的话，请从这几个里选一个：{'、'.join(times)}")
            st["coords"].pop(key, None)
        elif len(hits) != 1:
            st["pending"][q] = (f"您说的「{text}」我对不上时间" if not hits else f"您说的「{text}」可能是{'、'.join(hits)}") + \
                               f"。请从这几个里选一个：{'、'.join(times)}"
            st["coords"].pop(key, None)
        else:
            st["coords"][key] = dict(value=hits[0], source="律师原话", said=text)
            st["pending"].pop(q, None)
    else:   # 说什么：照录，不归类
        st["coords"][key] = dict(value=text, source="律师原话", said=text)
    if coords_done(st):
        tgt, basis, _ = target_of(st)
        st["coords"]["目标"] = dict(value=tgt, source=basis) if tgt else dict(value=None, source=basis)
    save(case, st); meter(case, "said", q=q, ok=key in st["coords"])
    return st


def do_fallback(case, q, note=""):
    st = load(case)
    if q not in QUESTIONS:
        raise SystemExit(f"fallback 只用于三问（{'、'.join(QUESTIONS)}）。{q} 这一问：把律师的原话用 said 记下，"
                         "「你看着办」也照记，引擎会按规范处理（如记载不一读作先不定、同意处不算同意）")
    key = QUESTIONS[q][0]
    if key == "说什么":
        # 核心观点句没有兜底：第二十九条要求写出，模型在环节③起草、律师改定
        st["coords"][key] = dict(value=None, source="待环节③起草，律师改定", said=note or None)
    else:
        v = T.FALLBACK[st["kind"]][key]
        if v is None:
            raise SystemExit("交易事务的时间没有兜底（第三十条的「按庭前处理」只适用于争议事务），必须请律师说是哪个阶段："
                             + "、".join(T.DEAL_TIMES))
        st["coords"][key] = dict(value=v, source="兜底", basis=T.FALLBACK_BASIS, said=note or None)
        if key == "时间":
            st["coords"][key]["复核"] = "进料后按材料再判断一次（第三十条）"
    st["pending"].pop(q, None)
    if coords_done(st):
        tgt, basis, _ = target_of(st)
        st["coords"]["目标"] = dict(value=tgt, source=basis)
    save(case, st); meter(case, "fallback", q=q)
    return st


def status_text(st):
    out = [f"案件类型：{st['kind']}事务　现在：{STAGES[st['stage']]}"]
    c = st["coords"]
    for k in ("受众", "时间", "审级", "说什么", "目标"):
        if k in c:
            v = c[k]
            tag = v.get("source", "")
            extra = f"（律师原话：「{v['said']}」）" if v.get("source") == "律师原话" else ""
            out.append(f"  {k}：{v['value'] if v['value'] else '未定'}　〔{tag}〕{extra}")
    if "受众" in c and c["受众"]["value"] in T.AUDIENCE_LEVELS:
        k_, x_, a_ = T.AUDIENCE_LEVELS[c["受众"]["value"]]
        out.append(f"  克制度 {k_}　选择度 {x_}　注意力 {a_}（附件五第一节）")
    return "\n".join(out)


def main(argv):
    if len(argv) < 3 or argv[1] in ("-h", "--help"):
        print(__doc__.strip()); return 0
    cmd, case = argv[1], argv[2]
    global _CASE
    _CASE = case
    if cmd == "init":
        kind = argv[argv.index("--kind") + 1] if "--kind" in argv else "争议"
        if kind not in ("争议", "交易"):
            raise SystemExit("--kind 只能是 争议 或 交易")
        if os.path.isdir(_dir(case)):
            raise SystemExit("这个目录已经建过案件；要重来请先删掉 .nlv")
        title = argv[argv.index("--title") + 1] if "--title" in argv else os.path.basename(os.path.abspath(case))
        pack = argv[argv.index("--pack") + 1] if "--pack" in argv else "general"   # 案件类型的要点清单，V8 packs.js
        st = dict(kind=kind, stage=1, coords={}, said={}, pending={}, created=now(), title=title, pack=pack,
                  materials=[], elements=[], done=[], retry={}, inferences={}, links=[])
        save(case, st); meter(case, "init", kind=kind)
        print(f"已建{kind}事务案件。下一步：nlv.py next {case}"); return 0
    if cmd == "next":
        st = load(case)
        if st["stage"] >= 3 and "client" not in st:      # 进料后把律师说的代理方对到底稿主体（对上了才记，引擎写盘）
            ids, _ = resolve_client(st)
            if ids is not None:
                st["client"] = ids; save(case, st)
        if st.get("fix_pending") and st["stage"] == 4:
            st.pop("fix_pending"); st["fix_tries"] = st.get("fix_tries", 0) + 1
            st = render(case, st)
        t = next_task(st)
        while t.get("advance") or t.get("render"):   # 环节完成：引擎自己推进、自己出图，不等模型说
            if t.get("render"):
                st = render(case, st)
            else:
                st["stage"] = t["advance"]
                if st["stage"] >= 3 and "client" not in st:
                    ids, _ = resolve_client(st)
                    if ids is not None:
                        st["client"] = ids
                save(case, st); meter(case, "advance", stage=st["stage"])
            t = next_task(st)
        meter(case, "next", stage=st["stage"], who=t["who"])
        print(f"【{t['who']}】{t['say']}" + (f"\n（{t['how']}）" if t.get("how") else "")); return 0
    if cmd == "said":
        if len(argv) < 5:
            raise SystemExit("用法：nlv.py said 案件目录 问题号 \"律师原话\"")
        st = do_said(case, argv[3], argv[4], amend="--改" in argv[5:]); t = next_task(st)
        print("已记。下一件事：" + f"【{t['who']}】{t['say']}" + (f"\n（{t['how']}）" if t.get("how") else "") + "\n（这就是 next 会给的，不用再跑 next）"); return 0
    if cmd == "fallback":
        st = do_fallback(case, argv[3]); t = next_task(st)
        print("已按第三十条兜底并标明。下一件事：" + f"【{t['who']}】{t['say']}"); return 0
    if cmd == "retitle":
        if len(sys.argv) < 5:
            raise SystemExit("用法：nlv.py retitle 案件目录 事实编号 \"新事项名\"")
        do_retitle(case, sys.argv[3], sys.argv[4]); print("已改，跑 next 重出图"); return 0
    if cmd == "waiting":
        st = load(case); t = next_task(st)
        print(t.get("ask", "") if t.get("who") == "律师" else ""); return 0
    if cmd == "status":
        print(status_text(load(case))); return 0
    if cmd == "add":
        do_add(case, argv[3:]); st = load(case); t = next_task(st)    # 精修第 2 轮：直接给下一件事，省一次 next（当天 14 次 add 后紧跟 next）
        print("已加材料。下一件事：" + f"【{t['who']}】{t['say']}" + (f"\n（{t['how']}）" if t.get("how") else "") + "\n（这就是 next 会给的，不用再跑 next）"); return 0
    if cmd == "submit":
        if len(argv) < 4:
            raise SystemExit("用法：nlv.py submit 案件目录 文件")
        st, problems = do_submit(case, argv[3])
        if problems:
            print(f"退回（这一批第 {st['retry'][next_batch(st)['key']]} 次）：" if not st.get("blocked") else "退回，并停下：")
            for x in problems[:8]:
                print(f"  {x['path']}：{x['msg']}　改法：{x.get('fix', '')}")
            if st.get("blocked"):
                print(st["blocked"])
            return 1
        t = next_task(st)
        while t.get("advance"):
            st["stage"] = t["advance"]; save(case, st); meter(case, "advance", stage=st["stage"]); t = next_task(st)
        print("这一批收下了。下一件事：" + f"【{t['who']}】{t['say']}"); return 0
    print(__doc__.strip()); return 2


if __name__ == "__main__":
    for s_ in (sys.stdout, sys.stderr):
        try:
            s_.reconfigure(encoding="utf-8")
        except Exception:
            pass
    sys.exit(main(sys.argv))
