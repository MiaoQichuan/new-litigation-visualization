# -*- coding: utf-8 -*-
"""端口位置：先满足对齐，再排其余。

先前一律按等分位 L*i/(k+1) 平均排布，这正是拉不直的根源：
某侧只有一条线时居中（70），对侧有两条时排成三分点（46.7 与 93.3），
两边天生对不上，本该直连的关系只好拐个弯。

平均排布是「没有别的要求时」的排法，不是规则本身。真正的规则是：
  1. 同行或同列相邻、两端相对的关系，位置由对齐决定，钉死
  2. 其余端口在剩下的空间里排，与已钉死的保持最小间距
钉死的位置取对侧的偏移；若两端都没被钉，取中点。
"""
import sys
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from relation_core import CAP, PORT_GAP

NW, NH = 140, 48
OPP = {"L": "R", "R": "L", "T": "B", "B": "T"}


# 端口按对端方位排（见 assign）。默认关：判据全过的图一个字节不动；判据不过时由 repair.py 打开重排。
ORDER_BY_DIRECTION = False


def side_len(side):
    return NW if side in "TB" else NH


def even_offsets(k, side):
    """没有对齐要求时的排法。"""
    if k <= 1:
        return [0.0]
    L = side_len(side)
    return [L * i / (k + 1) - L / 2 for i in range(1, k + 1)]


def needs_align(pos, a, b, sa, sb):
    """这条关系要不要对齐：两端相对，且两个主体同行或同列。"""
    if sb != OPP[sa]:
        return False
    if sa in "TB":
        return abs(pos[a][0] - pos[b][0]) < .5
    return abs(pos[a][1] - pos[b][1]) < .5


def assign(pos, edges, pplan):
    """返回 {edge_index: (side_a, off_a, side_b, off_b)}。

    off 是相对该边中点的偏移，直接可用，不再经过 (i, k) 换算。"""
    members = {}
    for i, (a, b) in enumerate(edges):
        sa, _, _, sb, _, _ = pplan[i]
        members.setdefault((a, sa), []).append((i, "out"))
        members.setdefault((b, sb), []).append((i, "in"))

    anchored = {}                      # (edge, role) -> offset，对齐钉死的
    for i, (a, b) in enumerate(edges):
        sa, _, _, sb, _, _ = pplan[i]
        if not needs_align(pos, a, b, sa, sb):
            continue
        na, nb = len(members[(a, sa)]), len(members[(b, sb)])
        # 谁那侧线少，谁的位置更自由，就以它为准；都只有一条时取中点
        off = 0.0 if (na == 1 and nb == 1) else None
        if off is None:
            off = 0.0 if na <= nb else 0.0
        anchored[(i, "out")] = off
        anchored[(i, "in")] = off

    out = {}
    placed = {}
    for (v, s), ms in members.items():
        L = side_len(s)
        half = L / 2 - 6
        fixed = [(m, anchored[m]) for m in ms if m in anchored]
        free = [m for m in ms if m not in anchored]
        used = [o for _, o in fixed]
        # 其余端口在剩余空间里排：从中点向两侧找，与已钉死的隔开
        if ORDER_BY_DIRECTION and free:
            # 缪律师看图指出（2026-12-05）：同一边进出的几条线，左边来的却占了右边的端口，
            # 一出模块就横穿另一条线。端口的左右（上下）次序要跟对端的方位一致。
            axis = 0 if s in "TB" else 1
            def _d(m):
                i, role = m
                other = edges[i][1] if role == "out" else edges[i][0]
                return pos[other][axis] - pos[v][axis]
            step = PORT_GAP / 2
            slots = [0.0]
            t = step
            while t <= half:
                slots += [t, -t]
                t += step
            neg = sorted([m for m in free if _d(m) < 0], key=lambda m: -_d(m))   # 离中线近的先占近处
            pos_ = sorted([m for m in free if _d(m) >= 0], key=_d)
            for grp, sign in ((pos_, 1), (neg, -1)):
                for m in grp:
                    best = None
                    for c in slots:
                        if c * sign < 0 or (c == 0 and sign < 0 and any(_d(x) >= 0 for x in free)):
                            continue
                        if all(abs(c - u) >= PORT_GAP for u in used):
                            best = c
                            break
                    if best is None:
                        for c in slots:
                            if all(abs(c - u) >= PORT_GAP for u in used):
                                best = c
                                break
                    if best is None:
                        best = even_offsets(len(ms), s)[len(used) % len(ms)]
                    used.append(best)
                    placed[m] = best
            free = []
        for m in free:
            best = None
            step = PORT_GAP / 2
            cand = [0.0]
            t = step
            while t <= half:
                cand += [t, -t]
                t += step
            for c in cand:
                if abs(c) > half:
                    continue
                if all(abs(c - u) >= PORT_GAP for u in used):
                    best = c
                    break
            if best is None:
                best = even_offsets(len(ms), s)[len(used) % len(ms)]
            used.append(best)
            placed[m] = best
        for m, o in fixed:
            placed[m] = o

    for i, (a, b) in enumerate(edges):
        sa, _, _, sb, _, _ = pplan[i]
        out[i] = (sa, placed[(i, "out")], sb, placed[(i, "in")])
    return out


def port_xy(pos, v, side, off):
    cx, cy = pos[v]
    return {"L": (cx - NW / 2, cy + off), "R": (cx + NW / 2, cy + off),
            "T": (cx + off, cy - NH / 2), "B": (cx + off, cy + NH / 2)}[side]
