# -*- coding: utf-8 -*-
"""端到端演练：用 V8 自带的虚构借贷范例（张三诉李四、王五）走一遍引擎。
「律师」的回答与「模型」的抽取都由本脚本按金标准底稿给出（模拟，不是真模型），
用来检验引擎的流程与关卡能走通；真模型实测见 E5（须预注册）。
用法：sim_lending.py [案件目录]"""
import json, os, sys, subprocess, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
GOLD = json.load(open(os.path.join(HERE, "..", "..", "examples", "lending.nlv.json"), encoding="utf-8"))
KIND = {"record": "书证", "edata": "电子数据", "statement": "陈述", "testimony": "证言"}
case = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
log = []


def nlv(*a, quiet=False):
    r = subprocess.run([sys.executable, os.path.join(HERE, "..", "scripts", "nlv.py"), *a], capture_output=True, text=True, encoding="utf-8")
    log.append((a[0], r.returncode))
    if not quiet:
        print(f"$ nlv {a[0]} {' '.join(x for x in a[2:] if len(x) < 30)}\n{(r.stdout + r.stderr).strip()[:None if os.environ.get("NLV_FULL") else 600]}\n")
    return r.returncode, r.stdout + r.stderr


nlv("init", case, "--pack", "lending", "--title", GOLD["meta"]["title"])
nlv("next", case)
nlv("said", case, "Q1", os.environ.get("SIM_Q1") or ("团队内部看" if os.environ.get("SIM_TEAM") else "给一审法官看"))
nlv("said", case, "Q2", os.environ.get("SIM_Q2", "开庭前"))
nlv("said", case, "Q3", "借款已经实际交付，李四应当还本付息，王五承担连带责任")
for _q in ("R1", "R2"):     # 给社会大众、同行看（SIM_Q1）：受限格子确认、脱敏与客户同意
    nlv("next", case, quiet=True)
    if subprocess.run([sys.executable, os.path.join(HERE, "..", "scripts", "nlv.py"), "waiting", case], capture_output=True, text=True, encoding="utf-8").stdout.strip() == _q:
        nlv("said", case, _q, "确认，要做" if _q == "R1" else "客户已同意")
nlv("said", case, "P", os.environ.get("SIM_P", "代理原告张三"))
nlv("next", case)
mats = GOLD["materials"]
tmp = tempfile.mkdtemp()
for m in mats:
    p = os.path.join(tmp, f"{m['name']}.txt")
    open(p, "w", encoding="utf-8").write("\n".join(m["lines"]) + "\n")
    nlv("add", case, p, "--as", KIND[m["kind"]], *(["--by", "模型"] if os.environ.get("SIM_MODEL_KIND") else []), quiet=True)

# 金标准底稿 → 每份材料一批：首次出现的元素放 elements，之后出现的只补记载
order = {m["id"]: i for i, m in enumerate(mats)}
lines = {m["id"]: m["lines"] for m in mats}


def lnof(d, text):
    for i, l in enumerate(lines[d]):
        if text.replace(" ", "") in l.replace(" ", ""):
            return i
    return None


def with_ln(r):
    """金标准底稿没写行号：补上。跨行的记载按 V0 核心的改法拆成几条（「跨行的事拆成几条记载」），
    日期跟着日期原文所在的那一行走。"""
    parts = [r["q"]] + list(r.get("qx", []))
    by_line = {}
    for t in parts:
        by_line.setdefault(lnof(r["d"], t), []).append(t)
    out = []
    for ln, ts in by_line.items():
        x = {k: v for k, v in r.items() if k not in ("q", "qx", "raw", "s", "e", "p", "inf", "amt")}
        x.update(ln=ln, q=ts[0], p="none")
        if len(ts) > 1:
            x["qx"] = ts[1:]
        if r.get("raw") and r["raw"].replace(" ", "") in lines[r["d"]][ln].replace(" ", ""):
            for k in ("raw", "s", "e", "p", "inf", "amt"):
                if k in r:
                    x[k] = r[k]
        elif "amt" in r and any(c.isdigit() for c in ts[0]):
            x["amt"] = r["amt"]
        out.append(x)
    return out


subs = [e for e in GOLD["elements"] if e["type"] == "主体"]
rest = [e for e in GOLD["elements"] if e["type"] != "主体"]
first = {}
for e in rest:
    ds = sorted({r["d"] for r in e.get("recs", [])}, key=order.get)
    first[e["id"]] = ds[0] if ds else mats[0]["id"]
seen = set()
for m in mats:
    els = subs if m is mats[0] else []
    add = {}
    for e in rest:
        recs = [x for r in e.get("recs", []) if r["d"] == m["id"] for x in with_ln(r)]
        if first[e["id"]] == m["id"]:
            ee = {k: v for k, v in e.items() if k != "recs"}; ee["recs"] = recs; els.append(ee); seen.add(e["id"])
        elif recs and e["id"] in seen:
            add[e["id"]] = recs
    used = {r.get("inf") for e in els for r in e.get("recs", [])} | {r.get("inf") for rs in add.values() for r in rs}
    infs = {k: v for k, v in GOLD.get("inferences", {}).items() if k in used}
    lks = GOLD.get("links", []) if m is mats[-1] else []
    p = os.path.join(tmp, f"batch-{m['id']}.json")
    json.dump({"elements": els, "add_recs": add, "inferences": infs, "links": lks}, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    nlv("next", case, quiet=True)
    rc, out = nlv("submit", case, p)
    if rc != 0:
        print("（模拟模型交回被退回，停）"); break
nlv("next", case)
nlv("said", case, "V1", "看过了，没有漏")
rc, out = nlv("next", case)
# 记载不一：引擎问哪一条就答哪一条（按 waiting），剧本里没写的一律「先不定」
D_ANS = {"D-LF03": "按银行转账回单为准", **({"D-LF09": "以答辩状为准"} if os.environ.get("SIM_TEAM") else {}), "D-LF06": "你看着办" if os.environ.get("SIM_LEAVE_D") else "先不定"}
for _ in range(20):
    w = subprocess.run([sys.executable, os.path.join(HERE, "..", "scripts", "nlv.py"), "waiting", case], capture_output=True, text=True, encoding="utf-8").stdout.strip()
    if not w.startswith("D-"):
        break
    nlv("said", case, w, D_ANS.get(w, "先不定"))
    nlv("next", case)
nlv("said", case, "K", os.environ.get("SIM_K", "不用标重点"))
nlv("next", case)
_w = subprocess.run([sys.executable, os.path.join(HERE, "..", "scripts", "nlv.py"), "waiting", case], capture_output=True, text=True, encoding="utf-8").stdout.strip()
if _w == "S":      # 重点没收（如说了三处）时引擎还在等 K，风格这时不答（引擎不收没问过的一问）
    nlv("said", case, "S", os.environ.get("SIM_STYLE", "默认"))
    nlv("next", case)
if os.environ.get("STOP_BEFORE_OK"):
    sys.exit(0)
nlv("said", case, "OK", "你看着办")          # 不是同意：引擎应当不出图
nlv("said", case, "OK", "同意，按这个出图")
nlv("next", case)
nlv("status", case)
u = [json.loads(x) for x in open(os.path.join(case, ".nlv", "用量.jsonl"), encoding="utf-8")]
print(f"命令 {len(u)} 次；交回 {sum(1 for x in u if x['action']=='submit')} 次，退回 {sum(1 for x in u if x['action']=='submit' and not x.get('ok'))} 次")
shutil.rmtree(tmp, ignore_errors=True)
