# -*- coding: utf-8 -*-
"""判据不过时的补救：由省到费，一档一档试，哪一档出了全过的图就停。

缪律师（2026-12-05）：博主事件里反反复复出现的明显错误要解决；不能改得比之前差；
也不能像 V2 那样耗费很多资源、特别复杂。所以：

  判据全过的图一律不进这里，一个字节都不动（随包示例图因此不变）；
  原图永远是候选之一，补救出来的图判不过的条数更多就不用，所以不会更差；
  前几档只在已有布局上改，不重新求解，几乎不花时间；
  最后一档才换排法，候选数有上限。

各档：
  1 拉直　　去掉能去掉的折（straighten.py，与判据 G20 同一套规则）
  2 量准字　关系名按图上实际字号放（原先按 9.5 号算、按 12 号画）
  3 端口按方位排　同一边的几个端口，按对端在左在右排次序（port_offsets.ORDER_BY_DIRECTION）；
          缪律师看图指出：左边来的线占了右边的端口，一出模块就横穿另一条线
  4 换走法　同一排法，允许朝前的线进被直连占着的上下边（port_plan.SHARE_FORWARD）
  6 小图穷举　排法总数不大时全排一遍粗分，取前几名精修（启发式会漏）
  5 换排法　同一网格及其转置，启发式求解取前几名，每个再做 1、2
"""
import sys, os, importlib, time, itertools

HERE = os.path.dirname(os.path.abspath(__file__))
ALT_TOPK = 4          # 第 4 档：每个网格取前 2×ALT_TOPK 个排法进池，池里按粗分精修前 3×ALT_TOPK 个
ALT_BUDGET = 25.0     # 第 4 档最多花几秒（本机 9 个模块精修一个约 1 秒）


ENUM_MAX = 400000     # 第 6 档：排法总数不超过这个才穷举（9 个模块放 3×3 共 36 万种，粗分本机约 4 秒）
ENUM_TOP = 10         # 第 6 档：粗分前几个进精修


def _canon(a, g):
    """左右、上下镜像是同一张图。"""
    r, c = g
    return min(tuple(sorted((k, ((r - 1 - y) if fy else y, (c - 1 - x) if fx else x)) for k, (y, x) in a.items()))
               for fy in (0, 1) for fx in (0, 1))


def _with(L, **kw):
    M = dict(L)
    M.update(kw)
    return M


def _ends(edges):
    return [{e["from"], e["to"]} for e in edges]


def _straight(L, edges):
    """拉直多余的折，再把在一点相接的两条线错开（判据 G20、G22）。"""
    import straighten
    rects = {k: tuple(v) for k, v in L["rects"].items()}
    sk, n = straighten.straighten(L["skel"], _ends(edges), rects)
    sk, m = straighten.separate(sk, _ends(edges), rects)
    return (_with(L, skel=[[list(p) for p in q] for q in sk]), n + m)


def _geometry(nodes, edges, L):
    """取回求解用的模块尺寸与行列间距，与 lookup.run 同一口径。"""
    import lookup
    solver_nodes = [dict(id=n["id"], name=n["name"], group=n["kind"]) for n in nodes]
    E = [(e["from"], e["to"]) for e in edges]
    d = lookup.plan(solver_nodes, E)
    if L.get("tall") and not d.get("tall"):
        d["tall"] = True
        d["node"], d["row"] = [140, 78], 260
    root = os.path.join(HERE, "tall") if d.get("tall") else HERE
    if sys.path[0] != root:
        sys.path.insert(0, root)
    import optimize, layout_heuristic
    importlib.reload(optimize)
    importlib.reload(layout_heuristic)
    return solver_nodes, E, d, optimize, layout_heuristic


def _flags(optimize, share, order):
    """设走线开关，返回旧值以便还原。"""
    pp = sys.modules[optimize.plan.__module__]
    po = sys.modules[optimize.assign_offsets.__module__]
    old = (getattr(pp, "SHARE_FORWARD", False), getattr(po, "ORDER_BY_DIRECTION", False))
    pp.SHARE_FORWARD, po.ORDER_BY_DIRECTION = share, order
    return old


def _layout_from(L, a, d, optimize, E, rounds):
    NW, NH = d["node"]
    ROW, COL = d["row"], d["col"]
    pos = {k: (v[1] * COL + 70, v[0] * ROW + NH / 2) for k, v in a.items()}
    rects = {k: (v[1] * COL, v[0] * ROW, NW, NH) for k, v in a.items()}
    _, sk, sc = optimize.refine(pos, rects, E, rounds=rounds)
    return _with(L, rects={k: list(v) for k, v in rects.items()},
                 skel=[[list(p) for p in q] for q in sk], score=list(sc), node=[NW, NH])


def tiers(nodes, edges, L):
    """按由省到费的次序给出 (档名, 候选布局列表) 。列表惰性生成。"""
    s1, n1 = _straight(L, edges)
    if n1:
        yield "拉直", [s1]
    yield "量准字", [_with(s1, label_fit=True)]

    def t3(modes):
        out = []
        try:
            solver_nodes, E, d, optimize, _ = _geometry(nodes, edges, L)
            ROW, COL = d["row"], d["col"]
            a = {k: (round(v[1] / ROW), round(v[0] / COL)) for k, v in L["rects"].items()}
            for share, order in modes:
                old = _flags(optimize, share, order)
                try:
                    M = _layout_from(L, a, d, optimize, E, d["fine"])
                except Exception:
                    continue
                finally:
                    _flags(optimize, *old)
                M, _ = _straight(M, edges)
                out.append(_with(M, label_fit=True))
        except Exception:
            pass
        return out
    yield "端口按方位排", t3([(False, True)])
    yield "换走法", t3([(True, False), (True, True)])

    def t4():
        out = []
        try:
            solver_nodes, E, d, optimize, lh = _geometry(nodes, edges, L)
            pp = sys.modules[optimize.plan.__module__]
            import math
            g = tuple(L["grid"])
            n = len(nodes)
            c_ = math.ceil(math.sqrt(n))
            grids = []
            for gg in [g, (g[1], g[0])] + [tuple(x) for x in d.get("grids") or []] + [(math.ceil(n / c_), c_), (c_, c_)]:
                for x in (gg, (gg[1], gg[0])):
                    if x[0] * x[1] >= n and x not in grids and (L.get("shape") != "wide" or x[1] >= x[0]):
                        grids.append(x)
            pool, seen = [], set()
            for gg in grids:
                try:
                    res = lh.solve_large(solver_nodes, E, gg, restarts=12, sweeps=30, topk=ALT_TOPK * 2)
                except Exception:
                    continue
                for c, a in res:
                    k_ = (gg, _canon(a, gg))
                    if k_ not in seen:
                        seen.add(k_)
                        pool.append((c, gg, a))
            pool.sort(key=lambda x: x[0])
            t0 = time.time()
            for c, gg, a in pool[:ALT_TOPK * 3]:
                if time.time() - t0 > ALT_BUDGET:
                    break
                for share in (False, True):
                    old = _flags(optimize, share, True)
                    try:
                        M = _layout_from(L, a, d, optimize, E, d["fine"])
                    except Exception:
                        continue
                    finally:
                        _flags(optimize, *old)
                    M, _ = _straight(_with(M, grid=list(gg)), edges)
                    out.append(_with(M, label_fit=True))
        except Exception:
            pass
        return out
    yield "换排法", t4()

    def t5():
        """小图穷举：前一档启发式只从几个起点爬山，实测会漏掉不绕外围的排法
        （江州变体 v3b：原型穷举 3×3 找得到零交叉、不出外围的，启发式找不到）。
        只在排法总数不超过 ENUM_MAX 时做，粗分取前 ENUM_TOP 个精修。"""
        out = []
        try:
            solver_nodes, E, d, optimize, _ = _geometry(nodes, edges, L)
            from layout_solver import score as basic
            import math
            g = tuple(L["grid"])
            n = len(nodes)
            slots = [(r, c) for r in range(g[0]) for c in range(g[1])]
            if math.perm(len(slots), n) > ENUM_MAX:
                return out
            ids = [x["id"] for x in solver_nodes]
            seen, cand = set(), []
            for perm in itertools.permutations(slots, n):
                a = dict(zip(ids, perm))
                cand.append((basic(a, solver_nodes, E), a))
            cand.sort(key=lambda x: x[0])
            picked = []
            for c, a in cand:
                k_ = _canon(a, g)
                if k_ in seen:
                    continue
                seen.add(k_)
                picked.append(a)
                if len(picked) >= ENUM_TOP:
                    break
            t0 = time.time()
            for a in picked:
                if time.time() - t0 > ALT_BUDGET:
                    break
                for share in (False, True):
                    old = _flags(optimize, share, True)
                    try:
                        M = _layout_from(L, a, d, optimize, E, d["fine"])
                    except Exception:
                        continue
                    finally:
                        _flags(optimize, *old)
                    M, _ = _straight(M, edges)
                    out.append(_with(M, label_fit=True))
        except Exception:
            pass
        return out
    yield "小图穷举", t5()


def fails(gres):
    return [x["name"] for x in gres if not x["ok"]]


def crossings(gres):
    import re
    for x in gres:
        if x["name"] == "G6":
            m = re.search(r"(\d+) 处", x["msg"])
            return int(m.group(1)) if m else 0
    return 0


NEW = {"G14", "G15", "G16", "G17", "G18", "G19", "G20", "G21", "G22"}


def key(gres, L):
    """先比原有判据（穿模块、线重叠、箭头……）不过几条，再比新判据，再比交叉、拐弯。
    原有判据管的是图对不对，新判据管的是明显难看；换来的图绝不能拿前者换后者。"""
    f = fails(gres)
    bends = sum(max(0, len(p) - 2) for p in L["skel"])
    return (sum(1 for x in f if x not in NEW), len(f), crossings(gres), bends)
