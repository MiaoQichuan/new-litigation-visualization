# -*- coding: utf-8 -*-
"""拆掉就失败：每条防护拆掉后，test_engine.py、test_e4.py、test_e5fix.py 至少一份必须变红。"""
import os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "..", "scripts", "nlv.py"), encoding="utf-8").read()
MUTANTS = {
    "去掉状态指纹核对": ("    if _digest(st) != seal:", "    if False:"),
    "含糊受众不再改问（取第一个）": ("        if len(set(hits)) != 1:", "        if not hits:"),
    "兜底不标来源": ('dict(value=v, source="兜底"', 'dict(value=v, source="律师原话"'),
    "空格子照常出目标": ('        if cell.startswith("空"):\n            why', '        if False:\n            why'),
    "受限格子不问律师": ('        if restricted and "受限确认" not in st["said"]:', '        if False:'),
    "二审不读作审查": ('        if lvl in ("二审", "再审") and aud in ("审判人员", "办案人员"):', '        if False:'),
    "交易时间也兜底": ('        if v is None:\n            raise', '        if False:\n            raise'),
    "不查越批引用": ('            if r.get("d") != b["d"] or', '            if False and r.get("d") != b["d"] or'),
    "退回不计次数": ('    n = st["retry"].get(b["key"], 0) + 1', '    n = 0'),
    "停下后照收": ('    if b is None or st.get("blocked"):', '    if b is None:'),
    "不按 V0 核心核照录": ('    errs, _ = core.check(base_of(st2, els))', '    errs = []'),
    "材料类型不问律师": ('    if "--as" not in files:', '    if False:'),
    "同意不绑方案指纹": ('        ok = st.get("approval", {}).get("fp") == pl["fp"]', '        ok = bool(st.get("approval"))'),
    "你看着办也算同意": ('        yes = any(w in text for w in ["同意", "可以", "行", "好", "出图", "按这个"])', '        yes = True'),
    "出图失败记成已出": ('led.append(dict(m="V4", name="大事记简表", ok=r4 == 0,', 'led.append(dict(m="V4", name="大事记简表", ok=True,'),
    "记载不一不问律师": ('            if f"D-{f}" not in st["said"]:', '            if False:'),
    "记载不一你看着办仍卡住": ('        if "先不定" in text or "不定" in text or leave:', '        if "先不定" in text or "不定" in text:'),
    "模型定的类型不标待确认": ('kind_by=("律师" if by == "律师" else "模型建议、待律师确认")', 'kind_by="律师"'),
    "方案不列待确认的类型": ('for m in st["materials"] if m.get("kind_by", "律师") != "律师"],', 'for m in st["materials"] if False],'),
    "同意处的修改不认": ('            ch = change_of(st, text)\n            if ch:', '            ch = None\n            if ch:'),
    "缺图时核对照崩": ('f"{out}/v4" if "V4" in okm else "-"]', 'f"{out}/v4"]'),
    "重复材料照收": ('        if h in seen:', '        if False:'),
    "金额记载不一不问": ('        elif da:\n            out.append((e["id"], am))', '        elif False:\n            out.append((e["id"], am))'),
    "决定与质检不进底稿": ('changes=trail(st), qc=qc_of(st))', 'changes=[], qc=[])'),
    "点名也出不认": ("            if alts:\n                st[\"extra\"]", "            if False:\n                st[\"extra\"]"),
    "日期挡住金额": ('        if dd and da:', '        if False:'),
    "同一份材料几条记载认不出": ('            if not idx and len(names) > 1:', '            if False:'),
    "同一句不提示": ('    same = len({(r["d"], r.get("ln"), r.get("q")) for _, r in opts}) == 1', '    same = False'),
    "看板给对外受众": ('    if set(st["coords"]["受众"]["value"] and [st["coords"]["受众"]["value"]]) <= {"团队内部", "自己"} and "V8" in ids:', '    if "V8" in ids:'),
    "其余模块不核同一编号": ('        if "V6" in want or "V8" in want:\n            rc6', '        if False:\n            rc6'),
    "不做修错前置": ('    tmp = base_of(st, els); fixed, flog = autofix.fix(tmp)', '    tmp = base_of(st, els); fixed, flog = tmp, []'),
    "重点不限两处": ('    if len(picked) > 2:', '    if False:'),
    "重点不进底稿": ('                **({"focus": st["focus"]} if st.get("focus") else {}),', ''),
    "不问风格": ('        if not st.get("style"):\n            return dict(who="律师", ask="S"', '        if False:\n            return dict(who="律师", ask="S"'),
    "默认风格不标明": ('            st["style"] = dict(value="奇川风", source="默认（律师没选）", said=text)', '            st["style"] = dict(value="奇川风", source="律师原话", said=text)'),
    "关系图不按所选风格": ('"--choice", f"{out}/v3-choice.json"])', '])'),
    "不问代理方": ('        if "P" not in st["said"]:\n            # 代理方', '        if False:\n            # 代理方'),
    "代理方对不上也猜": ('    return None, f"「{text}」对不上底稿里的哪一方。"', '    return [subs[0]["id"]] if subs else [], None'),
    "出图被拦不让改": ('        if fx and st.get("fix_tries", 0) < MAX_RETRY:', '        if False:'),
    "改了事项名不重出图": ('            st = render(case, st)\n        t = next_task(st)', '            pass\n        t = next_task(st)'),
    "疑似同一笔不提醒": ('    for n in pl.get("notices") or []:', '    for n in []:'),
    "不按行号补定位": ('                elements=with_loc(list(st["elements"]) + list(extra)),', '                elements=list(st["elements"]) + list(extra),'),
}
bad = []
PLUGIN = os.path.normpath(os.path.join(HERE, "..", "..", ".."))      # plugins/mqc-nlv
ME = os.path.basename(os.path.normpath(os.path.join(HERE, "..")))


def sandbox(src):
    """临时目录里摆成与插件同样的相对位置（core 与其余模块用链接），只换掉引擎本身，
    否则测试会因为找不到核心或其余模块而「变红」，那不算抓到变异。返回 (根目录, 测试目录)。"""
    root = tempfile.mkdtemp()
    os.symlink(os.path.join(PLUGIN, "core"), os.path.join(root, "core"))
    sk = os.path.join(root, "skills"); os.makedirs(sk)
    for x in os.listdir(os.path.join(PLUGIN, "skills")):
        if x != ME:
            os.symlink(os.path.join(PLUGIN, "skills", x), os.path.join(sk, x))
    me = os.path.join(sk, ME); os.makedirs(os.path.join(me, "scripts"))
    open(os.path.join(me, "scripts", "nlv.py"), "w", encoding="utf-8").write(src)
    shutil.copy(os.path.join(HERE, "..", "scripts", "spec_tables.py"), os.path.join(me, "scripts"))
    shutil.copytree(HERE, os.path.join(me, "tests"), ignore=shutil.ignore_patterns("__pycache__"))
    return root, os.path.join(me, "tests")


def tests_pass(d):
    """依次跑三份测试，有一份变红就停（只要证明「拆掉会被发现」，不必三份都跑完）。快的在前。"""
    for f in ("test_engine.py", "test_e4.py", "test_e5fix.py"):
        r = subprocess.run([sys.executable, os.path.join(d, f)], capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            return False
    return True


root, d = sandbox(SRC)
ctrl = tests_pass(d); shutil.rmtree(root, ignore_errors=True)
print(("  OK    " if ctrl else "  FAIL  ") + "对照：不改代码时，临时目录里测试全过")
if not ctrl:
    sys.exit(1)
def one(item):
    name, (a, b) = item
    assert a in SRC, name
    root, d = sandbox(SRC.replace(a, b, 1))
    try:
        return name, not tests_pass(d)
    finally:
        shutil.rmtree(root, ignore_errors=True)


from concurrent.futures import ThreadPoolExecutor      # 各变异各在自己的临时目录，互不相干，两个一起跑
with ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
    only = sys.argv[1:]          # 只跑点名的几条（调试用）；不点名跑全部
    for name, ok in ex.map(one, [x for x in MUTANTS.items() if not only or x[0] in only]):
        print(("  OK    " if ok else "  FAIL  ") + f"拆掉「{name}」测试变红")
        if not ok:
            bad.append(name)
print(f"\n{len(bad)} 条防护拆掉后测试仍绿" if bad else "\n每条防护拆掉都会被测试发现")
sys.exit(1 if bad else 0)
