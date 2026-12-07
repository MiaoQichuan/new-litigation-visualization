"""v8-base/1 → nlv-base/0（原型第 2 版）。用法：migrate_v8.py v8.base.json 输出.json [补充.json]
改动只有三类：主体、主张改编号（记入 changes）；事实、主张、主体收进 elements；V8 其余字段原样保留（向下兼容）。
补充文件（可选）里的元素照原样并入，用于加客体、法律关系；每个元素必须自带出处。"""
import json, sys, re
src = json.load(open(sys.argv[1], encoding="utf-8"))
chg, amap = [], {}
for i, k in enumerate(src.get("actors", {}), 1):
    amap[k] = f"A{i:02d}"; chg.append({"what": "主体编号", "old": k, "new": amap[k], "why": "V8 主体与主张同用 P 前缀，撞号"})
cmap = {}
for i, c in enumerate(src.get("claims", []), 1):
    cmap[c["id"]] = f"C{i:02d}"; chg.append({"what": "主张编号", "old": c["id"], "new": cmap[c["id"]], "why": "同上"})
els = [{"id": amap[k], "type": "主体", "name": v} for k, v in src.get("actors", {}).items()]
for f in src["facts"]:
    els.append({"id": f["id"], "type": "事实", "t": f["t"], "title": f["title"], "text": f.get("narr") or f["title"],
                "recs": f["recs"], "state": {"occ": "已发生", "agr": "约定", "est": "推定"}[f.get("state", "occ")],
                "act": [amap.get(a, a) for a in f.get("act", [])], "key": f.get("key"), "role": f.get("role")})
for c in src.get("claims", []):
    els.append({"id": cmap[c["id"]], "type": "主张", "who": c["who"], "text": c["title"],
                "recs": [{"d": c["d"], "loc": c.get("loc", ""), "q": c["q"], "p": "none"}]})
if len(sys.argv) > 3:
    els += json.load(open(sys.argv[3], encoding="utf-8"))["elements"]
keep = {k: src[k] for k in ("inferences", "threads", "attention", "pending") if k in src}
out = {"schema": "nlv-base/0",
       "meta": {k: src.get(k) for k in ("id", "title", "cause", "pack", "program", "unit")} | {"parties": src.get("parties", []), "cutoff": None, "spec": "表达规范第一版"},
       "coordinate": {"audience": None, "stage": None, "goals": [], "thesis": None, "assumptions": []},
       "materials": src["materials"], "elements": els, "links": src.get("relations", []),
       "decisions": src.get("decisions", []), "changes": chg, "projections": [], "qc": []} | keep
json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("元素", len(els), "改编号", len(chg))
