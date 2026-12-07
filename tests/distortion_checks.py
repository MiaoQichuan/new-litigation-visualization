#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""失真题库（跨模块）：体检（2026-12-04）查出的失真，修好以后每次都重跑，回退就报错。
  一、数字不拆行：各模块的换行函数（V1—V7；V8 看板交浏览器排版，不在此列），3 段带金额、日期的文字 × 112–396px 共 72 种宽度，一个数被拆到两行的次数必须为 0；
  二、删字改义须确认：时间轴大师的未上图披露，对「删一两个字、意思就变」的 10 例，必须全部列为交付前须确认。
用法：python tests/distortion_checks.py"""
import importlib.util, os, re, sys
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
SK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugins", "mqc-nlv", "skills")
fails = []
def ok(c, msg):
    print(("  OK  " if c else "  FAIL") + "  " + msg)
    if not c: fails.append(msg)
def load(mod, name):
    d = os.path.join(SK, mod, "scripts"); sys.path.insert(0, d)
    spec = importlib.util.spec_from_file_location(f"{mod}_{name}", os.path.join(d, f"{name}.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); sys.path.remove(d); return m

# 一、数字不拆行
TEXTS = ["被告于2022年6月1日向原告转账796039.55元用于支付货款", "原告共计支付工程款12,345,678.90元", "判决被告返还借款本金1500000元及利息"]
def splits(lines):
    n = 0; longest = max(len(l) for l in lines)
    for a, b in zip(lines, lines[1:]):
        ma = re.search(r"[\d.,]+$", a); mb = re.match(r"^[\d.,]+", b)
        if ma and mb and len(ma.group(0)) + len(mb.group(0)) <= longest: n += 1
    return n
def sweep(label, fn):
    bad, ex = 0, None
    for t in TEXTS:
        for w in range(112, 400, 4):
            lines = [l if isinstance(l, str) else "".join(l) for l in fn(t, w)]
            if splits(lines): bad += 1; ex = ex or " / ".join(lines)
    ok(bad == 0, f"{label}：216 种宽度拆开数字 {bad} 次" + (f"（例：{ex}）" if ex else ""))
c1 = load("mqc-litigation-visual-redraw", "common")
sweep("V1 common.wrap", lambda t, w: c1.wrap(t, 14, w))
v3 = load("mqc-legal-relation-master", "make"); sweep("V3 make.wrap", lambda t, w: v3.wrap(t, 14, w))
v4 = load("mqc-chronicle-master", "build_brief"); sweep("V4 build_brief.wrap", lambda t, w: v4.wrap(t, w, 14))
v5 = load("mqc-trial-confrontation-master", "geom"); sweep("V5 geom.wrap_w", lambda t, w: v5.wrap_w(t, w, 14))
v6 = load("mqc-legal-chart-master", "kernel"); sweep("V6 kernel.wrap", lambda t, w: v6.wrap(t, 14, w))
v7 = load("mqc-legal-courseware-master", "deck"); sweep("V7 deck._text_lines", lambda t, w: v7._text_lines(t, 14, w))
# V2 时间轴卡片正文走 geom.wrap_atomic（2026-12-06 补进题库：原来只测了它底下的 V1 common.wrap）
_v2d = os.path.join(SK, "mqc-timeline-master", "scripts"); sys.path.insert(0, _v2d)
v2 = load("mqc-timeline-master", "geom"); sweep("V2 geom.wrap_atomic", lambda t, w: v2.wrap_atomic(t, 14, w, c1.wrap, c1.text_w))
sys.path.remove(_v2d)

# 二、删字改义须确认（V2）
om = load("mqc-timeline-master", "omission")
CASES = [
 ("连词「及」", "判令被告给付欠付货款796039.55元及利息自2022年6月1日始", "给付欠付货款796039.55元利息自2022年6月1日始"),
 ("删「未」", "被告未支付第二期工程款", "被告支付第二期工程款"),
 ("删「不予」", "对原告主张的违约金不予支持", "对原告主张的违约金支持"),
 ("删主张主体", "原告主张被告已于2022年3月1日付清全部货款", "被告已于2022年3月1日付清全部货款"),
 ("删金额中的一个零", "被告向原告转账1200000元", "被告向原告转账120000元"),
 ("删日期中的一位", "双方于2021年11月5日签订补充协议", "双方于2021年1月5日签订补充协议"),
 ("删条件", "如乙方逾期交货，甲方有权解除合同", "甲方有权解除合同"),
 ("删「部分」", "法院部分支持了原告的诉讼请求", "法院支持了原告的诉讼请求"),
 ("删「尚未」", "该笔借款尚未到期", "该笔借款到期"),
 ("删「仅」", "被告仅对其中50万元承担连带保证责任", "被告对其中50万元承担连带保证责任"),
]
for name, src, head in CASES:
    rec = om.review_event("1", head, src)
    ok(bool(om.flagged([rec])), f"V2 删字改义「{name}」列为交付前须确认")
print(f"\n  {len(fails)} 项不过" if fails else "\n  全部通过"); sys.exit(1 if fails else 0)
