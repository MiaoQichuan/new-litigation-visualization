"""版本迁移的测试（功能 2-4 验收：旧底稿自动升版，升版前后核对结果一致）。"""
import copy, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import registry as R
fails = []
def expect(c, name, d=""):
    print(("  OK    " if c else "  FAIL  ") + name + ("" if c else f"  → {str(d)[:300]}"))
    if not c: fails.append(name)
V8 = os.path.join(os.path.join(HERE, "..", "..", "skills"), "mqc-fact-chronology-master", "examples", "lending.base.json")
old = json.load(open(V8, encoding="utf-8"))
expect(R.identify(old) == "v8-base/1", "认出 V8 旧底稿")
new, path = R.upgrade(old)
expect(new["schema"] == "nlv-base/0" and path == ["v8-base/1 → nlv-base/0"], "自动升到当前版，迁移留痕", path)
v8 = R.core._v8(R.core.DEFAULT_V8)
E0, W0, _ = v8.check(old); E1, W1, _ = v8.check(R.core.to_v8(new))
expect(E0 == E1 and sorted(W0) == sorted(W1), "升版前后，同一套记载核对的错误与提醒一致", (E0, E1))
e, _ = R.core.check(new)
expect(not e, "升版后过 V0 核对", e[:2])
cur, path = R.upgrade(new)
expect(path == [] and cur is new, "当前版不再迁移")
bad = copy.deepcopy(old); bad["facts"][0]["recs"][0]["q"] += "（改）"
nb, _ = R.upgrade(bad); e, _ = R.core.check(nb)
expect(any(x["rule"] == "照录" for x in e), "旧底稿里的照录错误，升版后照样拦下（不因升版被洗掉）", e[:2])
try:
    R.upgrade({"foo": 1}); expect(False, "认不出的格式要报错")
except ValueError as ex:
    expect("认不出" in str(ex), "认不出的格式报错，不猜")
print(f"\n{len(fails)} 项未过" if fails else "\n全部通过"); sys.exit(1 if fails else 0)
