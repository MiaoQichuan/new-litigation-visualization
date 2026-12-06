#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从底稿出图：一份底稿 → 各模块的图 → 同一编号核对。

    python scripts/draw.py 底稿.json 输出目录 [--modules V2,V3,V4,V1,V5,V6,V8,V7]

不写 --modules 就出 V2 时间轴、V3 法律关系图、V4 大事记简表。
每个模块的图都由该模块自己的脚本画（本脚本只做投影与调度，不另画一份）；
出图后核对图上每个元素回得到底稿编号、投影了的都在图上（同一编号核对）。
底稿先过核对器：有错误就不出图，照实列出错误与改法。
各模块原来的入口不变，照旧可以单独用。"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.environ.get("NLV_SKILLS", os.path.normpath(os.path.join(HERE, "..", "..", "skills")))
ALL = ("V2", "V3", "V4", "V1", "V5", "V6", "V8", "V7")
NAMES = {"V1": "法律关系图（Graphviz 画法）", "V2": "时间轴", "V3": "法律关系图", "V4": "大事记简表", "V5": "庭审对抗图",
         "V6": "本金去向图", "V7": "课件", "V8": "案件看板"}


def sh(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main(argv):
    for s_ in (sys.stdout, sys.stderr):
        try:
            s_.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if len(argv) < 2 or {"-h", "--help"} & set(argv):
        print(__doc__.strip()); return 0 if argv else 2
    bp, out = os.path.abspath(argv[0]), os.path.abspath(argv[1])
    want = ["V2", "V3", "V4"]
    if "--modules" in argv:
        k = argv.index("--modules")
        want = [m.strip().upper() for m in (argv[k + 1] if k + 1 < len(argv) else "").replace("，", ",").split(",") if m.strip()]
        bad = [m for m in want if m not in ALL]
        if bad or not want:
            print(f"认不出的模块：{'、'.join(bad) or '（空）'}。可选：{'、'.join(ALL)}"); return 2
    sys.path.insert(0, HERE)
    import core
    B = json.load(open(bp, encoding="utf-8-sig"))
    errs, warns = core.check(B)
    if errs:
        print(f"底稿核对有 {len(errs)} 处错误，不出图：")
        for e in errs[:20]:
            print(f"  {e['path']}｜{e['rule']}｜{e['msg']}｜改法：{e['fix']}")
        return 1
    os.makedirs(out, exist_ok=True)
    led = []
    if {"V2", "V3", "V4"} & set(want):
        rc, o = sh([sys.executable, os.path.join(HERE, "project.py"), bp, out])
        if rc != 0:
            print("投影没成：" + o.strip()[-300:]); return 1
    more = [m for m in ("V5", "V8", "V1", "V6") if m in want]
    if more:
        sh([sys.executable, os.path.join(HERE, "project_more.py"), bp, out, *more])
    if "V2" in want:
        r, o = sh([sys.executable, f"{SK}/mqc-timeline-master/scripts/render_figure.py", f"{out}/v2-map.json", f"{out}/v2.svg"])
        led.append(("V2", r == 0 and os.path.isfile(f"{out}/v2.svg"), o))
    if "V3" in want:
        if os.path.isfile(f"{out}/v3-relations.json"):
            r, o = sh([sys.executable, f"{SK}/mqc-legal-relation-master/scripts/make.py", f"{out}/v3-relations.json", "--out", f"{out}/v3",
                       "--choice", f"{out}/v3-choice.json"])
            led.append(("V3", r == 0, o))
        else:
            led.append(("V3", False, "底稿里的法律关系不足，没有投影关系图（见取舍清单）"))
    if "V4" in want:
        r, o = sh([sys.executable, f"{SK}/mqc-chronicle-master/scripts/pipeline.py", "v4-casefile.json", "v4-sources.json", "v4"], cwd=out)
        led.append(("V4", r == 0, o))
    if "V1" in want and os.path.isfile(f"{out}/v1-relationship.json"):
        r, o = sh([sys.executable, "scripts/render.py", f"{out}/v1-relationship.json", f"{out}/v1"], cwd=f"{SK}/mqc-litigation-visual-redraw")
        led.append(("V1", r == 0 and os.path.isfile(f"{out}/v1.svg"), o))
    if "V5" in want and os.path.isfile(f"{out}/v5-case.json"):
        r, o = sh([sys.executable, "scripts/pipeline.py", f"{out}/v5-case.json", f"{out}/v5", "1,2"], cwd=f"{SK}/mqc-trial-confrontation-master")
        led.append(("V5", r == 0, o))
    if "V6" in want and os.path.isfile(f"{out}/v6-waterfall.json"):
        style = B.get("style") if B.get("style") in ("奇川风", "歸藏风") else None
        r, o = sh([sys.executable, "scripts/make.py", f"{out}/v6-waterfall.json", "-o", f"{out}/v6", *(["--style", style] if style else [])],
                  cwd=f"{SK}/mqc-legal-chart-master")
        led.append(("V6", r == 0, o))
    if "V8" in want and os.path.isfile(f"{out}/v8-base.json"):
        r, o = sh([sys.executable, f"{SK}/mqc-fact-chronology-master/scripts/build_page.py", f"{out}/v8-base.json", "-o", f"{out}/v8.html"])
        led.append(("V8", r == 0, o))
    if "V7" in want:
        sh([sys.executable, os.path.join(HERE, "project_more.py"), bp, out, "V7"])
        if os.path.isdir(f"{out}/v7"):
            r, o = sh([sys.executable, "scripts/build.py", f"{out}/v7", "--notes", "-o", f"{out}/v7/课件.pptx"], cwd=f"{SK}/mqc-legal-courseware-master")
            led.append(("V7", r == 0, o))
    for m in want:
        if m not in {x[0] for x in led}:
            led.append((m, False, "底稿里没有这张图要的内容，没有投影（见取舍清单）"))
    ok = {m for m, k, _ in led if k}
    print("出图：")
    for m, k, o in led:
        print(f"  {m} {NAMES[m]}：{'出成' if k else '没出成——' + (o.strip().splitlines() or [''])[-1][:120]}")
    # 同一编号核对
    cc_ok = True
    if {"V2", "V3", "V4"} & ok:
        tr = [f for f in os.listdir(f"{out}/v3") if f.endswith("-trace.json")] if os.path.isdir(f"{out}/v3") else []
        rc, o = sh([sys.executable, os.path.join(HERE, "crosscheck.py"), bp, out,
                    f"{out}/v2.svg" if "V2" in ok else "-", f"{out}/v3/{tr[0]}" if "V3" in ok and tr else "-",
                    f"{out}/v4" if "V4" in ok else "-"])
        cc_ok &= rc == 0 and not re.search(r"回不去 \[|漏出 \[", o)
        print(o.strip())
    if ok & {"V1", "V5", "V6", "V7", "V8"}:
        rc, o = sh([sys.executable, os.path.join(HERE, "crosscheck_more.py"), bp, out])
        cc_ok &= rc == 0 and not re.search(r"回不去 \[|漏出 \[", o)
        print(o.strip())
    if os.path.isfile(f"{out}/取舍清单.json"):
        om = json.load(open(f"{out}/取舍清单.json", encoding="utf-8"))
        if om:
            print(f"取舍清单：{len(om)} 条没上图，原因写在 取舍清单.json")
    if warns:
        print(f"底稿提醒 {len(warns)} 条（不阻断出图），用 core.py 看明细")
    print("同一编号核对：" + ("全部回到底稿编号、无漏出" if cc_ok else "未通过，见上"))
    return 0 if cc_ok and all(k for _, k, _ in led) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
