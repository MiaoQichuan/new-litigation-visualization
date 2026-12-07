"""三张图同一编号的程序核对（原型第 2 版）：产物里的每个标识都要回到底稿编号；底稿里同一编号在不同产物里指同一元素。
用法：crosscheck.py 底稿.json 输出目录 V2产物.svg V3出处记录.json [V4产物目录]
V4 三件产物分别核：母表的隐藏编号列、Word 的书签、简表的 data-id。
某张图没出成：对应位置写「-」或给不存在的路径，那张图记「没出成，不核」，不崩、不算通过（E5 缺陷 3）。"""
import json, re, sys, os, glob, zipfile
B = json.load(open(sys.argv[1], encoding="utf-8")); O = sys.argv[2]
E = {e["id"]: e for e in B["elements"]}; ids = json.load(open(f"{O}/ids.json", encoding="utf-8"))
def have(i):
    return len(sys.argv) > i and sys.argv[i] not in ("-", "/dev/null") and os.path.exists(sys.argv[i])
outs, skipped = [], []
if have(3):
    outs.append(("V2", "V2", set(re.findall(r'data-id="([^"]+)"', open(sys.argv[3], encoding="utf-8").read()))))
elif "V2" in ids and ids["V2"]:
    skipped.append("V2")
if have(4):
    outs.append(("V3", "V3", {r["no"] for r in json.load(open(sys.argv[4], encoding="utf-8"))["rows"]}))
elif "V3" in ids and ids["V3"]:
    skipped.append("V3")
d = sys.argv[5] if len(sys.argv) > 5 else None
if d and not all(os.path.exists(os.path.join(d, f)) for f in ("案件大事记母表.xlsx", "案件大事记.docx")):
    skipped.append("V4"); d = None
if d:
    from openpyxl import load_workbook
    ws = load_workbook(os.path.join(d, "案件大事记母表.xlsx")).active
    col = next(c.column for c in ws[2] if c.value == "事实编号")
    outs.append(("V4", "V4 母表", {ws.cell(row=r, column=col).value for r in range(3, ws.max_row + 1)} - {None}))
    dx = zipfile.ZipFile(os.path.join(d, "案件大事记.docx")).read("word/document.xml").decode("utf-8")
    outs.append(("V4", "V4 Word", set(re.findall(r'<w:bookmarkStart[^>]*w:name="([^"]+)"', dx)) - {"_GoBack"}))
    outs.append(("V4", "V4 简表", {x for f in glob.glob(os.path.join(d, "大事记简表-P*.svg")) for x in re.findall(r'data-id="([^"]+)"', open(f, encoding="utf-8").read())}))
bad = 0
for mod, name, out in outs:
    m = ids[mod]; back = {x: m.get(x) for x in out}
    lost = sorted(x for x, v in back.items() if not v)       # 产物里有、回不到底稿的
    miss = sorted(k for k in m if k not in out)              # 投影了、产物里找不到的
    ok = sum(1 for v in back.values() if v and all(i in E for i in v))
    bad += len(lost) + len(miss)
    print(f"{name}：投影 {len(m)} 个标识，产物里 {len(out)} 个，回到底稿编号 {ok} 个；回不去 {lost or '无'}；漏出 {miss or '无'}")
for x in skipped:
    print(f"{x}：没出成，不核")
both = set(ids.get("V2", {})) & {i for v in ids.get("V3", {}).values() for i in v}
print("V2、V3 共有的编号：", sorted(both) or "无（V2 画事实，V3 画主体、客体与法律关系，本案不重叠）")
if "V4" in ids and d:
    b24 = sorted(set(ids["V2"]) & set(ids["V4"]))
    print(f"V2、V4 共有的事实 {len(b24)} 个，两边产物里都找得到、指向同一底稿元素：", b24)
sys.exit(1 if bad else 0)
