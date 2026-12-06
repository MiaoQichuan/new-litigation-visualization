# -*- coding: utf-8 -*-
"""E4（环节③输出确认、④分发生成）的测试：用虚构借贷范例端到端走一遍。"""
import os, sys, json, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
NLV = os.path.join(HERE, "..", "scripts", "nlv.py"); fails = []


def run(*a):
    r = subprocess.run([sys.executable, NLV, *a], capture_output=True, text=True, encoding="utf-8")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def st(c):
    return json.load(open(os.path.join(c, ".nlv", "state.json"), encoding="utf-8"))


def expect(cond, name, detail=""):
    print(("  OK    " if cond else "  FAIL  ") + name + ("" if cond else f"  → {str(detail)[:300]}"))
    if not cond:
        fails.append(name)


def sim(case, stop=False):
    env = dict(os.environ, **({"STOP_BEFORE_OK": "1"} if stop else {}))
    return subprocess.run([sys.executable, os.path.join(HERE, "sim_lending.py"), case], capture_output=True, text=True, encoding="utf-8", env=env)


# 1 走到方案：记载不一逐条问过律师，方案列出取舍清单
c = tempfile.mkdtemp(); r0 = sim(c, stop=True)
expect("日期记载不一" in r0.stdout and "以哪一条为准" in r0.stdout and r0.stdout.index("以哪一条为准") < r0.stdout.index("重点标出"),
       "进料后先逐条问记载不一，再问重点", r0.stdout[-500:])
rc, out = run("next", c)
expect("同意按这个方案出图吗" in out and "取舍清单" in out and "LF06" in out, "方案前问过记载不一，方案列出取舍清单", out)
expect(st(c)["decisions"] == [{"of": "LF03", "pick": 2, "by": "律师", "why": "按银行转账回单为准"}], "律师按材料名选的那一条记成裁决", st(c).get("decisions"))

# 2 「你看着办」不是同意
rc, out = run("said", c, "OK", "你看着办")
expect(rc != 0 and "没有明说同意" in out and "approval" not in st(c), "你看着办不算同意，不出图", out)
rc, out = run("said", c, "OK", "先别出，等等")
expect(rc != 0, "带「先别」的不算同意", out)

# 3 同意以后方案改了：同意作废，重新问
run("said", c, "OK", "同意")
fp1 = st(c)["approval"]["fp"]
run("said", c, "D-LF06", "以还款转账记录为准")      # 方案变了（取舍清单少一条）
# 这里是在环节④之前改的：stage 仍在 ③ 才能改；next 会发现同意作废
s_ = st(c)
expect(s_["stage"] in (3, 4), "状态正常", s_["stage"])
if s_["stage"] == 3:
    rc, out = run("next", c)
    expect("同意按这个方案出图吗" in out and fp1 not in out, "方案改过，原来的同意作废，重新问", out)
    run("said", c, "OK", "同意，出图")

# 4 出图失败要照实记：LF06 裁决后上了简表，它的事项名「第一笔还款 5 万元」被 V4 判据 X8（中英文之间不空格）拦下
rc, out = run("next", c)
s_ = st(c); led = {x["m"]: x for x in s_.get("ledger", [])}
expect(s_["stage"] == 4 and led.get("V4") and not led["V4"]["ok"] and "X8" in led["V4"]["note"],
       "模块判据不过时台账记「没出成」并写原因，不当作已出", s_.get("ledger"))
expect("没出成" in out, "律师看到的台账写明没出成", out)

# 5 完整走一遍（LF06、LF08 先不定）：三张都出，同一编号核对通过
c = tempfile.mkdtemp(); r = sim(c)
s_ = st(c)
expect(s_["stage"] == 4 and s_.get("ledger") and all(x["ok"] for x in s_["ledger"]), "同意后引擎自己出图，台账逐张记", s_.get("ledger"))
expect(s_.get("crosscheck") == "全部回到底稿编号、无漏出", "产物标识全部回到底稿编号", s_.get("crosscheck"))
expect(os.path.isfile(os.path.join(c, ".nlv", "out", "v2.svg")), "产物在引擎的目录里，不写律师的工作目录", "")

# 6 用量
u = [json.loads(x) for x in open(os.path.join(c, ".nlv", "用量.jsonl"), encoding="utf-8")]
expect(any(x["action"] == "render" for x in u), "出图记进用量", "")

print(f"\n{len(fails)} 项未过" if fails else "\n全部通过")
sys.exit(1 if fails else 0)
