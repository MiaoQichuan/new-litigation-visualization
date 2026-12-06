#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""蕴含核对（2026-12-06，功能 3-4）：删过字、词表没拦下的事项，交模型判删后能不能由原句推出。
  一、哪几条要核：删了条件（词表认不出的说法）的要核；词表已拦下的不重复核；只删日期的不核；
  二、门：核对之前 next 停在核对、ack 不让过；
  三、判「推不出」的并进须确认，用户 ack 后才算完；全判「能推出」的不必确认；
  四、写法不对、漏判、多判、判了不在清单里的：一律按「拿不准」交用户确认，并照实报出；
  五、改了图名重出：上一次的核对作废，要重新核。
用的是虚构材料；这里检验的是关卡，模型判得准不准另由预注册的实测检验。"""
import json, os, shutil, subprocess, sys, tempfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__)); SCR = os.path.join(HERE, "..", "scripts"); PL = os.path.join(SCR, "pipeline.py")
sys.path.insert(0, SCR)
import omission as OM
fails = 0
def ok(c, m, extra=""):
    global fails
    print(("  OK  " if c else "  FAIL") + "  " + m + ("" if c else f"  → {str(extra)[-300:]}")); fails += not c
# 一、单元
r1 = OM.review_event("1", "甲公司付款", "甲公司在对方书面确认后付款")
r2 = OM.review_event("2", "乙公司付款", "乙公司在质量异议期满后付款")      # 词表认得「质量异议」
r3 = OM.review_event("3", "甲公司交付设备", "2023年3月1日，甲公司交付设备", shown_dates=["2023年3月1日"])
t = OM.entail_tasks([r1, r2, r3])
ok([x["id"] for x in t] == ["1"], "只核删过字、词表没拦下的（条件被删要核；词表拦下的、只删日期的不核）", t)
res, pr = OM.entail_ingest(t, [{"id": "1", "判断": "能推出"}, {"id": "9", "判断": "能推出"}])
ok(res["1"]["判断"] == "能推出" and any("不在要核对的清单" in p for p in pr), "清单外的判断不采用，照实报")
res, pr = OM.entail_ingest(t, [{"id": "1", "判断": "大致可以"}])
ok(res["1"]["判断"] == "拿不准" and pr, "判断写法不对 → 拿不准")
res, pr = OM.entail_ingest(t, [{"id": "1", "判断": "能推出"}, {"id": "1", "判断": "推不出", "理由": "x"}])
ok(res["1"]["判断"] == "拿不准", "同一条判两次 → 拿不准")
res, pr = OM.entail_ingest(t, "不是数组")
ok(res["1"]["判断"] == "拿不准" and OM.entail_need(res) == ["1"], "整份写坏 → 全部拿不准、交确认")
# 二到五、端到端
SENTS = ["2023年1月10日，甲公司与乙公司签订《买卖合同》。", "2023年3月1日，甲公司在对方书面确认后支付首期款。",
         "2023年5月20日，乙公司提出质量异议。", "2024年3月1日，甲公司起诉。"]
SK = [{"id": str(i + 1), "src_sids": [i], "date": dt, "raw": raw, "certainty": "exact", "kind": "occur"}
      for i, (dt, raw) in enumerate((("2023/1/10", "2023年1月10日"), ("2023/3/1", "2023年3月1日"),
                                     ("2023/5/20", "2023年5月20日"), ("2024/3/1", "2024年3月1日")))]
ITEMS = [{"id": "1", "src_sids": [0], "head": "甲公司与乙公司签订《买卖合同》"},
         {"id": "2", "src_sids": [1], "head": "甲公司支付首期款"},
         {"id": "3", "src_sids": [2], "head": "乙公司提出质量异议"},
         {"id": "4", "src_sids": [3], "head": "甲公司起诉"}]
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
def fresh():
    d = tempfile.mkdtemp(prefix="nlv-entail-")
    st = {"sentences": SENTS, "files": ["材料一.txt"], "origin": ["材料一.txt"] * 4, "cap": 60, "cap_title": 30,
          "title": "甲乙买卖合同纠纷经过", "skeleton": SK, "style": "白描", "formats": ["svg"]}
    json.dump(st, open(os.path.join(d, "state.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(ITEMS, open(os.path.join(d, "items.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return d
def run(d, *a):
    r = subprocess.run([sys.executable, PL, *a], cwd=d, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=600, env=ENV)
    return r.returncode, r.stdout + r.stderr
def put(d, ans):
    json.dump(ans, open(os.path.join(d, "entail.json"), "w", encoding="utf-8"), ensure_ascii=False)
def rv(d):
    return json.load(open(os.path.join(d, "state.json"), encoding="utf-8"))["omission_review"]
ds = []
try:
    d = fresh(); ds.append(d)
    rc, out = run(d, "render", "out.svg")
    ok(rc == 0 and "还差一步蕴含核对（1 条）" in out and "[2] 原句" in out, "出图后列出要核的事项与判法", out)
    tk = json.load(open(os.path.join(d, "entail-tasks.json"), encoding="utf-8"))
    ok([x["id"] for x in tk] == ["2"] and "书面确认" in "".join(tk[0]["删去"]), "清单文件只有删了条件的那一条", tk)
    _, nx = run(d, "next")
    ok("还差蕴含核对" in nx and "不要交付" in nx, "核对之前：next 停在核对", nx)
    rc, ak = run(d, "ack")
    ok(rc != 0 and "还差蕴含核对" in ak and not rv(d)["acked"], "核对之前：ack 不让过", ak)
    put(d, [{"id": "2", "判断": "推不出", "理由": "原句付款以对方书面确认为条件，图上读成无条件付款"}])
    rc, en = run(d, "entail", "entail.json")
    ok(rc == 0 and "交付前须请用户确认" in en and "书面确认为条件" in en and rv(d)["flagged"] == ["2"] and not rv(d)["acked"],
       "判「推不出」：并进须确认，原样列出图上、原句、理由", en)
    _, nx = run(d, "next")
    ok("ack" in nx and "不要交付" in nx, "推不出之后：next 停在用户确认", nx)
    rc, ak = run(d, "ack")
    _, nx = run(d, "next")
    ok(rc == 0 and rv(d)["acked"] and "不要交付" not in nx, "用户确认后才算完", ak + nx)
    # 全判能推出
    d2 = fresh(); ds.append(d2); run(d2, "render", "out.svg"); put(d2, [{"id": "2", "判断": "能推出"}])
    rc, en = run(d2, "entail", "entail.json")
    ok(rc == 0 and rv(d2)["acked"] and "不算验证" in en and "可以交付" in en, "全判能推出：不必确认，并写明不算验证", en)
    # 漏判
    d3 = fresh(); ds.append(d3); run(d3, "render", "out.svg"); put(d3, [])
    rc, en = run(d3, "entail", "entail.json")
    ok(rc == 0 and "没有判断" in en and rv(d3)["flagged"] == ["2"] and not rv(d3)["acked"], "漏判：按拿不准交用户确认，并报出", en)
    # 改图名重出：核对作废
    run(d2, "title", "甲乙买卖合同纠纷经过（二）"); rc, out = run(d2, "render", "out.svg")
    ok("还差一步蕴含核对" in out and not rv(d2)["entail"]["done"], "改了图名重出：上一次的核对作废，要重核", out)
    # 没删字的图：不多一步
    d4 = fresh(); ds.append(d4)
    it = json.load(open(os.path.join(d4, "items.json"), encoding="utf-8")); it[1]["head"] = "甲公司在对方书面确认后支付首期款"
    json.dump(it, open(os.path.join(d4, "items.json"), "w", encoding="utf-8"), ensure_ascii=False)
    rc, out = run(d4, "render", "out.svg")
    ok(rc == 0 and "蕴含核对" not in out and rv(d4)["acked"] and not os.path.exists(os.path.join(d4, "entail-tasks.json")),
       "原句完整上图：不多一步、不写清单", out)
finally:
    for x in ds:
        shutil.rmtree(x, ignore_errors=True)
print("\n  全部通过" if not fails else f"\n  {fails} 项不过"); sys.exit(1 if fails else 0)
