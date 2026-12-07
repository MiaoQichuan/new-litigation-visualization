"""nlv-base/0 → V5、V8、V1、V6、V7 输入（功能 3-2：其余模块接底稿）。用法：project_more.py 底稿.json 输出目录 [模块……]
与 project.py 同一纪律：先过 core.check，有错不投影；每份输入旁边的编号对照并进 ids.json，产物里的标识都能回到底稿编号。
各模块的判据由各模块自己核，这里不另写一份（可合可拆纪律 1）。"""
import json, os, re, sys, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
SK = os.environ.get("NLV_SKILLS", os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "skills")))


def load_ids(O):
    p = os.path.join(O, "ids.json")
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}


def v5(B, O, omit):
    """法律分析层 → V5 庭审对抗图。分析层由模型起草的，只供团队内部、自己；对外的受众须律师确认（第十七条以下、1-10 验收）。"""
    an = B.get("analysis")
    if not an:
        omit.append({"id": "analysis", "module": "V5", "why": "底稿里没有法律分析层"}); return None
    aud = set((B.get("coordinate") or {}).get("audience") or [])
    if an.get("by") != "律师" and not aud <= {"团队内部", "自己"}:
        omit.append({"id": "analysis", "module": "V5", "why": "法律分析层是模型的建议，律师确认前不上对外的图"}); return None
    E = {e["id"]: e for e in B["elements"]}; M = {m["id"]: m for m in B["materials"]}
    d = {k: copy.deepcopy(an[k]) for k in ("case", "claims", "scope", "parts") if k in an}
    ids = {}
    # 整个对抗部分没有一条有争议待证的要件：不进对抗图，进取舍清单（V5 的图以有争议的要件为行组，
    # 判据 X1 要求图上只有有争议的；V5 to_figure 对这种部分会退而取第一条，与 X1 自相矛盾，已记入公开仓库待修）
    keep = []
    for p in d["parts"]:
        if any(e.get("dispute") == "有争议待证" for cb in p.get("claim_bases") or [] for e in cb.get("elements") or []):
            keep.append(p)
        else:
            omit.append({"id": p.get("label"), "module": "V5", "why": "这一部分没有有争议的要件，对抗图不画（无争议的另在大事记、关系图上体现）"})
    d["parts"] = keep
    claims_kept = {p.get("claim_ref") for p in keep}
    d["claims"] = [c for c in d.get("claims") or [] if c["id"] in claims_kept or not any(p.get("claim_ref") == c["id"] for p in an["parts"])]
    for p in d["parts"]:
        for cb in p.get("claim_bases") or []:
            refs = cb.pop("basis_ref", [])
            for x in refs:
                c = E[x].get("cite") or {}
                if c.get("verified") != "已核" and "待核验" not in cb.get("verify", ""):
                    cb["verify"] = (cb.get("verify", "") + " 条号【待核验】").strip()
            for el in cb.get("elements") or []:
                fr = el.pop("facts_ref", []); er = el.pop("evidence_ref", [])
                if not str(el.get("facts", "")).strip():
                    el["facts"] = "；".join(E[f].get("title") or E[f]["text"] for f in fr) or "—"
                if not str(el.get("evidence", "")).strip():
                    el["evidence"] = "；".join(f"{M[m]['name']}（{m}）" for m in er) or "—"
                ids[el["id"]] = fr + er + refs
    json.dump(d, open(os.path.join(O, "v5-case.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return ids


def v8(B, O, omit):
    """V8 案件看板：底稿骨架本来出自 V8，用 core.to_v8 的同一份视图（不另写）。"""
    v = core.to_v8(B)
    json.dump(v, open(os.path.join(O, "v8-base.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {f["id"]: [f["id"]] for f in v["facts"]}


def v1(B, O, omit):
    """V1 重画：法律关系换一种画法（Graphviz 关系图，规范第六十八条：一律实线，类别靠文字），供输出确认时比较（功能 3-9）。
    重点只取律师指定的（第五十七条），不由模型判。"""
    E = {e["id"]: e for e in B["elements"]}
    rels = [e for e in B["elements"] if e["type"] == "法律关系"]
    if len(rels) < 2:
        omit.append({"id": "法律关系", "module": "V1", "why": "法律关系不足两条，不画关系图"}); return None
    ends = sorted({x for r in rels for x in (r["from"], r["to"])})
    focus = set(B.get("focus") or [])
    nodes = [{"id": i, "title": re.sub(r"（.*", "", E[i]["name"]), "note": (re.search(r"（(.+)）", E[i]["name"]) or [None, ""])[1][:16]} for i in ends]
    # 状态不是已发生的关系（约定、推定、拟议、假设），关系名后写明状态（第七十条固定措辞），不画成已成立（第五十四条、红线 12）；
    # V1 一律实线（第六十八条），所以状态只能靠文字
    lab = lambda r: r["label"] if r.get("state", "已发生") == "已发生" or r["state"] in r["label"] else f"{r['label']}（{r['state']}）"
    edges = [{"from": r["from"], "to": r["to"], "label": lab(r), **({"emphasis": True} if r["id"] in focus else {})} for r in rels]
    m = {"schema_version": 1, "diagram_type": "relationship", "layout": "graphviz_relation", "title_text": B["meta"]["title"] + " · 法律关系",
         "engine": "dot", "direction": "LR", "nodes": nodes, "edges": edges,
         "provenance": {"text_policy": "verbatim", "note": "nlv-base/0 投影；主体名、关系用词照录底稿", "uncertainties": []},
         "checkpoint": {"emphasis_source": "user", "confirmed": True}}
    json.dump(m, open(os.path.join(O, "v1-relationship.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ids = {i: [i] for i in ends}
    return ids


def v6(B, O, omit):
    """V6 法律图表：借贷类的本金去向（瀑布图）——交付额，逐笔还款，得出尚欠本金。图上的数只能算出来（第五十三条）：
    金额记载不一而律师没裁决的，不替律师选，整张不画（第四十八条）。"""
    if B["meta"].get("pack") != "lending":
        omit.append({"id": "金额", "module": "V6", "why": "目前只有借贷类的本金瀑布图"}); return None
    DEC = {d["of"]: d["pick"] for d in B.get("decisions") or []}
    def amt(f):
        rs = [r for r in f.get("recs") or [] if isinstance(r.get("amt"), (int, float))]
        if f["id"] in DEC:
            r = f["recs"][DEC[f["id"]]]; return r.get("amt") if isinstance(r.get("amt"), (int, float)) else None
        k_, v_ = core.amount_view(rs)
        return "不一" if k_ == "不一" else v_
    facts = [e for e in B["elements"] if e["type"] == "事实" and e.get("state") == "已发生"]
    give = [f for f in facts if f.get("role") == "借款交付"]; back = [f for f in facts if f.get("role") == "还款"]
    bad = [f["id"] for f in give + back if amt(f) == "不一"]
    if bad:
        omit.append({"id": "、".join(bad), "module": "V6", "why": f"{'、'.join(bad)} 金额记载不一、未裁决，本金去向图不替律师选，整张不画"}); return None
    if len(give) != 1 or amt(give[0]) is None:
        omit.append({"id": "借款交付", "module": "V6", "why": "借款交付不是恰好一笔有金额的事实"}); return None
    start = amt(give[0]); steps = [(f, amt(f)) for f in back if amt(f) is not None]
    end = round(start - sum(v for _, v in steps), 4)
    unit = B["meta"].get("unit") or "元"
    spec = {"schema_version": 1, "chart": "waterfall", "title": f"尚欠本金 {end:g} {unit}", "scope": B["meta"]["title"], "unit": unit, "n": 1,
            "source": "底稿记载（" + "、".join(sorted({r["d"] for f, _ in [(give[0], 0)] + steps for r in f["recs"]})) + "）",
            "data": {"start": {"label": give[0].get("title") or give[0]["text"][:12], "value": start},
                     "steps": [{"id": f["id"], "label": (f.get("title") or f["text"])[:12], "value": -v} for f, v in steps],
                     "end": {"label": "尚欠本金", "value": end}}}
    fx = [x for x in (B.get("focus") or []) if x in {f["id"] for f, _ in steps}]
    if fx:
        spec["emphasis"] = fx[0]          # 重点只取律师指定的（第五十七条）；不指定就不标
    json.dump(spec, open(os.path.join(O, "v6-waterfall.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {**{f["id"]: [f["id"]] for f, _ in steps}, "start": [give[0]["id"]], "end": ["=计算：交付额减各笔还款"]}


def trace_rows(B, ids):
    """给 V7 的出处记录：图里每个 data-id → 底稿元素的事项、材料、定位、原文摘录（V7 prov.py 读的格式）。
    出处跟着底稿元素走，不另写一份。"""
    E = {e["id"]: e for e in B["elements"]}; M = {m["id"]: m for m in B["materials"]}
    rows = []
    for no, refs in ids.items():
        el = next((E[x] for x in refs if x in E), None)
        if el is None:
            continue
        r = (el.get("recs") or [{}])[0]
        rows.append({"no": no, "head": el.get("title") or el.get("text") or el.get("name") or el.get("label") or "",
                     "file": f"{M[r['d']]['name']}（{r['d']}）" if r.get("d") in M else "",
                     "locator": r.get("loc") or (f"第 {r['ln'] + 1} 行" if isinstance(r.get("ln"), int) else ""),
                     "quote": ((r.get("qx") or [None])[0] or r.get("q") or "")})
    return {"rows": rows}


def v7(B, O, omit):
    """V7 课件：把已出的图（V2、V1、V6、V3）排成一套课件，每张图旁写出处记录，讲课时悬停、备注里看得到每个元素出自底稿哪一条。
    只收已经出成的图；没出成的不收、不补。风格：底稿未指定时用技能默认（奇川风）。"""
    import shutil
    ids = load_ids(O); D_ = os.path.join(O, "v7"); A = os.path.join(D_, "assets"); os.makedirs(A, exist_ok=True)
    figs = []
    for mod, f, title in (("V2", "v2.svg", "时间轴"), ("V1", "v1.svg", "法律关系"), ("V6", "v6-waterfall.json", "本金去向")):
        p = os.path.join(O, f)
        if mod == "V6" and not os.path.isfile(os.path.join(O, "v6.svg")):
            continue                              # V6 没出成（守卫不过）就不收
        if os.path.isfile(p) and mod in ids and f.endswith(".json"):
            shutil.copy(p, os.path.join(A, f)); figs.append((mod, f, title)); continue   # V6 图表由 V7 按说明重绘，出处由 V6 自己给
        if os.path.isfile(p) and mod in ids:
            shutil.copy(p, os.path.join(A, f))
            json.dump(trace_rows(B, ids[mod]), open(os.path.join(A, f[:-4] + "-trace.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            figs.append((mod, f, title))
    if not figs:
        omit.append({"id": "课件", "module": "V7", "why": "还没有出成的图可排"}); return None
    slides = [{"id": "s1", "modules": [{"id": "m1", "type": "title", "level": "cover", "x": 0, "y": 2, "w": 12, "h": 3, "text": B["meta"]["title"]}]}]
    for i, (mod, f, title) in enumerate(figs, 2):
        slides.append({"id": f"s{i}", "modules": [{"id": "m1", "type": "title", "x": 0, "y": 0, "w": 12, "h": 1, "text": title},
                                                 {"id": "m2", "type": "chart" if f.endswith(".json") else "figure", "x": 0, "y": 1, "w": 12, "h": 5, "file": f"assets/{f}"}]})
    json.dump({"schema": "mqc-nlv/deck@2", "title": B["meta"]["title"], "style": B.get("style") or "奇川风", "slides": slides},
              open(os.path.join(D_, "deck.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    out = {}
    for i, (mod, f, _) in enumerate(figs, 2):
        for k, v in ids[mod].items():
            out[f"s{i}:{k}"] = v
    return out


MODS = {"V5": v5, "V8": v8, "V1": v1, "V6": v6, "V7": v7}

if __name__ == "__main__":
    B = json.load(open(sys.argv[1], encoding="utf-8")); O = sys.argv[2]; os.makedirs(O, exist_ok=True)
    want = sys.argv[3:] or list(MODS)
    errs, _ = core.check(B)
    if errs:
        print(f"底稿有 {len(errs)} 处错误，不投影；先跑 core.py 改完"); sys.exit(1)
    ids = load_ids(O); omit_p = os.path.join(O, "取舍清单.json")
    omit = json.load(open(omit_p, encoding="utf-8")) if os.path.isfile(omit_p) else []
    for m in want:
        r = MODS[m](B, O, omit)
        if r is not None:
            ids[m] = r; print(f"{m}：{len(r)} 个标识")
    json.dump(ids, open(os.path.join(O, "ids.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(omit, open(omit_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
