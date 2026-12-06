#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""蕴含核对（2026-12-06，功能 3-4）：大事记表的主要内容删过字、词表没拦下的，交模型判删后能不能由原句推出。
规矩与时间轴大师同一份（omission.py）。这里测大事记表这一侧接上了没有：
  一、词表拦下的（删「未」）不进蕴含核对；删了词表认不出的条件，进；整句照录的不进；
  二、没给判断：列为待核，不当作核过；
  三、判「推不出」「拿不准」：列入须律师确认；判「能推出」：不列，写明不算验证；漏判按拿不准；
  四、命令行 --entail 接得上。"""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
import check_facts as C
fails = 0
def ok(c, m, extra=""):
    global fails
    print(("  OK  " if c else "  FAIL") + "  " + m + ("" if c else f"  → {str(extra)[-300:]}")); fails += not c
def cf(content):
    return {"materials": [{"mid": "M1"}], "parties": [], "facts": [{"fid": "F1", "item": "支付首期款", "content": content, "mid": "M1",
            "date": "2023-03-01", "date_certainty": "exact", "locator": "第1页", "evidence_status": "仅当事人陈述", "parties": []}]}
SRC = {"M1": "2023年3月1日，甲公司在对方书面确认后支付首期款。"}
R = C.check(cf("甲公司支付首期款"), SRC)
ok(len(R.entail_tasks) == 1 and not R.confirm and "书面确认" in "".join(R.entail_tasks[0]["删去"]), "删了词表认不出的条件：进蕴含核对", R.entail_tasks)
R2 = C.check(cf("被告支付第二期工程款"), {"M1": "被告未支付第二期工程款。"})
ok(R2.confirm and not R2.entail_tasks, "词表拦下的（删「未」）：直接须确认，不再进蕴含核对")
R3 = C.check(cf("2023年3月1日，甲公司在对方书面确认后支付首期款"), SRC)
ok(not R3.entail_tasks and not R3.confirm, "整句照录：不进")
R4 = C.check(cf("甲公司支付首期款"), SRC, [{"id": "F1", "判断": "推不出", "理由": "付款以书面确认为条件"}])
ok(len(R4.confirm) == 1 and R4.confirm[0][1] == "蕴含核对" and "书面确认为条件" in R4.confirm[0][2] and not R4.entail_tasks,
   "判推不出：列入须律师确认，带理由", R4.confirm)
R5 = C.check(cf("甲公司支付首期款"), SRC, [{"id": "F1", "判断": "能推出"}])
ok(not R5.confirm and not R5.entail_tasks, "判能推出：不列")
R6 = C.check(cf("甲公司支付首期款"), SRC, [])
ok(len(R6.confirm) == 1 and any("没有判断" in u for u in R6.unchecked), "漏判：按拿不准列入须确认，并报出")
d = tempfile.mkdtemp()
for n, o in (("cf.json", cf("甲公司支付首期款")), ("src.json", SRC), ("e.json", [{"id": "F1", "判断": "拿不准", "理由": "要看合同"}])):
    json.dump(o, open(os.path.join(d, n), "w", encoding="utf-8"), ensure_ascii=False)
CF = os.path.join(HERE, "..", "scripts", "check_facts.py")
r = subprocess.run([sys.executable, CF, os.path.join(d, "cf.json"), os.path.join(d, "src.json")], capture_output=True, text=True, encoding="utf-8")
ok("待核 蕴含" in r.stdout and "表上" in r.stdout and "--entail" in r.stdout, "命令行：没给判断时列为待核，说怎么补", r.stdout)
r = subprocess.run([sys.executable, CF, os.path.join(d, "cf.json"), os.path.join(d, "src.json"), "--entail", os.path.join(d, "e.json")],
                   capture_output=True, text=True, encoding="utf-8")
ok("须确认 B5  F1" in r.stdout and "拿不准" in r.stdout and "不算验证" in r.stdout, "命令行 --entail：拿不准列入须确认", r.stdout)
print("\n  全部通过" if not fails else f"\n  {fails} 项不过"); sys.exit(1 if fails else 0)
