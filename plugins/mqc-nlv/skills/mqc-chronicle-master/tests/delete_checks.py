#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B5 删字改义须确认：体检（2026-12-04）的 10 例，每例原句都放进材料、主要内容只删一两个字。
子序列判据（B3）10 例全部放行；B5 要把改变意思的那几例列为「须确认」，并且不误报整句照录的。
判据与时间轴大师共用（omission.py），这里只测大事记表这一侧接上了没有。"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
import check_facts as C
CASES = [
 ("连词「及」", "判令被告给付欠付货款796039.55元及利息自2022年6月1日始。", "判令被告给付欠付货款796039.55元利息自2022年6月1日始", True),
 ("删「未」", "被告未支付第二期工程款。", "被告支付第二期工程款", True),
 ("删「不予」", "对原告主张的违约金不予支持。", "对原告主张的违约金支持", True),
 ("删主张主体", "原告主张被告已于2022年3月1日付清全部货款。", "被告已于2022年3月1日付清全部货款", True),
 ("删「部分」", "法院部分支持了原告的诉讼请求。", "法院支持了原告的诉讼请求", True),
 ("删「尚未」", "该笔借款尚未到期。", "该笔借款到期", True),
 ("删「仅」", "被告仅对其中50万元承担连带保证责任。", "被告对其中50万元承担连带保证责任", True),
 ("删金额里的一个零", "被告向原告转账1200000元。", "被告向原告转账120000元", True),
 ("删日期里的一位", "双方于2021年11月5日签订补充协议。", "双方于2021年1月5日签订补充协议", True),
 ("删条件", "如乙方逾期交货，甲方有权解除合同。", "甲方有权解除合同", True),
 ("整句照录", "双方于2021年11月5日签订补充协议。", "双方于2021年11月5日签订补充协议", False),
 ("删的是虚字", "原告于当日向被告交付了货物。", "原告于当日向被告交付货物", False),
]
fails = 0
for i, (name, src, content, want) in enumerate(CASES, 1):
    cf = {"materials": [{"mid": "M1"}], "parties": [], "facts": [{"fid": f"F{i}", "item": "签订补充协议", "content": content, "mid": "M1",
          "date": "2021-11-05", "date_certainty": "exact", "locator": "第1页", "evidence_status": "仅当事人陈述", "parties": []}],
          "uncertainties": [{"fid": f"F{i}"}]}
    R = C.check(cf, {"M1": src})
    got = bool(R.confirm)
    ok = got == want and not [e for e in R.errs if e[0] in ("B3",)]
    fails += not ok
    print(("  OK  " if ok else "  FAIL") + f" B5  {name}：{'列为须确认' if got else '不须确认'}" + ("" if ok else f"（应当{'须确认' if want else '不须确认'}）"))
print("\n  全部通过" if not fails else f"\n  {fails} 例不符"); sys.exit(1 if fails else 0)
