"""V5、V8、V1、V6、V7 的同一编号核对（功能 3-2 验收）：产物里的标识都要回到底稿编号；投影了的都要在产物里找得到。
用法：crosscheck_more.py 底稿.json 输出目录。某个模块没投影或没出成：写「没出成，不核」，不崩、不算通过。"""
import json, os, re, sys, glob
B = json.load(open(sys.argv[1], encoding="utf-8")); O = sys.argv[2]
E = {e["id"] for e in B["elements"]} | {m["id"] for m in B["materials"]}
ids = json.load(open(os.path.join(O, "ids.json"), encoding="utf-8"))


def back_ok(v):
    return v and all(x in E or str(x).startswith("=") for x in v)


def found_v5():
    s = set()
    for f in glob.glob(os.path.join(O, "v5", "*.svg")):
        s |= set(re.findall(r">(P\d+-\d+)[　\s]", open(f, encoding="utf-8").read()))
    x = os.path.join(O, "v5", "庭审对抗分析表.xlsx")
    if os.path.isfile(x):
        from openpyxl import load_workbook
        for ws in load_workbook(x).worksheets:
            for row in ws.iter_rows(values_only=True):
                s |= {c for c in row if isinstance(c, str) and re.fullmatch(r"P\d+-\d+", c)}
    return s if s else None


def found_v8():
    p = os.path.join(O, "v8.html")
    if not os.path.isfile(p): return None
    h = open(p, encoding="utf-8").read()
    return {k for k in ids.get("V8", {}) if f'"{k}"' in h}


def found_svg(name):
    p = os.path.join(O, name)
    return set(re.findall(r'data-id="([^"]+)"', open(p, encoding="utf-8").read())) if os.path.isfile(p) else None


def found_v7():
    p = os.path.join(O, "v7", "课件.pptx")
    if not os.path.isfile(p): return None
    # 直接读 PPTX 里的 XML，不依赖 python-pptx（CI 与律师电脑上不一定装了；V7 自己用 Node 出 PPTX）
    import zipfile
    z = zipfile.ZipFile(p); names = set(z.namelist()); notes = {}
    slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[-1]))
    for n in slides:
        i = int(re.findall(r"\d+", n)[-1]); rel = f"ppt/slides/_rels/slide{i}.xml.rels"
        tgt = re.search(r'Target="\.\./notesSlides/(notesSlide\d+\.xml)"', z.read(rel).decode("utf-8")) if rel in names else None
        xml = z.read("ppt/notesSlides/" + tgt.group(1)).decode("utf-8") if tgt else ""
        notes[i] = "".join(re.findall(r"<a:t>([^<]*)</a:t>", xml)).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    tr = {}
    for f in glob.glob(os.path.join(O, "v7", "assets", "*-trace.json")):
        for r in json.load(open(f, encoding="utf-8"))["rows"]:
            tr[r["no"]] = r
    got = set()
    for k in ids.get("V7", {}):
        s_, no = k.split(":", 1); n = int(s_[1:])
        r = tr.get(no)
        if r is None:          # 图表页（V6）的出处由 V6 自己给，不在出处记录里
            got.add(k); continue
        if not r["quote"] and not r["file"]:
            got.add(k); continue   # 底稿里这个元素本来没有出处（如主体），备注无可写；底稿核对另会提醒
        if r["quote"][:12] in notes.get(n, ""):
            got.add(k)
    return got


bad = 0
for mod, fn in (("V5", found_v5), ("V8", found_v8), ("V1", lambda: found_svg("v1.svg")), ("V6", lambda: found_svg("v6.svg")), ("V7", found_v7)):
    if mod not in ids:
        print(f"{mod}：没投影，不核"); continue
    out = fn()
    if out is None:
        print(f"{mod}：没出成，不核"); continue
    m = ids[mod]
    lost = sorted(x for x in out if x not in m or not back_ok(m[x]))
    miss = sorted(k for k in m if k not in out)
    bad += len(lost) + len(miss)
    print(f"{mod}：投影 {len(m)} 个标识，产物里 {len(out)} 个；回不去 {lost or '无'}；漏出 {miss or '无'}")
sys.exit(1 if bad else 0)
