# -*- coding: utf-8 -*-
"""拉直：去掉能去掉的折。

缪律师看图指出（2026-12-05，博主事件江州奇川风稿）：《钢材买卖合同》到滨江花园一期工程
那条线先往上折一下再往右、往下，沿原高度直接往右再往下就行。这类折没有任何用处，只让图难看。

一条线上任一段，若它前后两段平行，就把它去掉、把后面的线平移回前一段的位置。
能去掉的条件，缺一不可：
  出线、进线的方向不变（终点就是入口，不动；最后一段方向与原来一致）；
  平移后的线不穿任何模块（两端模块除外）；
  不比原来多交叉。
判据 G20 用同一套规则核产物；出图流程在判据不过时用它把骨架拉直。
两边共用这一份代码，规则只有一处。
"""


def _seg_cross(a, b):
    (ax0, ay0), (ax1, ay1) = a
    (bx0, by0), (bx1, by1) = b
    av, bv = abs(ax0 - ax1) < .5, abs(bx0 - bx1) < .5
    if av == bv:
        return False
    if av:
        vx, vy0, vy1 = ax0, *sorted((ay0, ay1)); hy, hx0, hx1 = by0, *sorted((bx0, bx1))
    else:
        vx, vy0, vy1 = bx0, *sorted((by0, by1)); hy, hx0, hx1 = ay0, *sorted((ax0, ax1))
    return hx0 < vx < hx1 and vy0 < hy < vy1


def ncross(segs, others):
    return sum(_seg_cross(a, b) for a in segs for b in others)


def too_close(segs, others, gap=8):
    """与别的线共线重叠、或平行且贴得太近（判据 G2 与贴线）。"""
    for (a0, a1) in segs:
        for (b0, b1) in others:
            ah, bh = abs(a0[1] - a1[1]) < .5, abs(b0[1] - b1[1]) < .5
            av, bv = abs(a0[0] - a1[0]) < .5, abs(b0[0] - b1[0]) < .5
            if ah and bh and abs(a0[1] - b0[1]) < gap:
                l1, h1 = sorted((a0[0], a1[0])); l2, h2 = sorted((b0[0], b1[0]))
                if min(h1, h2) - max(l1, l2) > 2:
                    return True
            if av and bv and abs(a0[0] - b0[0]) < gap:
                l1, h1 = sorted((a0[1], a1[1])); l2, h2 = sorted((b0[1], b1[1]))
                if min(h1, h2) - max(l1, l2) > 2:
                    return True
    return False


def blocked(seg, rects, pad=3):
    """rects：[(x, y, w, h)]，已去掉这条线自己两端的模块。"""
    (x0, y0), (x1, y1) = seg
    lx, hx = sorted((x0, x1)); ly, hy = sorted((y0, y1))
    return any(lx < rx + rw + pad and hx > rx - pad and ly < ry + rh + pad and hy > ry - pad
               for rx, ry, rw, rh in rects)


def _clean(Q):
    out = [Q[0]]
    for q in Q[1:]:
        if abs(q[0] - out[-1][0]) + abs(q[1] - out[-1][1]) > .5:
            out.append(q)
    # 同向相邻的两段并成一段
    i = 1
    while i < len(out) - 1:
        a, b, c = out[i - 1], out[i], out[i + 1]
        if (abs(a[0] - b[0]) < .5 and abs(b[0] - c[0]) < .5) or (abs(a[1] - b[1]) < .5 and abs(b[1] - c[1]) < .5):
            out.pop(i)
        else:
            i += 1
    return out


def one_jog(P, rects, others):
    """P 是拐点序列（起点、各拐点、终点）。能去掉一折就返回新序列，否则 None。"""
    if len(P) < 4:
        return None
    base = ncross(list(zip(P, P[1:])), others)
    for i in range(1, len(P) - 2):
        a1, b1 = P[i], P[i + 1]
        dx, dy = a1[0] - b1[0], a1[1] - b1[1]
        Q = P[:i + 1] + [(x + dx, y + dy) for x, y in P[i + 2:]]
        Q[-1] = P[-1]
        lo, ln_, qo = P[-2], P[-1], Q[-2]
        if (ln_[0] - lo[0]) * (ln_[0] - qo[0]) < 0 or (ln_[1] - lo[1]) * (ln_[1] - qo[1]) < 0:
            continue                                   # 进线方向反了
        if abs(Q[-1][0] - Q[-2][0]) > .5 and abs(Q[-1][1] - Q[-2][1]) > .5:
            continue                                   # 最后一段成了斜线
        Q = _clean(Q)
        if len(Q) >= len(P):
            continue
        # 第一段的方向也不能变（出线方向）
        if len(Q) >= 2:
            p0, p1, q1 = P[0], P[1], Q[1]
            if (p1[0] - p0[0]) * (q1[0] - p0[0]) < 0 or (p1[1] - p0[1]) * (q1[1] - p0[1]) < 0:
                continue
            if abs(p1[0] - p0[0]) < .5 and abs(q1[0] - p0[0]) > .5:
                continue
            if abs(p1[1] - p0[1]) < .5 and abs(q1[1] - p0[1]) > .5:
                continue
        segs = list(zip(Q, Q[1:]))
        if any(abs(x0 - x1) > .5 and abs(y0 - y1) > .5 for (x0, y0), (x1, y1) in segs):
            continue
        if any(blocked(sg, rects) for sg in segs):
            continue
        if ncross(segs, others) > base:
            continue
        old = list(zip(P, P[1:]))
        if too_close([sg for sg in segs if sg not in old], others):
            continue
        return Q
    return None


def straighten(skel, ends, rects):
    """skel：每条线的拐点序列；ends：每条线两端模块的 id；rects：{id: (x, y, w, h)}。
    反复拉直直到没有能去掉的折。返回 (新骨架, 拉直了几处)。"""
    skel = [list(map(tuple, p)) for p in skel]
    n = 0
    changed = True
    while changed:
        changed = False
        for i, P in enumerate(skel):
            rr = [v for k, v in rects.items() if k not in ends[i]]
            others = [sg for j, Q in enumerate(skel) if j != i for sg in zip(Q, Q[1:])]
            Q = one_jog(P, rr, others)
            if Q is not None:
                skel[i] = Q
                n += 1
                changed = True
    return skel, n


def _on(pt, seg, tol=1.5):
    (x0, y0), (x1, y1) = seg
    if abs(x0 - x1) < .5:
        return abs(pt[0] - x0) < tol and min(y0, y1) - tol <= pt[1] <= max(y0, y1) + tol
    return abs(pt[1] - y0) < tol and min(x0, x1) - tol <= pt[0] <= max(x0, x1) + tol


def touches(skel):
    """两条线在拐点处相接（判据 G22 的骨架版）：返回 [(i, j, 拐点序号)]。"""
    out = []
    for i, P in enumerate(skel):
        for j, Q in enumerate(skel):
            if i == j:
                continue
            for k in range(1, len(P) - 1):
                if any(_on(P[k], sg) for sg in zip(Q, Q[1:])):
                    out.append((i, j, k))
    return out


def separate(skel, ends, rects):
    """把相接的两条线错开：平移相接处的中间一段（不动连端口的首末段），
    不穿模块、不加交叉、不贴别的线、不生新的相接才算。返回 (新骨架, 错开了几处)。"""
    skel = [list(map(tuple, p)) for p in skel]
    n = 0
    for _ in range(6):
        tt = touches(skel)
        if not tt:
            break
        i, j, k = tt[0]
        P = skel[i]
        done = False
        for seg_j in (k - 1, k):                  # 拐点两侧的段
            if seg_j < 1 or seg_j > len(P) - 3:
                continue
            a, b = P[seg_j], P[seg_j + 1]
            vert = abs(a[0] - b[0]) < .5
            for d in (12, -12, 24, -24, 36, -36):
                Q = list(P)
                if vert:
                    Q[seg_j] = (a[0] + d, a[1]); Q[seg_j + 1] = (b[0] + d, b[1])
                else:
                    Q[seg_j] = (a[0], a[1] + d); Q[seg_j + 1] = (b[0], b[1] + d)
                segs = list(zip(Q, Q[1:]))
                rr = [v for kk, v in rects.items() if kk not in ends[i]]
                if any(blocked(sg, rr) for sg in segs):
                    continue
                others = [sg for m, R in enumerate(skel) if m != i for sg in zip(R, R[1:])]
                if ncross(segs, others) > ncross(list(zip(P, P[1:])), others):
                    continue
                if too_close([sg for sg in segs if sg not in list(zip(P, P[1:]))], others):
                    continue
                trial = skel[:i] + [Q] + skel[i + 1:]
                if len(touches(trial)) >= len(tt):
                    continue
                skel[i] = Q
                n += 1
                done = True
                break
            if done:
                break
        if not done:
            break
    return skel, n
