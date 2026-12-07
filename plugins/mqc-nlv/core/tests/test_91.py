"""第 91 项（缪律师 12-06 18:16 定：按建议）五处的测试：好写法过、坏写法拦；投影照规矩放或不放；不写这些字段的旧底稿结果不变。"""
import copy, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); SCR = os.path.join(HERE, "..", "scripts"); sys.path.insert(0, SCR)
import core
SK = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "skills"))
B = json.load(open(os.path.join(HERE, "..", "examples", "lending.nlv.json"), encoding="utf-8"))
fails = []
def expect(c, n, d=""):
    print(("  OK    " if c else "  FAIL  ") + n + ("" if c else f"  → {str(d)[:300]}"))
    if not c: fails.append(n)
def el(b, i): return next(e for e in b["elements"] if e["id"] == i)
def rules(b): e, w = core.check(b); return e, w
def proj(b):
    d = tempfile.mkdtemp(); p = os.path.join(d, "b.json"); json.dump(b, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, os.path.join(SCR, "project.py"), p, d], capture_output=True, text=True, encoding="utf-8")
    return d, r
L3 = next(m for m in B["materials"] if m["id"] == "L-03")["lines"]

# （一）一件事几行
b = copy.deepcopy(B); e = el(b, "LF05")
e["recs"] = [{"d": "L-03", "lns": [2, 3], "q": L3[2].split("｜")[-1].strip(), "qx": [L3[3].split("｜")[-1].strip()], "p": "none"}]
expect(not [x for x in rules(b)[0] if "LF05" in json.dumps(x, ensure_ascii=False) or x["path"].startswith(f"elements[{b['elements'].index(e)}]")], "表格类：引语分在两行、各自逐字，过", rules(b)[0][:2])
e["recs"][0]["qx"] = [L3[2].split("｜")[-1].strip() + L3[3].split("｜")[-1].strip()]
expect(any(x["rule"] == "照录" and ".qx" in x["path"] for x in rules(b)[0]), "跨两行拼成一段：拦", "")
e["recs"][0]["lns"] = [2, 99]
expect(any(x["path"].endswith(".lns") for x in rules(b)[0]), "行号越界：拦", "")

# （二）日期不详按先后
b = copy.deepcopy(B); e = el(b, "LF12"); e["order_after"] = "LF01"; e["state"] = "已发生"
expect(not [x for x in rules(b)[0] if "order_after" in x["path"]], "日期不详的事挂在有日期的事之后：过")
d, r = proj(b); m = json.load(open(os.path.join(d, "v2-map.json"), encoding="utf-8"))
ids = [x["id"] for x in m["events"]]; ev = next((x for x in m["events"] if x["id"] == "LF12"), None)
expect(ev and ev["time"]["certainty"] == "order" and ev["time"]["anchor"] == "LF01" and ids.index("LF12") == ids.index("LF01") + 1 and ev["time"]["date_text"] == "日期不详",
       "投影：紧跟在前一件事之后，标「日期不详」，不放到具体日子", ids)
rr = subprocess.run([sys.executable, f"{SK}/mqc-timeline-master/scripts/render_figure.py", os.path.join(d, "v2-map.json"), os.path.join(d, "v2.svg")], capture_output=True, text=True)
expect(rr.returncode == 0 and "LF12" in open(os.path.join(d, "v2.svg"), encoding="utf-8").read(), "时间轴照常出图，这件事在图上", (rr.stdout + rr.stderr)[-300:])
b2 = copy.deepcopy(b); el(b2, "LF01")["order_after"] = "LF12"
expect(any("圈" in x["msg"] for x in rules(b2)[0]), "先后绕成圈：拦")
b2 = copy.deepcopy(b); el(b2, "LF12")["order_after"] = "LF99"
expect(any(x["path"].endswith("order_after") for x in rules(b2)[0]), "挂到不存在的事：拦")

# （三）期限
b = copy.deepcopy(B)
b["elements"].append({"id": "T01", "type": "期限", "text": "张三限李四在指定日期前还清", "due": "2024-06-15", "basis": "单方要求", "by": el(B, "LF11").get("act") or [],
                      "recs": [el(B, "LF11")["recs"][0]]})
expect(not [x for x in rules(b)[0] if x["path"].startswith(f"elements[{len(b['elements']) - 1}]")], "期限写全：过", rules(b)[0][:2])
d, r = proj(b); om = json.load(open(os.path.join(d, "取舍清单.json"), encoding="utf-8"))
expect(any(x["id"] == "T01" and "到期台账" in x["why"] for x in om), "期限不上时间轴，取舍清单写明进到期台账", "")
b["elements"][-1].pop("due"); b["elements"][-1].pop("basis")
e_ = rules(b)[0]
expect(any(x["path"].endswith(".due") for x in e_) and any(x["path"].endswith(".basis") for x in e_), "期限缺届满日、缺依据：拦", "")

# （四）外文：译文须有译者；外文日期认得出
b = copy.deepcopy(B); r0 = el(b, "LF14")["recs"][0]; r0["tr"] = "（示例译文）"
expect(any(x["rule"] == "译文" for x in rules(b)[0]), "用了译文、材料没写译者：拦")
next(m for m in b["materials"] if m["id"] == r0["d"])["translator"] = "模型译，待律师核"
expect(not [x for x in rules(b)[0] if x["rule"] == "译文"], "写了译者：过")
d, r = proj(b); cf = json.load(open(os.path.join(d, "v4-casefile.json"), encoding="utf-8"))
f14 = next((x for x in cf["facts"] if x["fid"] == "LF14"), None)
expect(f14 and "译文：（示例译文）" in f14["content"] and "译者：模型译" in f14["content"], "大事记照录原文、括注译文与译者", f14)
import re as _re
DT = _re.compile(r"\d{1,2}\s?(?:January|July|December)\s?\d{4}")
expect(bool(DT.search("Date: 20 July 2026")), "外文日期写法（20 July 2026）认得出")

# （五）未校对的识读稿
b = copy.deepcopy(B); b["coordinate"]["audience"] = ["审判人员"]
for m in b["materials"]:
    if m["id"] == "L-03": m["transcribed"] = "OCR未校对"
w = rules(b)[1]
expect(any(x["rule"] == "识读稿" for x in w), "未校对的识读稿：提醒照录以原件为准")
d, r = proj(b); om = json.load(open(os.path.join(d, "取舍清单.json"), encoding="utf-8"))
only5 = [e["id"] for e in b["elements"] if e.get("recs") and all(r_["d"] == "L-03" for r_ in e["recs"])]
expect(only5 and all(any(x["id"] == i and "识读稿" in x["why"] for x in om) for i in only5), "只出自识读稿的事不上对外的图", only5)
for m in b["materials"]:
    if m["id"] == "L-03": m["proofread"] = True
d, r = proj(b); om = json.load(open(os.path.join(d, "取舍清单.json"), encoding="utf-8"))
expect(not any("识读稿" in x["why"] for x in om), "校对过（proofread）就照常上图", "")
b["coordinate"]["audience"] = ["团队内部"]
for m in b["materials"]:
    if m["id"] == "L-03": m.pop("proofread")
d, r = proj(b); om = json.load(open(os.path.join(d, "取舍清单.json"), encoding="utf-8"))
expect(not any("识读稿" in x["why"] for x in om), "给团队内部看的图不受此限", "")
print(f"\n{len(fails)} 项未过" if fails else "\n全部通过"); sys.exit(1 if fails else 0)
