"""nlv-base/0 → V2、V3、V4 输入（原型第 2 版）。用法：project.py 底稿.json 输出目录
与 12-04 试验版的不同：
  1. 先过 core.check，有错误就不投影；
  2. 记载不一的事实，有律师裁决就按裁决取那一条；没有裁决就不上图，进取舍清单，不替律师选（规范第四十八条）；
  3. 每份输入旁边写一份编号对照（ids.json），产物里的标识都能回到底稿编号，供 crosscheck.py 程序核对。"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
B = json.load(open(sys.argv[1], encoding="utf-8")); O = sys.argv[2]; os.makedirs(O, exist_ok=True)
errs, _ = core.check(B)
if errs:
    print(f"底稿有 {len(errs)} 处错误，不投影；先跑 core.py 改完"); sys.exit(1)
E = {e["id"]: e for e in B["elements"]}; M = {m["id"]: m for m in B["materials"]}
DEC = {d["of"]: d for d in B.get("decisions") or []}
omit = []   # 取舍清单：没上图的，每条写原因
DER = core.derive(B)
FOCUS = set(B.get("focus") or [])          # 只有律师指定的重点才强调（第五十七条）
INNER = {"团队内部", "自己"}
outward = not set((B.get("coordinate") or {}).get("audience") or []) <= INNER
def barred(f, mod):
    """不上图的硬规则：二手概括不上对外的图（第三十三条）；期后事项不画进基准日的状态（第七条）。"""
    if outward and DER.get(f["id"], {}).get("unproofed"):
        omit.append({"id": f["id"], "module": mod, "why": "只出自未校对的识读稿，照录以原件为准，校对前不上对外的图（第 91 项）"}); return True
    if outward and DER.get(f["id"], {}).get("secondhand"):
        omit.append({"id": f["id"], "module": mod, "why": "正文只出自二手概括，不上对外的图（第三十三条）"}); return True
    if f.get("post"):
        omit.append({"id": f["id"], "module": mod, "why": f"期后事项（状态基准日 {B['meta'].get('baseline')} 之后），另行标注，不画进基准日的状态（第七条）"}); return True
    return False
def pick(f):
    """返回用于出图的那条记载；记载不一且未裁决时返回 None。"""
    if f["id"] in DEC: return f["recs"][DEC[f["id"]]["pick"]]
    days = [r for r in f["recs"] if r.get("p") == "day"]
    if len({r["s"] for r in days}) > 1: return None
    return days[0] if days else f["recs"][0]
# ---------- V2 ----------
evs, v2ids, undated = [], {}, []
for f in (e for e in B["elements"] if e["type"] == "事实"):
    if barred(f, "V2"): continue
    if f["state"] != "已发生":
        omit.append({"id": f["id"], "module": "V2", "why": f"状态为{f['state']}，不作为已发生事件上轴（规范第五十四条）"}); continue
    r = pick(f)
    if r is None:
        ss = "、".join(sorted({x["s"] for x in f["recs"] if x.get("p") == "day"}))
        omit.append({"id": f["id"], "module": "V2", "why": f"日期记载不一（{ss}），待律师裁决"}); continue
    if r.get("p") != "day":
        if f.get("order_after"):
            undated.append(f); continue
        omit.append({"id": f["id"], "module": "V2", "why": "没有到日的日期"}); continue
    y, mo, d = r["s"].split("-")
    evs.append({"id": f["id"], "unit_type": "event", "quote_depth": 0,
                "time": {"certainty": "exact", "origin": "extracted", "kind": "occur", "raw": r["raw"], "date": f"{y}/{int(mo)}/{int(d)}", "date_text": f"{y}.{mo}.{d}"},
                "head": f.get("title") or f["text"], **({"emphasis": True} if f["id"] in FOCUS else {})})
    v2ids[f["id"]] = [f["id"]]
evs.sort(key=lambda e: e["time"]["date_text"])
# 日期不详、只知先后的事（第 91 项）：用时间轴自己的「order」档，紧跟在前一件事之后，日期写「日期不详」，不放到具体日子上
for f in undated:
    if f["order_after"] not in v2ids:
        omit.append({"id": f["id"], "module": "V2", "why": f"日期不详，排在 {f['order_after']} 之后；但 {f['order_after']} 没上时间轴，无处可挂"}); continue
    k_ = next(i for i, e in enumerate(evs) if e["id"] == f["order_after"])
    while k_ + 1 < len(evs) and evs[k_ + 1]["time"].get("anchor") == evs[k_]["id"]:
        k_ += 1
    evs.insert(k_ + 1, {"id": f["id"], "unit_type": "event", "quote_depth": 0,
                        "time": {"certainty": "order", "origin": "extracted", "kind": "occur", "raw": "日期不详", "anchor": f["order_after"], "date_text": "日期不详"},
                        "head": f.get("title") or f["text"], **({"emphasis": True} if f["id"] in FOCUS else {})})
    v2ids[f["id"]] = [f["id"]]
NATURE = "说明图，不是证据"   # 规范第五十九、六十条：时间轴、关系图是说明图，图上标明性质（V2、V3 画在图下右侧）
v2 = {"schema_version": 2, "diagram_type": "timeline", "title_text": B["meta"]["title"] + " · 时间轴", "layout": "vertical_single_column",
      "medium": "a4_portrait", "axis": {"mode": "equidistant", "unit": "year"}, "source_block": B["meta"]["title"], "events": evs, "stipulated": [],
      "provenance": {"text_policy": "verbatim-condensed", "source_block": B["meta"]["title"], "normalize": {"page_marker": 0, "form_feed": 0, "soft_break": 0}, "sentences": 0, "note": "nlv-base/0 投影"},
      "checkpoint": {"confirmed": True, "extraction_confirmed": True, "emphasis_source": "user"}, **({"style": B["style"]} if B.get("style") in ("奇川风", "歸藏风") else {}),
      "nature_note": NATURE}
json.dump(v2, open(f"{O}/v2-map.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for t_ in (e for e in B["elements"] if e["type"] == "期限"):
    omit.append({"id": t_["id"], "module": "V2", "why": f"期限（{t_.get('basis', '')}，{t_.get('due', '')} 届满），不是已发生的事，不上时间轴；进到期台账（第九十三条）"})
# ---------- V3 ----------
rels = [e for e in B["elements"] if e["type"] == "法律关系"]
ends = sorted({x for r in rels for x in (r["from"], r["to"])})
def nm(i):
    n = E[i]["name"]; m = re.match(r"(.+?)（(.+)）", n); return (m.group(1), m.group(2)[:12]) if m else (n, "")
nodes = [{"id": i, "name": nm(i)[0], "note": nm(i)[1], "kind": "客体" if E[i]["type"] == "客体" else "主体"} for i in ends]
edges, v3ids = [], {}
for r in rels:
    rec = r["recs"][0]
    edges.append({"from": r["from"], "to": r["to"], "label": r["label"], **({"kind": r["kind"]} if r.get("kind") else {}),
                  "line": "虚线" if r["state"] in ("推定", "假设", "约定", "拟议") else "实线",   # 线型由状态决定，不由类别决定（规范第六十八条）
                  "source": f"{M[rec['d']]['name']}（{rec['d']}）{rec.get('loc', '')}"})
    v3ids.setdefault(f"{r['from']}→{r['to']}", []).append(r["id"])   # V3 合并同向关系，所以一个标识可对应几个编号
v3ids.update({i: [i] for i in ends})
hn = [i for i in ends if i in FOCUS]; he = [k for k, r in enumerate(rels) if r["id"] in FOCUS]
st3 = B.get("style") if B.get("style") in ("奇川风", "白描", "歸藏风") else "奇川风"
json.dump({"style": st3, "emphasis": {"nodes": hn, "edges": he} if st3 == "奇川风" else {"nodes": [], "edges": []},
           "label": "律师指定" if (hn or he) else "无（律师未指定）"}, open(f"{O}/v3-choice.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({"slug": "v0proto", "title": B["meta"]["title"] + " · 法律关系图", "sources": sorted({M[r["recs"][0]["d"]]["name"] for r in rels}),
           "nodes": nodes, "edges": edges, "unsure": [], "nature_note": NATURE}, open(f"{O}/v3-relations.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
# ---------- V4 ----------
VERBS = json.load(open(os.path.join(os.environ.get("V4DIR", os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "skills", "mqc-chronicle-master"))), "references", "verbs.json"), encoding="utf-8"))["verbs"]
v4f, unc, v4ids = [], [], {}
for f in (e for e in B["elements"] if e["type"] == "事实"):
    if barred(f, "V4"): continue
    if f.get("state", "已发生") != "已发生":       # 大事记列的是发生了什么；约定、推定、拟议、假设不列成已发生（第五十四条、红线 12），同 V2
        omit.append({"id": f["id"], "module": "V4", "why": f"状态为{f['state']}，不作为已发生的事列入大事记（规范第五十四条）"}); continue
    r = pick(f)
    if r is None:
        omit.append({"id": f["id"], "module": "V4", "why": "日期记载不一，待律师裁决"}); continue
    title = f.get("title") or f["text"]
    v = next((x for x in sorted(VERBS, key=len, reverse=True) if x in title), None)
    if not v:
        omit.append({"id": f["id"], "module": "V4", "why": f"事项名「{title}」里没有动词表的词"}); continue
    item = (v + title.split(v, 1)[1])[:15]
    if item.count("《") != item.count("》"):        # 截到 15 字时不切断书名（E5 第 3 轮 J1：「签订《商品房买卖合同」被判 C5）
        item = item[:item.rfind("《")].rstrip("、，和与及")
    if r.get("p") not in ("day", "month"):
        omit.append({"id": f["id"], "module": "V4", "why": "没有到日或到月的日期"}); continue
    m = M[r["d"]]
    if not m.get("evno"): unc.append({"fid": f["id"], "what": "证据编号", "why": f"只有{m['name']}，无证据编号"})
    content = (r.get("qx") or [r["q"]])[0]          # 主要内容取内容引语；没有就取日期引语
    if r.get("tr"):                                  # 外文：照录原文，括注译文与译者（第 91 项）
        content = f"{content}（译文：{r['tr']}；译者：{M[r['d']].get('translator', '未写')}）"
    v4f.append({"fid": f["id"], "date": r["s"] if r["p"] == "day" else r["s"][:7], "date_certainty": "exact" if r["p"] == "day" else "month", "item": item, "content": content,
                "parties": [a for a in f.get("act", []) if E[a]["name"] != "法院"], "mid": r["d"], "locator": r.get("loc", ""),
                "evidence_no": m.get("evno"), "iid": None, "relations": [], "evidence_status": "有书证" if m.get("evno") else "仅当事人陈述", "new_evidence": False})
    v4ids[f["id"]] = [f["id"]]
v4 = {"schema": "mqc-casefile/1", "case": {"cid": B["meta"]["id"], "title": B["meta"]["title"], "program": B["meta"].get("program") or "一审", "generated_by": "nlv-base/0 投影", "generated_at": "2026-12-05"},
      "materials": [{"mid": m["id"], "name": m["name"], "medium": m.get("medium", "text"), "submitted_by": m.get("side", ""), "evidence_prefix": (m.get("evno") or "")[:2] or None} for m in B["materials"]],
      "reconcile": {"pages_declared": 0, "pages_read": 0, "unreadable": 0, "external_anchor": "V8 虚构范例"},
      "parties": [{"pid": e["id"], "name": re.sub(r"（.*", "", e["name"]), "aliases": [], "roles_verbatim": [e["name"]], "source": []} for e in B["elements"] if e["type"] == "主体" and e["name"] != "法院"],
      "issues": [], "facts": v4f, "uncertainties": unc}
json.dump(v4, open(f"{O}/v4-casefile.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({m["id"]: "\n".join(m["lines"]) for m in B["materials"]}, open(f"{O}/v4-sources.json", "w", encoding="utf-8"), ensure_ascii=False)   # 供 V4 照录核对（B3、B5）
json.dump({"V2": v2ids, "V3": v3ids, "V4": v4ids}, open(f"{O}/ids.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(omit, open(f"{O}/取舍清单.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"V2 事件 {len(evs)}；V3 节点 {len(nodes)}、关系 {len(edges)}；V4 事实 {len(v4f)}；取舍清单 {len(omit)} 条")
for x in omit: print("  未上图", x["id"], x["module"], x["why"])
