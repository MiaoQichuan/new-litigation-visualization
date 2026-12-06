# -*- coding: utf-8 -*-
"""走线判据：读产物 SVG 的坐标，不看源码写了什么。"""
import re, sys, math
STUB = 22
import os as _os, tempfile as _tf
s = open(sys.argv[1] if len(sys.argv) > 1 else _os.path.join(_tf.gettempdir(), "skel.svg"), encoding="utf-8-sig").read()
# 律所风格的图：律所主色换回基础风格的原色，按基础风格的色板与规矩核（见 firm.py）
try:
    import firm as _firm
    _FIRM = re.search(r'<svg[^>]*data-nlv-firm="([^"]*)"', s)
    s = _firm.normalize(s)
except ImportError:
    _FIRM = None
# 只把主体的矩形当障碍。标签的白底衬也是 rect，但它是用来遮断线的，
# 不该被判成节点——否则每一处底衬都会报成一次穿越。
# 只有主体的矩形算障碍。标签白底也是 rect，把它当主体会凭空报出一堆穿越，
# 这个坑踩过两次：第一次靠宽度过滤绕过去，改正则时又丢了。
# 现在按类型标记排除，标了 label-bg / label-mask 的一律不算。
_rect_tags = re.findall(r'<rect([^>]*)>', s)
rects = []
for _a in _rect_tags:
    if 'label-bg' in _a or 'label-mask' in _a:
        continue
    _m = re.search(r'\sx="([\d.-]+)"[^>]*\sy="([\d.-]+)"[^>]*\swidth="([\d.]+)"'
                   r'[^>]*\sheight="([\d.]+)"', _a)
    if _m and float(_m.group(3)) > 100:
        rects.append(tuple(float(v) for v in _m.groups()))
paths = re.findall(r'<path[^>]*\sd="(M [^"]+)"([^>]*)>', s)

def parse(d):
    pts, segs = [], []
    cur = None
    for m in re.finditer(r'([ML]) ([\d.-]+),([\d.-]+)|A [\d.]+ [\d.]+ 0 0 [01] ([\d.-]+),([\d.-]+)', d):
        if m.group(1):
            p = (float(m.group(2)), float(m.group(3)))
            if cur and m.group(1) == "L": segs.append((cur, p))
            cur = p
        else:
            cur = (float(m.group(4)), float(m.group(5)))
    return segs

errs = []
def ck(no, cond, msg):
    print(("  OK  " if cond else "  FAIL") + f" {no}  {msg}")
    if not cond: errs.append(no)

allsegs = [sg for d, _ in paths for sg in parse(d)]

def hits(seg, r, pad=3):
    (x0, y0), (x1, y1) = seg; rx, ry, rw, rh = r
    if abs(x0 - x1) < .5:
        if not (rx + pad < x0 < rx + rw - pad): return False
        lo, hi = sorted((y0, y1)); return lo < ry + rh - pad and hi > ry + pad
    if abs(y0 - y1) < .5:
        if not (ry + pad < y0 < ry + rh - pad): return False
        lo, hi = sorted((x0, x1)); return lo < rx + rw - pad and hi > rx + pad
    return False

bad = [(sg, r) for sg in allsegs for r in rects if hits(sg, r)]
ck("G1", not bad, f"没有线段穿过节点（{len(bad)} 处）")

ov = []
for i, a in enumerate(allsegs):
    for b in allsegs[i+1:]:
        (ax0, ay0), (ax1, ay1) = a; (bx0, by0), (bx1, by1) = b
        if abs(ax0-ax1) < .5 and abs(bx0-bx1) < .5 and abs(ax0-bx0) < .5:
            l1, h1 = sorted((ay0, ay1)); l2, h2 = sorted((by0, by1))
            if min(h1, h2) - max(l1, l2) > 2: ov.append((a, b))
        if abs(ay0-ay1) < .5 and abs(by0-by1) < .5 and abs(ay0-by0) < .5:
            l1, h1 = sorted((ax0, ax1)); l2, h2 = sorted((bx0, bx1))
            if min(h1, h2) - max(l1, l2) > 2: ov.append((a, b))
ck("G2", not ov, f"没有两条线共线重叠（{len(ov)} 处）")

short = []
for d, attr in paths:
    if "marker-end" not in attr: continue
    sg = parse(d)
    if not sg: continue
    (x0, y0), (x1, y1) = sg[-1]
    if math.hypot(x1-x0, y1-y0) < STUB: short.append((round(math.hypot(x1-x0, y1-y0), 1), d[:44]))
ck("G3", not short, f"箭头之前都留了 {STUB} 的直段（不足 {len(short)} 处）")
for v, d in short[:4]: print(f"       仅 {v}：{d}")

skew = []
for sg in allsegs:
    (x0, y0), (x1, y1) = sg
    if abs(x0 - x1) > .5 and abs(y0 - y1) > .5:
        skew.append(((round(x0), round(y0)), (round(x1), round(y1))))
ck("G7", not skew, f"所有线段都是正交的（斜线 {len(skew)} 段）")
for s_ in skew[:3]: print("       ", s_)

bad5, tot5 = [], 0
for d, _ in paths:
    toks = re.findall(r'([ML]) ([\d.-]+),([\d.-]+)|A ([\d.]+) [\d.]+ 0 0 ([01]) ([\d.-]+),([\d.-]+)', d)
    cur = prev = None
    for t in toks:
        if t[0]:
            p = (float(t[1]), float(t[2]))
            if cur: prev = (cur, p)
            cur = p
        else:
            tot5 += 1
            end = (float(t[5]), float(t[6])); sweep = int(t[4])
            if prev:
                v1 = (prev[1][0]-prev[0][0], prev[1][1]-prev[0][1])
                v2 = (end[0]-cur[0], end[1]-cur[1])
                n1 = math.hypot(*v1) or 1; n2 = math.hypot(*v2) or 1
                v1 = (v1[0]/n1, v1[1]/n1); v2 = (v2[0]/n2, v2[1]/n2)
                cross = v1[0]*v2[1] - v1[1]*v2[0]
                if abs(cross) > 1e-6 and (1 if cross > 0 else 0) != sweep:
                    bad5.append(d[:50])
            cur = end
ck("G5", not bad5, f"圆角的扫掠方向与前后两段一致（{len(bad5)}/{tot5} 处反向）")

# G8　双箭头的距离预算（Astra 第二轮 7.3）
# 有箭头那端要 22+3.12+12=37.12；双箭头零拐弯直连要 d≥46。
# 单箭头的 34 不能原样套用到双箭头上。
D_BOTH_STRAIGHT, D_ARROW_END = 46.0, 37.12
bad8 = []
for d, attr in paths:
    if "marker-start" not in attr:
        continue
    sg = parse(d)
    if not sg:
        continue
    arcs = len(re.findall(r'A [\d.]+ [\d.]+ 0 0 [01]', d))
    L = sum(math.dist(u, v) for u, v in sg)
    if arcs == 0:
        if L + 24 < D_BOTH_STRAIGHT:
            bad8.append(f"双箭头直连 d={L+24:.1f} < {D_BOTH_STRAIGHT}")
    else:
        for seg in (sg[0], sg[-1]):
            if math.dist(*seg) + 12 < D_ARROW_END:
                bad8.append(f"双箭头有拐弯，端段 {math.dist(*seg)+12:.1f} < {D_ARROW_END}")
ck("G8", not bad8, f"双箭头的距离预算（不足 {len(bad8)} 处）")
for b in bad8[:3]: print("       ", b)

# G9　走线不得贴着主体的边走
# 你能一口气指出五处贴边，说明这件事必须自动检测，不能靠人看图。
HUG_NEAR = 34.0   # 略小于通道距离 40：走在通道上的不报，真贴上去的才报
hug = []
for d_, attr_ in paths:
    sg_ = parse(d_)
    if not sg_:
        continue
    # 先认出这条线自己的两个端点主体：线从自己家门口出来，
    # 当然离自己近，那不叫贴边。出端直段 25.12 就是这么被误报的。
    ends = [sg_[0][0], sg_[-1][1]]
    own = []
    for rx, ry, rw, rh in rects:
        for ex, ey in ends:
            if (rx - 14 <= ex <= rx + rw + 14) and (ry - 14 <= ey <= ry + rh + 14):
                own.append((rx, ry, rw, rh))
                break
    for (x0, y0), (x1, y1) in sg_:
        for rr_ in rects:
            if rr_ in own:
                continue
            rx, ry, rw, rh = rr_
            if abs(x0 - x1) < .5:
                lo, hi = sorted((y0, y1))
                if hi < ry + 4 or lo > ry + rh - 4:
                    continue
                dist = min(abs(x0 - rx), abs(x0 - (rx + rw)))
                if dist < 1.0:
                    hug.append(("重合", round(x0), round(lo), round(hi)))
                elif dist < HUG_NEAR:
                    hug.append((round(x0), round(lo), round(hi), round(dist, 1)))
            elif abs(y0 - y1) < .5:
                lo, hi = sorted((x0, x1))
                if hi < rx + 4 or lo > rx + rw - 4:
                    continue
                dist = min(abs(y0 - ry), abs(y0 - (ry + rh)))
                if dist < 1.0:
                    hug.append(("重合", round(lo), round(hi), round(y0)))
                elif dist < HUG_NEAR:
                    hug.append((round(lo), round(hi), round(y0), round(dist, 1)))
_ov = sum(1 for h in hug if h and h[0] == "重合")
ck("G9", not hug, f"走线不贴主体的边（其中与边线重合 {_ov} 段，"
   f"过近 {len(hug)-_ov} 段，净距下限 {HUG_NEAR}）")
for h in hug[:5]: print("       ", h)

# G10　两端对齐却仍然拐弯
# 端口坐标同 x 或同 y、方向相对，中间又没有障碍，就该直连。
# 这种线拐一下特别扎眼，且多半是端口序号没对齐造成的。
bad10 = []
for d, attr in paths:
    if "marker-end" not in attr:
        continue
    sg = parse(d)
    if len(sg) < 2:
        continue
    arcs = len(re.findall(r'A [\d.]+ [\d.]+ 0 0 [01]', d))
    if arcs == 0:
        continue
    p0, pn = sg[0][0], sg[-1][1]
    if abs(p0[0] - pn[0]) < .5 or abs(p0[1] - pn[1]) < .5:
        bad10.append((tuple(round(v) for v in p0), tuple(round(v) for v in pn), arcs))
ck("G10", not bad10, f"两端对齐的线应当直连（拐了弯的 {len(bad10)} 条）")
for b in bad10[:4]: print("       ", b)

# G11　奇川风：色块一律圆角，不许直角边；深红实底块至多两个且不加边线
sharp, hot_blocks, hot_stroked = [], 0, 0
for _a in re.findall(r'<rect([^>]*)>', s):
    # 只查主体的色块。画布背景也是 rect，按宽度筛会把它算成直角色块；
    # 类型标记才是可靠的依据。
    if 'data-kind="node"' not in _a:
        continue
    _rx = re.search(r'\srx="([\d.]+)"', _a)
    if not _rx or float(_rx.group(1)) < 1:
        sharp.append(_a.strip()[:40])
    if '#991B1B' in _a:
        hot_blocks += 1
        if 'stroke="#' in _a:
            hot_stroked += 1
# G11 只管奇川风与白描。歸藏风是 Swiss 路子，方角是它的语言，
# 拿奇川风「不许直角边」的规矩去套它，报出来的不是问题。
# 靠底色认风格：歸藏风用暖白纸底 #FAFAF8。
_guizang = "#FAFAF8" in s
if _guizang:
    ck("G11", True, "歸藏风：方角为该风格所用，不适用奇川风的圆角规矩")
else:
    # 强调的**元素**至多两个，节点与关系都算——
    # 规范说 deep red marks the pivotal element(s), 1–2 per diagram，
    # 而 emphasized node 与 emphasized edge 都是 element。
    # 先前只数实底块，漏了深红的线，示例里 2 节点 + 2 边其实已经超标。
    hot_edges = len(re.findall(r'<path[^>]*stroke="#991B1B"', s))
    hot_total = hot_blocks + hot_edges
    ck("G11", not sharp and hot_total <= 2 and hot_stroked == 0,
       f"色块圆角（直角 {len(sharp)} 个）、强调元素 {hot_total} 个"
       f"（实底块 {hot_blocks} + 深红线 {hot_edges}，上限 2）、"
       f"深红带边线 {hot_stroked} 个（须为 0）")

# G12　文字不得越出画布，也不得越出自己所属的模块
#
# 这一条照搬 V1 的 lint：**量的是文字的实际宽度，不是锚点位置**。
# 居中的标题锚点可以稳稳落在画布内，而它的字形却从两边溢出去。
# 宽度按中文约一个字宽、拉丁约 0.55 个字宽估算，与 V1 同口径。
_W = re.search(r'<svg[^>]*width="([\d.]+)"', s)
_H = re.search(r'<svg[^>]*height="([\d.]+)"', s)
CW = float(_W.group(1)) if _W else 0
CH = float(_H.group(1)) if _H else 0


def _textw(txt, fs):
    # SVG 源码里的 &amp; &lt; 这类转义是一个字符，按源码长度量会把
    # 「A&B 公司」多算四个字宽，名称里带 & < > 的主体被误判撑破模块
    import html as _html
    txt = _html.unescape(txt)
    return sum(fs if ord(c) > 0x2E80 else fs * 0.55 for c in txt)


over = []
for _m in re.finditer(r'<text([^>]*)>([^<]*)</text>', s):
    at, txt = _m.group(1), _m.group(2)
    if not txt.strip():
        continue
    _x = re.search(r'\sx="([\d.-]+)"', at)
    _fs = re.search(r'font-size="([\d.]+)"', at)
    if not (_x and _fs):
        continue
    x, fs = float(_x.group(1)), float(_fs.group(1))
    anc = (re.search(r'text-anchor="(\w+)"', at) or [None, "start"])[1] \
        if re.search(r'text-anchor="(\w+)"', at) else "start"
    tw = _textw(txt, fs)
    left = x - tw / 2 if anc == "middle" else (x - tw if anc == "end" else x)
    if left < -2 or left + tw > CW + 2:
        over.append((txt[:14], round(tw), round(x)))
ck("G12", not over,
   f"文字不越出画布（越出 {len(over)} 处，按中文一个字宽估算）")
for o in over[:3]:
    print(f"        「{o[0]}」宽 {o[1]} 位于 x={o[2]}，画布宽 {CW:.0f}")

# G14　关系名不得压住图名
#
# 真实运行里撞到的：一条从右下绕到左上的回环，关系名落到画布顶端与图名挤在一起，
# 而当时 13 条判据全绿 —— 没有任何一条管「文字与文字互相压」。图名区是固定的，
# 就在画布顶部那一带，量它与其余文字的包围盒有没有重叠即可。
_title_boxes, _other_boxes = [], []
for _m in re.finditer(r'<text([^>]*)>([^<]*)</text>', s):
    at, txt = _m.group(1), _m.group(2)
    if not txt.strip():
        continue
    _x = re.search(r'\sx="([\d.-]+)"', at)
    _y = re.search(r'\sy="([\d.-]+)"', at)
    _fs = re.search(r'font-size="([\d.]+)"', at)
    if not (_x and _y and _fs):
        continue
    x, y, fs = float(_x.group(1)), float(_y.group(1)), float(_fs.group(1))
    anc = (re.search(r'text-anchor="(\w+)"', at) or [None, "start"])[1] \
        if re.search(r'text-anchor="(\w+)"', at) else "start"
    tw = _textw(txt, fs)
    left = x - tw / 2 if anc == "middle" else (x - tw if anc == "end" else x)
    box = (left, y - fs, left + tw, y + fs * 0.3, txt[:14], fs)
    (_title_boxes if fs >= 22 and y < CH * 0.18 else _other_boxes).append(box)
_clash = []
for _t in _title_boxes:
    for _o in _other_boxes:
        # 只算**实质重叠**：横向与纵向都压住三成以上才算。擦边一两像素
        # （比如顶部模块的标签与图名的下沿）看不出问题，报了反而是噪音。
        _ox = min(_t[2], _o[2]) - max(_t[0], _o[0])
        _oy = min(_t[3], _o[3]) - max(_t[1], _o[1])
        if _ox <= 0 or _oy <= 0:
            continue
        if (_ox / max(1.0, min(_t[2] - _t[0], _o[2] - _o[0])) > 0.3
                and _oy / max(1.0, min(_t[3] - _t[1], _o[3] - _o[1])) > 0.3):
            _clash.append((_t[4], _o[4]))
# 原先定为提示：仓库自带 15 主体用例精简后出现过一次 5px 相叠，当时认为是版面取舍。
# 2026-12-05 改为判不过：博主事件里「卖方」压在副标题上、「负责……具体施工」贴着图名，
# 都是提示没人看。字压字的图不能交付；真躲不开时由出图流程换排法或报出来请人定。
ck("G14", not _clash, f"图名不被其他文字压住（重叠 {len(_clash)} 处）")
for c in _clash[:3]:
    print(f"        图名「{c[0]}」被「{c[1]}」压住")

# G15　文字不得互相压住（标签压标签）
#
# 真实运行记录：密图里一条合并后的长关系名与另一条关系名重叠 38.6 像素，两段字
# 互相压印，而当时 14 条判据全绿 —— G12 只管越出画布、G14 只管压图名，
# 没有一条管「任意两段文字互相压」。这里逐对量包围盒。同一段文字的上下几行
# （同一 x、纵向相邻）是正常排版，不算；只算实质重叠（横纵都压住三成以上）。
_boxes15 = []
for _m in re.finditer(r'<text([^>]*)>([^<]*)</text>', s):
    at, txt = _m.group(1), _m.group(2)
    if not txt.strip():
        continue
    _x = re.search(r'\sx="([\d.-]+)"', at); _y = re.search(r'\sy="([\d.-]+)"', at)
    _fs = re.search(r'font-size="([\d.]+)"', at)
    if not (_x and _y and _fs):
        continue
    x, y, fs = float(_x.group(1)), float(_y.group(1)), float(_fs.group(1))
    if fs >= 22 and y < CH * 0.18:
        continue                                  # 图名归 G14 管
    anc = re.search(r'text-anchor="(\w+)"', at)
    anc = anc.group(1) if anc else "start"
    tw = _textw(txt, fs)
    left = x - tw / 2 if anc == "middle" else (x - tw if anc == "end" else x)
    _boxes15.append((left, y - fs * 0.85, left + tw, y + fs * 0.2, txt[:12]))
_clash15 = []
for _i in range(len(_boxes15)):
    for _j in range(_i + 1, len(_boxes15)):
        a1, b1 = _boxes15[_i], _boxes15[_j]
        ox = min(a1[2], b1[2]) - max(a1[0], b1[0]); oy = min(a1[3], b1[3]) - max(a1[1], b1[1])
        if ox <= 0 or oy <= 0:
            continue
        if (ox / max(1.0, min(a1[2] - a1[0], b1[2] - b1[0])) > 0.3
                and oy / max(1.0, min(a1[3] - a1[1], b1[3] - b1[1])) > 0.3):
            _clash15.append((a1[4], b1[4], round(ox, 1)))
ck("G15", not _clash15, f"文字不互相压住（重叠 {len(_clash15)} 处）")
for c in _clash15[:3]:
    print(f"        「{c[0]}」与「{c[1]}」重叠 {c[2]}px")

# G13　模块内的文字不得超出模块本身
spill = []
for _m in re.finditer(r'<text([^>]*)>([^<]*)</text>', s):
    at, txt = _m.group(1), _m.group(2)
    if not txt.strip() or 'text-anchor="middle"' not in at:
        continue
    _x = re.search(r'\sx="([\d.-]+)"', at)
    _y = re.search(r'\sy="([\d.-]+)"', at)
    _fs = re.search(r'font-size="([\d.]+)"', at)
    if not (_x and _y and _fs):
        continue
    x, y, fs = float(_x.group(1)), float(_y.group(1)), float(_fs.group(1))
    for rx, ry, rw, rh in rects:
        if rx <= x <= rx + rw and ry <= y <= ry + rh + 4:
            tw = _textw(txt, fs)
            if tw > rw - 8:
                spill.append((txt[:12], round(tw), round(rw)))
            break
ck("G13", not spill,
   f"模块内文字不撑破模块（撑破 {len(spill)} 处）")
for sp in spill[:3]:
    print(f"        「{sp[0]}」宽 {sp[1]}，模块宽 {sp[2]}")

red_strokes = len(re.findall(r'stroke="#991B1B"', s))
red_rect = len(re.findall(r'<rect[^>]*stroke="#991B1B"', s))
ck("G4", red_rect == 0, f"节点不用红色描边框（实有 {red_rect} 处）")

# G6 横断交叉：一条竖直段与一条水平段在内部相交。同向段不算。
def _cross(a, b):
    (ax0, ay0), (ax1, ay1) = a; (bx0, by0), (bx1, by1) = b
    av, bv = abs(ax0 - ax1) < .5, abs(bx0 - bx1) < .5
    if av == bv: return False
    if av: vx, vy0, vy1 = ax0, *sorted((ay0, ay1)); hy, hx0, hx1 = by0, *sorted((bx0, bx1))
    else:  vx, vy0, vy1 = bx0, *sorted((by0, by1)); hy, hx0, hx1 = ay0, *sorted((ax0, ax1))
    return hx0 < vx < hx1 and vy0 < hy < vy1

per = [parse(d) for d, _ in paths]
cn = 0
for i, p in enumerate(per):
    for q in per[i+1:]:
        for sa in p:
            for sb in q:
                if _cross(sa, sb): cn += 1
# 交叉有时躲不开（关系本身不是平面图）。排法搜索穷举过的，会把找到的最少交叉数写进
# SVG 根元素的 data-min-cross；有这个数，交叉多于它就是排差了，判不过；没有就只提示。
_mc = re.search(r'data-min-cross="(\d+)"', s)
if _mc:
    ck("G6", cn <= int(_mc.group(1)), f"横断交叉 {cn} 处（已证最少 {_mc.group(1)} 处）")
else:
    print(f"  {'OK  ' if cn == 0 else 'WARN'} G6  横断交叉 {cn} 处"
          + ("（零交叉）" if cn == 0 else "（可接受，但越少越好）"))

# G16　线不跑到所有模块的外围之外
#
# 博主事件（2026-12-05）：原告到《钢材买卖合同》那条「卖方」先往上翻过整张图、贴着图名，
# 再从最左边下来；变体 E 的「负责……具体施工」沿着图顶绕了一整圈。这类线跑出了全部模块
# 围成的范围，整张图像被一根线箍住。随包示例案那条「实际施工」虽然也绕，却走在模块之间的空处，
# 图形仍是田字，缪律师看过认为是好图——绕不绕不是标准，跑没跑出外围才是。
# 量法：全部模块的外接框，线段离开这个框超过 OUT_MARGIN 像素即算。
OUT_MARGIN = 20
_node = {}
for _m in re.finditer(r'<g data-role="node" data-ref="([^"]+)"[^>]*>\s*<rect data-kind="node" x="([\d.]+)" '
                      r'y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', s):
    _node[_m.group(1)] = tuple(float(_m.group(k)) for k in range(2, 6))
_epaths = [(m.group(1), m.group(2)) for m in re.finditer(r'data-kind="edge" data-ref="([^"]*)" d="(M [^"]+)"', s)]
_out = []
if _node:
    _bx0 = min(v[0] for v in _node.values()); _by0 = min(v[1] for v in _node.values())
    _bx1 = max(v[0] + v[2] for v in _node.values()); _by1 = max(v[1] + v[3] for v in _node.values())
    # 缪律师看图定（2026-12-05）：只从一侧（左、右、下）出去、像给图加了一道框的，不算毛病
    # （V3 自带测试的横版六模块图，「约定」沿底部外侧走）；往上跑（贴近图名）或从两侧以上
    # 绕出去的，拦。
    for ref, d in _epaths:
        sides = set()
        for sg in parse(d):
            for x, y in sg:
                if x < _bx0 - OUT_MARGIN: sides.add("左")
                if x > _bx1 + OUT_MARGIN: sides.add("右")
                if y < _by0 - OUT_MARGIN: sides.add("上")
                if y > _by1 + OUT_MARGIN: sides.add("下")
        # 缪律师再定（同日 22:18）：从侧边出去、沿底边绕回的（像给图加了框）也放行，只拦往上跑的。
        if "上" in sides:
            _out.append((ref, "".join(sorted(sides))))
ck("G16", not _out, f"线不往上跑出模块外围（违反 {len(_out)} 条）")
for o_ in _out[:3]:
    print(f"        {o_[0]} 从{o_[1]}侧跑出外围")

# G20　没有多余的折
#
# 缪律师看图指出（2026-12-05，江州奇川风稿）：《钢材买卖合同》到滨江花园一期工程那条线
# 先往上折一下再往右、往下，沿原高度直接往右再往下就行；城投到总承包合同那条同样多折一下。
# 量法：线上任一段，若它前后两段平行，把它去掉、后面的线平移到前一段的位置上——
# 出线与进线的方向不变、平移后的线不穿任何模块、不新增交叉——就是能拉直而没拉直的折。
# 出口、入口的方向必须保持，所以随包示例案那条从顶上进「涉案工程」的线拉不直，不算。
def _corners(d):
    sg = parse(d)
    if not sg:
        return []
    pts = [sg[0][0]]
    for (p0, p1), (q0, q1) in zip(sg, sg[1:]):
        if abs(p0[0] - p1[0]) < .5:          # 竖段接横段：拐点取竖段的 x、横段的 y
            pts.append((p0[0], q0[1]))
        else:
            pts.append((q0[0], p0[1]))
    pts.append(sg[-1][1])
    return pts
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import straighten as _strt
_jogs = []
for ref, d in _epaths:
    P = _corners(d)
    ends = set(ref.split("→")) if "→" in ref else set()
    rr = [v for k, v in _node.items() if k not in ends]
    others = [sg for r2, d2 in _epaths if r2 != ref for sg in parse(d2)]
    if _strt.one_jog(P, rr, others) is not None:
        _jogs.append(ref)
ck("G20", not _jogs, f"没有多余的折（能拉直而没拉直 {len(_jogs)} 条）")
for j_ in _jogs[:3]:
    print(f"        {j_}")

# G17　线不穿过文字
#
# G15 只管字压字。博主事件里「被告一从未授权杭某对外采购」被一条竖线拦腰穿过，判据全绿。
# 量法：每段走线与每段文字（模块名、备注、关系名、图名）的包围盒，线段从框里穿过即算。
# 包围盒与 G15 同口径（中文一字一字号宽，西文 0.55），上下各收 15%，擦边不算。
_tb = []
for _m in re.finditer(r'<text([^>]*)>([^<]*)</text>', s):
    at, txt = _m.group(1), _m.group(2)
    if not txt.strip():
        continue
    _x = re.search(r'\sx="([\d.-]+)"', at); _y = re.search(r'\sy="([\d.-]+)"', at)
    _fs = re.search(r'font-size="([\d.]+)"', at)
    if not (_x and _y and _fs):
        continue
    x, y, fs = float(_x.group(1)), float(_y.group(1)), float(_fs.group(1))
    anc = re.search(r'text-anchor="(\w+)"', at); anc = anc.group(1) if anc else "start"
    tw = _textw(txt, fs)
    left = x - tw / 2 if anc == "middle" else (x - tw if anc == "end" else x)
    _tb.append((left + 1, y - fs * 0.72, left + tw - 1, y + fs * 0.05, txt[:14]))
def _thru(seg, b):
    (x0, y0), (x1, y1) = seg; bx0, by0, bx1, by1 = b[:4]
    if abs(y0 - y1) < .5:
        return by0 < y0 < by1 and min(x0, x1) < bx1 and max(x0, x1) > bx0
    if abs(x0 - x1) < .5:
        return bx0 < x0 < bx1 and min(y0, y1) < by1 and max(y0, y1) > by0
    return False
_th = sorted({b[4] for sg in allsegs for b in _tb if _thru(sg, b)})
ck("G17", not _th, f"线不穿过文字（穿过 {len(_th)} 处）")
for t_ in _th[:3]:
    print(f"        「{t_}」被线穿过")

# G18　关系名挨着自己那条线
#
# 博主事件奇川风一稿：「被告一从未授权杭某对外采购」悬在两条线之间，离自己那条线
# 比离别的线还远，读图的人会把它读成别的关系的名称。法律关系图的价值在每条线标着什么，
# 标签认错线等于关系认错。量法：标签包围盒到自家线的最近距离，与到别家线的最近距离。
def _dbox(seg, b):
    (x0, y0), (x1, y1) = seg; bx0, by0, bx1, by1 = b
    sx0, sx1 = sorted((x0, x1)); sy0, sy1 = sorted((y0, y1))
    dx = max(0, bx0 - sx1, sx0 - bx1); dy = max(0, by0 - sy1, sy0 - by1)
    return (dx * dx + dy * dy) ** .5
_eseg = {}
for _m in re.finditer(r'data-kind="edge" data-ref="([^"]*)" d="(M [^"]+)"', s):
    _eseg.setdefault(_m.group(1), []).extend(parse(_m.group(2)))
# 阈值 24：放置模块正常把标签放在离线 16 到 18 像素处（19 道考题实测，按 12 号字）；
# 离得更远的都是兜底放的，实测 31、53、119 到 359 像素，看图都认不出归属。
# 离自家线不远、但另一条线更近的（两条平行线中间），实测差距都在 7 像素以内，不判。
LAB_FAR = 24
_lost = []
for _m in re.finditer(r'<text([^>]*data-kind="label"[^>]*)>([^<]*)</text>', s):
    at, txt = _m.group(1), _m.group(2)
    ref = re.search(r'data-ref="([^"]*)"', at).group(1)
    x = float(re.search(r'\sx="([\d.-]+)"', at).group(1)); y = float(re.search(r'\sy="([\d.-]+)"', at).group(1))
    fs = float(re.search(r'font-size="([\d.]+)"', at).group(1))
    anc = re.search(r'text-anchor="(\w+)"', at); anc = anc.group(1) if anc else "start"
    tw = _textw(txt, fs); left = x - tw / 2 if anc == "middle" else (x - tw if anc == "end" else x)
    b = (left, y - fs * 0.85, left + tw, y + fs * 0.2)
    own = min((_dbox(g, b) for g in _eseg.get(ref, [])), default=1e9)
    # 有引线指回自己那条线的，归属看得出，按挨着算（引线另由 G17 式量法核：不穿别的线）
    for _lm in re.finditer(r'<line data-kind="leader" data-ref="([^"]*)" x1="([\d.-]+)" y1="([\d.-]+)" '
                           r'x2="([\d.-]+)" y2="([\d.-]+)"', s):
        if _lm.group(1) != ref:
            continue
        p0 = (float(_lm.group(2)), float(_lm.group(3))); p1 = (float(_lm.group(4)), float(_lm.group(5)))
        crossing = [g for r2, gs in _eseg.items() if r2 != ref for g in gs if _strt._seg_cross((p0, p1), g)] \
            if "_strt" in globals() else []
        if _dbox((p0, p0), b) < 10 and min(_dbox((p1, p1), (g[0][0] - .5, min(g[0][1], g[1][1]) - .5, g[0][0] + .5, max(g[0][1], g[1][1]) + .5)) if abs(g[0][0] - g[1][0]) < .5 else _dbox((p1, p1), (min(g[0][0], g[1][0]) - .5, g[0][1] - .5, max(g[0][0], g[1][0]) + .5, g[0][1] + .5)) for g in _eseg.get(ref, [])) < 3 and not crossing:
            own = 0
    oth = min((_dbox(g, b) for r_, gs in _eseg.items() if r_ != ref for g in gs), default=1e9)
    if own > LAB_FAR and oth < own:
        _lost.append((txt[:14], round(own), round(oth)))
ck("G18", not _lost, f"关系名挨着自己那条线（认不出归属 {len(_lost)} 处）")
for l_ in _lost[:3]:
    print(f"        「{l_[0]}」离自己的线 {l_[1]}，离别的线 {l_[2]}")

# G19　配色就是所选风格
#
# 出图时 make.py 把所选风格写在根元素 data-nlv-style 上。这里核图上用到的每一种颜色
# 都在该风格的色板里。色板按 styles.py 三种变换对 19 道考题实际产出的颜色取（2026-12-05），
# 奇川风另加强调模块的副字色 #E8D5D5。奇川风的模块必须是圆角。
PALETTE = {
    "奇川风": {"#1F2933", "#4B5563", "#6B7280", "#991B1B", "#D6DAE0", "#F3F4F6", "#FAFAFA", "#FFFFFF", "#E8D5D5"},
    "白描": {"#111111", "#FFFFFF"},
    "歸藏风": {"#002FA7", "#333333", "#737373", "#BDBDBD", "#D4D4D2", "#FAFAF8", "#FFFFFF"},
}
_st = re.search(r'<svg[^>]*data-nlv-style="([^"]+)"', s)
if _st:
    _sty = _st.group(1)
    _used = {c.upper() for c in re.findall(r'#[0-9A-Fa-f]{6}\b', s)}
    _bad = sorted(_used - PALETTE.get(_sty, set()))
    _sq = len(re.findall(r'<rect data-kind="node"(?![^>]*\srx="[1-9])', s)) if _sty == "奇川风" else 0
    ck("G19", _sty in PALETTE and not _bad and not _sq,
       f"配色就是所选风格「{_sty}」"
       + (f"·律所风格「{_FIRM.group(1)}」（主色换回原色后核）" if _FIRM else "")
       + f"（色板外颜色 {len(_bad)} 种，直角模块 {_sq} 个）")
    if _bad:
        print("        色板外：" + "、".join(_bad[:5]))
else:
    print("  WARN G19  图上没写风格（不是本技能这一版出的图，配色没法核）")

# G21　同一边进出的线不互相横穿
#
# 缪律师看图指出（2026-12-05）：江州宏远到《钢材买卖合同》那条线从左下来，却进了钢材合同底边
# 中线右侧的端口，于是横穿从正下方上来的那条竖线；江州建工底边三条线一出模块就互相交叉。
# 同一模块同一边上的几条线，端口次序跟对端方位一致就不会交叉，交叉了就是端口排反了。
# 不同边的线交叉（随包示例案「实际施工」与「已完工程量对应」）不归这条管。
def _side(seg, at_start):
    (x0, y0), (x1, y1) = seg
    if abs(x0 - x1) < .5:
        down = y1 > y0
        return ("B" if down else "T") if at_start else ("T" if down else "B")
    right = x1 > x0
    return ("R" if right else "L") if at_start else ("L" if right else "R")
_att = {}
for ref, d in _epaths:
    sg = parse(d)
    if not sg or "→" not in ref:
        continue
    a_, b_ = ref.split("→", 1)
    _att[ref] = {(a_, _side(sg[0], True)), (b_, _side(sg[-1], False))}
_same = []
_refs = list(_att)
for i in range(len(_refs)):
    for j in range(i + 1, len(_refs)):
        if not (_att[_refs[i]] & _att[_refs[j]]):
            continue
        si = [sg for r_, d_ in _epaths if r_ == _refs[i] for sg in parse(d_)]
        sj = [sg for r_, d_ in _epaths if r_ == _refs[j] for sg in parse(d_)]
        if _strt.ncross(si, sj):
            _same.append((_refs[i], _refs[j]))
ck("G21", not _same, f"同一边进出的线不互相横穿（{len(_same)} 对）")
for a_, b_ in _same[:3]:
    print(f"        {a_} 与 {b_}")

# G22　两条线不相接
#
# V3 自带的 15 主体精简用例：刘某某的线横着走到 x=385 拐下去，张某到补充协议的线从另一侧
# 横着走到同一点拐上去，两条线在一点相接、连成一条直线，读图像是一条线分了叉。
# G2 只管共线重叠超过 2 像素，管不到「点上相接」。量法：一条线的拐点或端点落在另一条线上（1.5 像素内）。
def _on(pt, seg):
    (x0, y0), (x1, y1) = seg
    if abs(x0 - x1) < .5:
        return abs(pt[0] - x0) < 1.5 and min(y0, y1) - 4 <= pt[1] <= max(y0, y1) + 4
    return abs(pt[1] - y0) < 1.5 and min(x0, x1) - 4 <= pt[0] <= max(x0, x1) + 4
_cp = {ref: _corners(d) for ref, d in _epaths}
_sg = {ref: parse(d) for ref, d in _epaths}
_touch = []
_rl = list(_cp)
for i in range(len(_rl)):
    for j in range(len(_rl)):
        if i == j:
            continue
        a_, b_ = _rl[i], _rl[j]
        pts = _cp[a_][1:-1]                      # 拐点；端口处的相会由 G21 管
        if any(_on(p, sg) for p in pts for sg in _sg[b_]):
            if (b_, a_) not in _touch:
                _touch.append((a_, b_))
ck("G22", not _touch, f"两条线不相接（{len(_touch)} 对）")
for a_, b_ in _touch[:3]:
    print(f"        {a_} 与 {b_}")

if not allsegs or not rects:
    print("  FAIL 解析　一条线或一个主体都没读到，多半是属性顺序变了、"
          "正则没跟上。这种情况下的「全过」是假的。")
    errs.append("parse")
print(f"\n  共 {len(allsegs)} 段走线、{len(rects)} 个节点")
print("  全部通过" if not errs else f"  未通过：{sorted(set(errs))}")
sys.exit(1 if errs else 0)
