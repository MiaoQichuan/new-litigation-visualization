#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模型产出的事实行校验器。零第三方依赖。
黄金律：模型读懂意思，代码算和验。这里只做验，一条不成立即拒绝出表。
判据编号对应 references/extraction.md 的 A/B/C/D/E 五组。
"""
import json, re, sys
from pathlib import Path
from collections import defaultdict

REF = Path(__file__).resolve().parent.parent / "references"
VERBS = json.loads((REF/"verbs.json").read_text("utf-8"))["verbs"]
BAN   = json.loads((REF/"ban.json").read_text("utf-8"))["words"]
VERBS_BY_LEN = sorted(VERBS, key=len, reverse=True)

PUNCT = set("，。、；：？！（）《》〈〉【】…—·,.;:?!()<>[]-– \t\n\u3000"
            "\u201c\u201d\u2018\u2019\"'")
def strip_p(s): return "".join(c for c in s if c not in PUNCT)

def is_subsequence(needle, hay):
    """B3：主要内容去标点后必须是源文本去标点后的子序列。"""
    it = iter(hay)
    return all(c in it for c in needle)

# B5 删字改义须确认：与时间轴大师共用一份判据（omission.py 的对齐与短片段三类词），不另写一份。
# 体检（2026-12-04）：子序列判据放行全部 10 例「删一两个字、意思反了」的主要内容（删「未」「不予」「部分」「及」）。
# 时间轴大师不在旁边（本模块单独安装）时，这一项照实说「未核」，不假装做过。
def _omission():
    import importlib.util
    p = Path(__file__).resolve().parent.parent.parent / "mqc-timeline-master" / "scripts" / "omission.py"
    if not p.is_file():
        return None
    spec = importlib.util.spec_from_file_location("v2_omission", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

SENT = re.compile(r"[^。；！？\n]+[。；！？]?")

def deletions(content, source, OM):
    """主要内容在源文本里对应的那一句（或相邻两句）里，被删掉的短片段若改变意思，返回 [(类, 词, 片段, 原句)]。"""
    sents = [x for x in SENT.findall(source or "") if x.strip()]
    cands = sents + [a + b for a, b in zip(sents, sents[1:])]
    sc = strip_p(content)
    hit = [x for x in cands if is_subsequence(sc, strip_p(x))]
    if not hit:
        return []
    src = min(hit, key=len)
    spans = OM.align(content, src)
    if not spans:
        return []
    out = []
    a = OM._norm(src)
    for s_, e_ in spans:
        seg = a[s_:e_]
        hits = OM.short_hits(seg) or [(c, w) for c, w in OM.key_hits(seg)]   # 长片段：限制性表述（条件、期限、金额……）
        for cat, w in hits[:1]:
            out.append((cat, w, seg, src.strip()))
    return out

class Report:
    def __init__(self): self.errs=[]; self.confirm=[]; self.unchecked=[]
    def bad(self, code, fid, msg): self.errs.append((code, fid, msg))
    def dump(self):
        for fid, cat, w, seg, src in self.confirm:
            print(f"  须确认 B5  {fid}  删去「{seg}」（{cat}：{w}），意思可能变了。原句：{src[:60]}")
        if self.confirm:
            print(f"  交付前须律师确认：{len(self.confirm)} 处删字改义（不拒绝出表，但交付清单里逐条列出）")
        for x in self.unchecked:
            print(f"  未核 B5  {x}")
        if not self.errs:
            print("  全部通过"); return 0
        for c,f,m in self.errs: print(f"  FAIL {c}  {f}  {m}")
        print(f"\n  共 {len(self.errs)} 处不合规，拒绝出表")
        return 1

def check(cf, sources=None):
    R=Report(); F=cf["facts"]
    OM = _omission() if sources else None
    if sources and OM is None:
        R.unchecked.append("时间轴大师不在旁边，删字改义检查没有做")
    mids={m["mid"] for m in cf["materials"]}
    pids={p["pid"] for p in cf["parties"]}
    fids=[f["fid"] for f in F]

    for f in F:
        fid=f["fid"]; t=f.get("item","")
        # C 事项标题
        if not next((x for x in VERBS_BY_LEN if t.startswith(x)), None):
            R.bad("C2",fid,f"动词不在封闭表内：{t}（补 verbs.json，不得自行造词）")
        if len(t)>15: R.bad("C3",fid,f"标题 {len(t)} 字，超过 15 字：{t}")
        hit=[w for w in BAN if w in t]
        if hit: R.bad("C4",fid,f"标题含定性词 {hit}：{t}")
        if t.count("《")!=t.count("》"): R.bad("C5",fid,f"书名号不配对：{t}")
        # B 主要内容
        c=f.get("content","")
        if not c: R.bad("B1",fid,"主要内容为空")
        if sources and f.get("mid") in sources:
            if not is_subsequence(strip_p(c), strip_p(sources[f["mid"]])):
                R.bad("B3",fid,"主要内容不是源文本的子序列（疑似改写或概括）")
            elif OM:
                for cat, w, seg, src in deletions(c, sources[f["mid"]], OM):
                    R.confirm.append((fid, cat, w, seg, src))
        # D 日期
        dc=f.get("date_certainty")
        if dc not in ("exact","month","year","range"):
            R.bad("D2",fid,f"日期精度缺失或非四档之一：{dc}")
        else:
            d=f.get("date","")
            pat={"exact":r"^\d{4}-\d{2}-\d{2}$","month":r"^\d{4}-\d{2}$",
                 "year":r"^\d{4}$","range":r"^\d{4}-\d{2}-\d{2}/\d{4}-\d{2}-\d{2}$"}[dc]
            if not re.fullmatch(pat,d):
                R.bad("D1",fid,f"日期写法与精度不符：{dc} 档应形如 {pat}，实为 {d!r}")
        # 图像来源：medium 必须与材料一致，且必须能在产物上标明
        med=f.get("medium")
        mm=next((m for m in cf["materials"] if m["mid"]==f.get("mid")),None)
        if med not in (None,"text","image"):
            R.bad("I1",fid,f"medium 非法：{med}")
        if mm and med and mm.get("medium") in ("image","transcript") and med!="image":
            R.bad("I1",fid,f"材料 {mm['mid']} 是读图来源，事实的 medium 应为 image，实为 {med}")
        if not isinstance(f.get("new_evidence",False),bool):
            R.bad("E5",fid,f"new_evidence 必须是布尔值，实为 {f.get('new_evidence')!r}")
        # E 模型不作判断
        if f.get("iid") not in (None,""):
            R.bad("E2",fid,"争点归属须留空，由律师在母表内填写")
        for k in ("bold","emphasis","favourable","stance"):
            if f.get(k) not in (None,"",False):
                R.bad("E1",fid,f"模型不得填写判断字段：{k}")
        exp = "有书证" if f.get("evidence_no") else "仅当事人陈述"
        if f.get("evidence_status")!=exp:
            R.bad("E4",fid,f"证据状态须由有无证据编号机械决定：应为 {exp}，实为 {f.get('evidence_status')}")
        # 引用完整性
        if f.get("mid") not in mids: R.bad("C5",fid,f"材料编号不存在：{f.get('mid')}")
        if not f.get("locator"): R.bad("A2",fid,"缺少页码或段落定位")
        if not set(f.get("parties",[]))<=pids: R.bad("A1",fid,"引用了主体表外的主体")
        if not set(f.get("relations",[]))<=set(fids): R.bad("E3",fid,"关联指向不存在的事实")

    # A2 同一份证据切成多条时，各条须共用同一材料编号（mid 是册子级，evidence_no 是证据级）
    by=defaultdict(set)
    for f in F:
        if f.get("evidence_no"): by[f["evidence_no"]].add(f.get("mid"))
    for no,ms in by.items():
        if len(ms)>1: R.bad("A2",no,f"同一证据编号跨了多本材料：{sorted(ms)}")
    # E4 无书证者必须进不确定清单
    un={u["fid"] for u in cf.get("uncertainties",[])}
    for f in F:
        if f["evidence_status"]=="仅当事人陈述" and f["fid"] not in un:
            R.bad("E4",f["fid"],"无书证的事实未列入不确定清单")
    # 这里一度加过一条 E6：同一句 why 重复出现即判为套话。
    # 示例数据当场证伪——两次交付设备都缺交付单据，两条事实写同一句说明是正当的。
    # 重复不等于套话，判据不成立，撤回。真正的套话问题由「证据编号那一类不出注」解决。
    return R

if __name__=="__main__":
    if {"-h", "--help"} & set(__import__("sys").argv[1:]):   # 只打印用法、什么都不做（原来会把 --help 当成文件名）
        getattr(__import__("sys").stdout, "reconfigure", lambda **k: None)(encoding="utf-8")
        print((__doc__ or "").strip() or "用法见本模块的 SKILL.md")
        raise SystemExit(0)
    try:                                   # 常见输入错误（路径、JSON、编码）说人话，不甩堆栈
        __import__("_cli_errors").install()
    except ImportError:
        pass
    # Windows 中文系统的控制台默认 GBK：不固定成 UTF-8，外部 AI（按 UTF-8 读）看到的是
    # 乱码。真实运行记录里，时间轴大师就因此让模型摸索了一轮编码。写法与其余 skill 一致。
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    cf=json.load(open(sys.argv[1],encoding="utf-8-sig"))
    src=json.load(open(sys.argv[2],encoding="utf-8-sig")) if len(sys.argv)>2 else None
    print(f"校验 {sys.argv[1]}（{len(cf['facts'])} 条事实）")
    sys.exit(check(cf,src).dump())
