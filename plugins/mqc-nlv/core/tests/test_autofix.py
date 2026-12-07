"""修错前置（2-2）的测试：只修不改意思的机械错误并留痕；改了字的不修，交给校验退回。"""
import copy, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import autofix as A
import core
B = json.load(open(os.path.join(HERE, "..", "examples", "lending.nlv.json"), encoding="utf-8"))
fails = []
def expect(c, n, d=""):
    print(("  OK    " if c else "  FAIL  ") + n + ("" if c else f"  → {str(d)[:200]}"))
    if not c: fails.append(n)
f = next(e for e in B["elements"] if e["id"] == "LF01"); q0 = f["recs"][0]["q"]
b = copy.deepcopy(B); r = next(e for e in b["elements"] if e["id"] == "LF01")["recs"][0]
r["q"] = q0[:3] + " " + q0[3:]
b2, log = A.fix(b); r2 = next(e for e in b2["elements"] if e["id"] == "LF01")["recs"][0]
expect(r2["q"] == q0 and any(x["rule"] == "照录空白与全半角" for x in log), "引语里多了空格：换回原文那一段，留痕", log[:2])
b = copy.deepcopy(B); r = next(e for e in b["elements"] if e["id"] == "LF01")["recs"][0]
r["q"] = q0.replace("2023", "２０２３")
b2, log = A.fix(b); expect(next(e for e in b2["elements"] if e["id"] == "LF01")["recs"][0]["q"] == q0, "全角数字：换回原文", log[:2])
b = copy.deepcopy(B); r = next(e for e in b["elements"] if e["id"] == "LF01")["recs"][0]
s0 = r["s"]; y, m, d = s0.split("-"); r["s"] = f"{y}/{int(m)}/{int(d)}"
b2, log = A.fix(b); expect(next(e for e in b2["elements"] if e["id"] == "LF01")["recs"][0]["s"] == s0, "日期写成 2023/3/1：改成 2023-03-01", log[:2])
b = copy.deepcopy(B); r = next(e for e in b["elements"] if e["id"] == "LF01")["recs"][0]
r["q"] = q0.replace("李四", "李五")
b2, log = A.fix(b); e, _ = core.check(b2)
expect(next(x for x in b2["elements"] if x["id"] == "LF01")["recs"][0]["q"] == r["q"] and any(x["rule"] == "照录" for x in e), "改了字的不修，校验照样退回", log[:2])
b2, log = A.fix(copy.deepcopy(B)); e, _ = core.check(b2)
expect(not e, "好底稿修完仍是好底稿", e[:2])
# 格式宽容（2-3）
b = copy.deepcopy(B); r = next(e for e in b["elements"] if e["id"] == "LF01")["recs"][0]
had_raw = bool(r.get("raw")); p0 = r.pop("p", None)
b2, log = A.fix(b); r2 = next(e for e in b2["elements"] if e["id"] == "LF01")["recs"][0]
expect(not had_raw or (r2.get("p") == p0 and any(x["rule"] == "按日期原文补精度" for x in log)), "没写精度、日期原文对得上：按原文补，留痕", (p0, r2.get("p")))
b = copy.deepcopy(B); r = next(e for e in b["elements"] if e["id"] == "LF01")["recs"][0]; r.pop("p", None); r.pop("raw", None)
b2, log = A.fix(b)
expect("p" not in next(e for e in b2["elements"] if e["id"] == "LF01")["recs"][0], "没写精度、也没有日期原文：不补，不猜", log[:2])
expect(A.fix_amt("50万") == 500000 and A.fix_amt("480,000.00元") == 480000 and A.fix_amt("¥1,234.5") == 1234.5, "金额文字换算成数")
expect(A.fix_amt("50万", "万元") == 50 and A.fix_amt("480,000元", "万元") == 48, "底稿单位是万元：按万元换算")
expect(A.fix_amt("五十万") is None and A.fix_amt("约50万") is None, "汉字数字、带「约」的金额不动")
b = copy.deepcopy(B); e_ = next(e for e in b["elements"] if e.get("type") == "主体"); e_["by"] = "张三"
b2, log = A.fix(b)
expect(next(x for x in b2["elements"] if x["id"] == e_["id"])["by"] == ["张三"], "by 写成字符串：包成数组", log[-1:])

b = copy.deepcopy(B); _f = next(e for e in b["elements"] if e.get("type") == "事实" and e.get("recs"))
_f["recs"][0].update(p="year", s="2019", raw="2019年")
b2, log = A.fix(b); _r = next(x for x in b2["elements"] if x["id"] == _f["id"])["recs"][0]
expect(_r.get("p") == "none" and "s" not in _r and _r.get("raw") == "2019年" and any(x["rule"] == "只到年份按不确定" for x in log),
       "只到年份的日期（p: year）：改为 p: none，原文留在 raw，留痕", _r)
# 9（精修 12-07）日期原文不在引语里：那一行只有这一个日期才补进 qx，两个以上日期的不补
_b = dict(materials=[dict(id="M1", lines=["3/3 16:20 李四：钱收到了，谢谢", "6月1日发消息，请于6月15日前还款"])],
          elements=[dict(id="F1", type="事实", recs=[dict(d="M1", ln=0, q="钱收到了", raw="3/3 16:20")]),
                    dict(id="F2", type="事实", recs=[dict(d="M1", ln=1, q="请于6月15日前还款", raw="6月1日")])])
_f, _log = A.fix(_b)
expect(_f["elements"][0]["recs"][0].get("qx") == ["钱收到了", "3/3 16:20"] and "qx" not in _f["elements"][1]["recs"][0]
       and any(x["rule"] == "补日期原文为内容引语" for x in _log),
       "日期原文不在引语里：那一行只有这一个日期，补进内容引语（q 仍是第一段）；一行两个日期的不补", (_f["elements"][0]["recs"][0], _f["elements"][1]["recs"][0]))
print(f"\n{len(fails)} 项未过" if fails else "\n全部通过"); sys.exit(1 if fails else 0)
