# -*- coding: utf-8 -*-
"""画案（NLV Studio）接真实模块时实测出的三处毛病，固化成守卫（2026-12-21）。

1. 歸藏风编号型：重点卡与重点圆点必须是克莱因蓝，其余圆点不得是蓝色。
   旧代码把重点画成深灰、普通圆点画成蓝色，与「蓝只给重点」正好相反。
2. 歸藏风：内容底与交付画框的白底不得盖在点阵纸上（除最外层纸色外，不许再有铺满的白底）。
3. 日期型：长图名必须折行，每一行都落在画布宽度之内；短图名的输出一个字节都不变。
4. 歸藏风：折成几行的图名，几行同一字号，不放大到压行。
所有示例均为虚构。
"""
import contextlib, io, os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SC = os.path.join(HERE, "..", "scripts")
V1 = os.path.join(HERE, "..", "..", "mqc-litigation-visual-redraw", "scripts")
sys.path[:0] = [SC, V1]
import render_figure, render_dated_v2  # noqa: E402
import render as R  # noqa: E402
from common import text_w  # noqa: E402

IKB = "#002FA7"
LONG = "甲先后三次向乙转账，共计 345,000 元，每笔均有银行流水；乙当庭认可第一、第三笔。"
EV = [("1", "2023/3/1", "2023.03.01", "甲向乙转账，交付第一笔借款"),
      ("2", "2023/6/16", "2023.06.16", "甲向乙转账，交付第二笔借款"),
      ("3", "2023/9/10", "2023.09.10", "甲向乙转账，交付第三笔借款"),
      ("4", "2023/12/1", "2023.12.01", "乙向甲还款"),
      ("5", "2024/3/1", "2024.03.01", "乙向甲转入，摘要为利息"),
      ("6", "2024/5/10", "2024.05.10", "甲起诉")]


def _map(title, emph=None, ids=None, layout="numbered_point_timeline"):
    evs = [{"id": i, "unit_type": "event", "quote_depth": 0,
            "time": {"certainty": "exact", "origin": "extracted", "kind": "occur", "raw": d, "date": d, "date_text": t},
            "head": h, "head_short": h, **({"emphasis": True} if i == emph else {})}
           for (i, d, t, h) in EV if not ids or i in ids]
    return {"schema_version": 2, "diagram_type": "timeline", "title_text": title, "layout": layout,
            "medium": "a4_portrait", "axis": {"mode": "equidistant", "unit": "month"}, "source_block": "虚构",
            "events": evs, "provenance": {"text_policy": "verbatim-condensed", "source_block": "虚构"}}


def _deliver(m):
    with tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO()):
        out = os.path.join(td, "f.svg")
        kind = render_figure.deliver(m, out)[0]
        return kind, open(out, encoding="utf-8").read()


def check_numbered_guizang():
    kind, svg = _deliver(_map("借款时间轴", emph="3"))
    g = R.to_guizang(svg, layout="numbered_point_timeline")
    dots = re.findall(r'<circle\b[^>]*data-role="node"[^>]*data-id="(\w+)"[^>]*fill="([^"]+)"', g)
    bad = [i for i, f in dots if (f.upper() == IKB) != (i == "3")]
    card_blue = bool(re.search(r'<rect\b[^>]*fill="' + IKB + '"', g))
    msgs = []
    if not dots: msgs.append("没认出圆点")
    if bad: msgs.append(f"圆点颜色不对：{bad}（重点应为蓝、其余不得为蓝）")
    if not card_blue: msgs.append("重点卡不是克莱因蓝实底")
    return msgs


def check_no_white_sheet():
    kind, svg = _deliver(_map("借款时间轴", ids={"1", "2", "3"}))
    g = R.to_guizang(svg, layout="dated_point_timeline")
    sheets = re.findall(r'<rect (?:data-role="canvas-bg" )?width="[\d.]+" height="[\d.]+" fill="#FFFFFF"/>', g)
    return [f"点阵纸上仍有 {len(sheets)} 块铺满的白底"] if sheets else []


def check_dated_title():
    msgs = []
    m = _map(LONG, ids={"1", "2", "3"}, layout="dated_point_timeline")
    with contextlib.redirect_stdout(io.StringIO()):
        svg = render_dated_v2.render(m)[0]
    W = float(re.search(r'<svg[^>]*width="([\d.]+)"', svg).group(1))
    lines = re.findall(r'<text data-role="title"[^>]*font-size="([\d.]+)"[^>]*>([^<]*)</text>', svg)
    if len(lines) < 2: msgs.append("长图名没有折行")
    for fs, t in lines:
        if text_w(t, float(fs)) > W - 40: msgs.append(f"图名一行超出画布：{t}")
    if "".join(t for _, t in lines).replace(" ", "") != LONG.replace(" ", ""):
        msgs.append("折行改动了图名的字")
    return msgs


def check_guizang_title_lines():
    """歸藏风：折成几行的图名，几行同一字号、不压在一起。"""
    m = _map(LONG, ids={"1", "2", "3"}, layout="dated_point_timeline")
    with contextlib.redirect_stdout(io.StringIO()):
        svg = render_dated_v2.render(m)[0]
        g = R.to_guizang(svg, layout="dated_point_timeline")
    t = re.findall(r'<text data-role="title"[^>]*\by="([\d.]+)"[^>]*font-size="([\d.]+)"', g)
    msgs = []
    if len({fs for _, fs in t}) > 1: msgs.append(f"几行图名字号不一：{[fs for _, fs in t]}")
    ys = sorted(float(y) for y, _ in t)
    if t and any(b - a < float(t[0][1]) * 1.05 for a, b in zip(ys, ys[1:])): msgs.append("两行图名压在一起")
    return msgs


def main():
    # 中文 Windows 控制台默认 GBK：输出固定成 UTF-8（CONTRIBUTING 第 7 条），否则父进程按 UTF-8 读回来是乱码
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    fails = 0
    for name, fn in [("歸藏风编号型：蓝只给重点", check_numbered_guizang),
                     ("歸藏风：点阵纸上不铺白底", check_no_white_sheet),
                     ("日期型：长图名折行且不出画布", check_dated_title),
                     ("歸藏风：折行图名同一字号、不压行", check_guizang_title_lines)]:
        msgs = fn()
        print(("  OK   " if not msgs else "  FAIL ") + name + ("" if not msgs else "：" + "；".join(msgs)))
        fails += bool(msgs)
    print("全部通过" if not fails else f"{fails} 项没过")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
