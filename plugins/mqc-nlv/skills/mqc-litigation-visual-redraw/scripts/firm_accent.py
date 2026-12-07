# -*- coding: utf-8 -*-
"""自定义风格（2026-12-06）：重音换成主色，其余照基础风格。

风格文件就是 V7 课件做出来的那一份（mqc-nlv/firm-style@1，律所名片目录里的 style.json），
V6 已经认它；也认 V6 那种简写 {"name", "base", "accent"}。规矩与 V6 一样（V6 ADR 0011）：
  * 只换重音色这一处。奇川风的深红、歸藏风的克莱因蓝换成主色，灰阶、线型、版式一概不动；
  * 主色不能是灰（会和灰阶分不开），当字放在白纸上、上面压白字都要看得清（对比度 ≥ 4.5）；
  * 白描是黑白打印用的，没有重音，不出自定义风格。
判据照常跑：核图之前把主色换回基础风格的原色，再按基础风格的色板逐条核，所以自定义风格的图
与基础风格的图过同一套判据；图上另外写明主色，配色里多出别的颜色照样判不过。
风格文件不进开源仓库——模板是律所的财产。

放在 V1 这里，是因为 V2 时间轴、V3 关系图都从 V1 取渲染与风格变换，共用这一份，不抄第二份。"""
import colorsys
import json
import re

BASE_ACCENT = {"奇川风": "#991B1B", "歸藏风": "#002FA7"}
QC_SUB = "#E8D5D5"            # 奇川风重点模块上的副字色（深红底上的浅红）
PAPER = "#FFFFFF"
MIN = 4.5


class FirmError(ValueError):
    pass


def _lum(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    x, y = _lum(a), _lum(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def _mix(h, t):
    """主色往白里调 t（0 原色，1 纯白）。"""
    c = [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(v + (255 - v) * t):02X}" for v in c)


def sub_tint(acc):
    """重点模块上的副字色：主色家族里最浅、又在主色底上看得清的一档；都不行就用白。"""
    for t in (0.82, 0.86, 0.9, 0.94):
        c = _mix(acc, t)
        if contrast(c, acc) >= MIN:
            return c
    return "#FFFFFF"


def load(path_or_obj, style):
    """读自定义风格并校验。style 是本次选的基础风格（choice 里的那一种）。
    返回 {"name", "base", "accent", "sub"}；不合规矩的抛 FirmError，说清哪一条。"""
    st = path_or_obj
    if isinstance(st, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", st.strip()):
        st = {"name": "自定义", "accent": st.strip()}      # 直接给一个颜色，不必有风格文件（2026-12-07）
    if isinstance(st, str):
        try:
            st = json.load(open(st, encoding="utf-8-sig"))
        except FileNotFoundError:
            raise FirmError(f"找不到风格文件：{path_or_obj}")
        except json.JSONDecodeError as e:
            raise FirmError(f"风格文件不是合法的 JSON：{e}")
    if not isinstance(st, dict):
        raise FirmError("自定义风格要是一个对象")
    name = str(st.get("name") or "").strip()
    if not name:
        raise FirmError("自定义风格要有名字（name）")
    base = st.get("base") or style
    if style == "白描":
        raise FirmError("白描是黑白打印用的，没有重音色，不出自定义风格。要自定义风格请选奇川风或歸藏风")
    if base not in BASE_ACCENT:
        raise FirmError(f"自定义风格的基础风格只能是奇川风或歸藏风，收到 {base!r}")
    if base != style:
        raise FirmError(f"自定义风格「{name}」以{base}为底，这次选的是{style}。请改选{base}，或换一份以{style}为底的自定义风格")
    acc = str(st.get("accent") or (st.get("colors") or {}).get("accent") or "").strip().upper()
    if not re.fullmatch(r"#[0-9A-F]{6}", acc):
        raise FirmError(f"主色要写成 #RRGGBB，收到 {acc or '空'}")
    r, g, b = (int(acc[i:i + 2], 16) / 255 for i in (1, 3, 5))
    if colorsys.rgb_to_hls(r, g, b)[2] < 0.2:
        raise FirmError(f"主色 {acc} 太接近灰色：图里的灰阶会和重点分不开。请用律所的品牌色")
    for what, fg, bg in (("当文字放在白纸上", acc, PAPER), ("上面压白字", "#FFFFFF", acc)):
        c = contrast(fg, bg)
        if c < MIN:
            raise FirmError(f"主色 {acc} {what}，对比度只有 {c:.1f}（至少 {MIN}）：投影、打印时看不清。请用更深一档的品牌色")
    return {"name": name, "base": base, "accent": acc, "sub": sub_tint(acc) if base == "奇川风" else None}


def _swap(svg, pairs):
    for a, b in pairs:
        svg = re.sub(re.escape(a), b, svg, flags=re.I)
    return svg


def apply(svg, f):
    """基础风格的图 → 自定义风格的图：只换重音色（奇川风连同重点模块上的副字色）。"""
    pairs = [(BASE_ACCENT[f["base"]], f["accent"])]
    if f.get("sub"):
        pairs.append((QC_SUB, f["sub"]))
    svg = _swap(svg, pairs)
    nm = f["name"].replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
    # 副字退到纯白时不记：白本来就在色板里，判据换回时不能把所有白都换掉
    sub = f' data-nlv-firm-sub="{f["sub"]}"' if f.get("sub") and f["sub"] != "#FFFFFF" else ""
    return re.sub(r"<svg\b", f'<svg data-nlv-firm="{nm}" data-nlv-firm-base="{f["base"]}" '
                  f'data-nlv-firm-accent="{f["accent"]}"{sub}', svg, count=1)


def normalize(svg):
    """判据用：自定义风格的图换回基础风格的原色，按基础风格的色板与规矩核。不是自定义风格的图原样返回。"""
    m = re.search(r'<svg[^>]*data-nlv-firm-accent="(#[0-9A-Fa-f]{6})"', svg)
    # 底色认根元素上的 data-nlv-style（V3 写的、判据也按它核）；没有的（V2）认自定义风格自己记的底
    st = re.search(r'<svg[^>]*data-nlv-style="([^"]+)"', svg) or re.search(r'<svg[^>]*data-nlv-firm-base="([^"]+)"', svg)
    if not m or not st or st.group(1) not in BASE_ACCENT:
        return svg
    pairs = [(m.group(1), BASE_ACCENT[st.group(1)])]
    s2 = re.search(r'<svg[^>]*data-nlv-firm-sub="(#[0-9A-Fa-f]{6})"', svg)
    if s2:
        pairs.append((s2.group(1), QC_SUB))
    return _swap(svg, pairs)


def patch_pptx(path, f):
    """PPTX 的主题色里也有基础风格的重音（V1 export_pptx 写死 accent1 = 深红）。
    自定义风格的 PPTX 把它一并换成主色，律师在 PowerPoint 里改图、挑主题色时拿到的是律所的颜色。
    幻灯片本身的颜色已经随 SVG 换好，这里只动 ppt/theme/ 下的文件。没有这种文件的原样不动。"""
    import os, shutil, tempfile, zipfile
    old = BASE_ACCENT[f["base"]].lstrip("#")
    new = f["accent"].lstrip("#")
    if not path or not os.path.isfile(path):
        return False
    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    hit = False
    fd, tmp = tempfile.mkstemp(suffix=".pptx", dir=os.path.dirname(os.path.abspath(path)))
    os.close(fd)
    with zipfile.ZipFile(tmp, "w") as z:
        for info, data in items:
            if info.filename.startswith("ppt/theme/") and info.filename.endswith(".xml"):
                t = data.decode("utf-8")
                t2 = re.sub(r'(srgbClr val=")' + old + '"', r"\g<1>" + new + '"', t, flags=re.I)
                hit |= t2 != t
                data = t2.encode("utf-8")
            z.writestr(info, data)
    shutil.move(tmp, path)
    return hit
