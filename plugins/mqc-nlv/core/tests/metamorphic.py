"""变形测试（功能 2-5 第三项；验证清单 2.3）：随机改动好底稿上千次——
  改坏的（照录改一个字、行号指错、引用不存在的主体、删掉被引用的材料、日期改成不存在的日子）必须被拦下；
  等价改写的（元素次序打乱、字段次序打乱）必须不报错；
  机械错误（引语里插空格、日期写成 2023/3/1）经修错前置（autofix）后必须不报错，且修改留痕。
用法：metamorphic.py [次数，默认 1000]"""
import copy, json, os, random, sys
V0 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
sys.path.insert(0, V0); import core
import autofix
B = json.load(open(os.path.join(V0, "..", "examples", "lending.nlv.json"), encoding="utf-8"))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
rnd = random.Random(20261206)
facts = [i for i, e in enumerate(B["elements"]) if e["type"] == "事实" and e.get("recs")]
CH = "甲乙丙丁零壹贰叁"


def pick_rec(b):
    i = rnd.choice(facts); e = b["elements"][i]; j = rnd.randrange(len(e["recs"])); return i, j, e["recs"][j]


def bad_char(b):
    i, j, r = pick_rec(b); q = r["q"]; k = rnd.randrange(len(q) + 1)
    c = rnd.choice([x for x in CH if x not in q[k - 1:k + 1]]); r["q"] = q[:k] + c + q[k:]; return "照录"
def bad_ln(b):
    i, j, r = pick_rec(b); L = next(m for m in b["materials"] if m["id"] == r["d"])["lines"]
    others = [n for n, x in enumerate(L) if core.re.sub(r"\s", "", r["q"]) not in core.re.sub(r"\s", "", x)]
    if "ln" not in r or not others: return False
    r["ln"] = rnd.choice(others); return "照录"
def bad_act(b):
    i = rnd.choice(facts); b["elements"][i]["act"] = ["A99"]; return "引用"
def bad_mat(b):
    i, j, r = pick_rec(b); b["materials"] = [m for m in b["materials"] if m["id"] != r["d"]]; return None   # 任何一条错误都算拦下
def bad_date(b):
    i, j, r = pick_rec(b)
    if not r.get("s"): return False
    r["s"] = r["s"][:5] + "13" + r["s"][7:]; return None


def eq_shuffle(b): rnd.shuffle(b["elements"])
def eq_keys(b):
    for e in b["elements"]:
        ks = list(e.items()); rnd.shuffle(ks); e.clear(); e.update(ks)
def mech_space(b):
    i, j, r = pick_rec(b); q = r["q"]; k = rnd.randrange(1, len(q)); r["q"] = q[:k] + " " + q[k:]
def mech_date(b):
    i, j, r = pick_rec(b)
    if r.get("s") and len(r["s"]) == 10:
        y, m, d = r["s"].split("-"); r["s"] = f"{y}/{int(m)}/{int(d)}"


BAD = [bad_char, bad_ln, bad_act, bad_mat, bad_date]; EQ = [eq_shuffle, eq_keys, mech_space, mech_date]
base_err = len(core.check(copy.deepcopy(B))[0])
assert base_err == 0
miss, false_pos, n_bad, n_eq = [], [], 0, 0
for t in range(N):
    b = copy.deepcopy(B)
    if t % 2 == 0:
        f = rnd.choice(BAD); want = f(b)
        if want is False: continue
        n_bad += 1; e, _ = core.check(b)
        hit = [x for x in e if (want is None or x["rule"] == want)]
        if not hit: miss.append((f.__name__, t))
    else:
        f = rnd.choice(EQ); f(b); n_eq += 1
        b, log = autofix.fix(b)
        if f.__name__.startswith("mech") and not log: false_pos.append((f.__name__, t, "修错前置", "没有留痕")); continue
        e, _ = core.check(b)
        if e: false_pos.append((f.__name__, t, e[0]["rule"], e[0]["msg"][:60]))
print(f"改坏 {n_bad} 次，漏拦 {len(miss)}；等价改写 {n_eq} 次，误报 {len(false_pos)}")
for x in miss[:5]: print("  漏拦", x)
for x in false_pos[:5]: print("  误报", x)
sys.exit(1 if miss or false_pos else 0)
