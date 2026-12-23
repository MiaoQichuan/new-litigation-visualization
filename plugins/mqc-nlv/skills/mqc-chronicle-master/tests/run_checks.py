#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量自检入口。任何一节失败即整体失败。"""
import subprocess, sys, os, json
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
def run(title, cmd, cwd=ROOT):
    print(f"\n===== {title} =====")
    r=subprocess.run(cmd, cwd=cwd)
    return r.returncode
fails=0
fails+= run("摄入分派与完备性对账", [sys.executable, "tests/ingest_checks.py"])
fails+= run("下游 skill 叫法一致", [sys.executable, "tests/naming_checks.py"])
fails+= run("改坏验证", [sys.executable, "tests/break_tests.py"])   # 项数由脚本自己报，别写死
fails+= run("母表读回（争点、加黑、删字回到简表与 Word）", [sys.executable, "tests/master_checks.py"])
fails+= run("删字改义须确认（B5，与时间轴大师共用判据）", [sys.executable, "tests/delete_checks.py"])
fails+= run("蕴含核对（与时间轴大师共用规矩）", [sys.executable, "tests/entail_checks.py"])
fails+= run("样例底稿校验", [sys.executable, "scripts/check_facts.py", "tests/casefile.json"])
fails+= run("样例 · 文字型", [sys.executable, "scripts/check_facts.py", "examples/case-text-layer.json"])
fails+= run("样例 · 扫描件（含 B3 子序列核验）", [sys.executable, "scripts/check_facts.py",
            "examples/case-scanned.json", "examples/case-scanned-transcript.json"])
for _f in ["tests/casefile.json","examples/case-text-layer.json","examples/case-scanned.json"]:
    fails+= run(f"结构校验 {_f}", [sys.executable, "scripts/check_schema.py", _f])
import tempfile as _tf
if __name__ == "__main__":
    # Windows 中文控制台默认 GBK：这个脚本由 pipeline 以子进程方式调用，
    # 不固定成 UTF-8，外部 AI（按 UTF-8 读）看到的仍是乱码。
    import sys as _sys
    for _stream in (_sys.stdout, _sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
for _f in ["tests/casefile.json","examples/case-text-layer.json"]:
    fails+= run(f"渲染层 {_f}", [sys.executable, "tests/render_checks.py", _f])
for _f in ["tests/casefile.json","examples/case-text-layer.json"]:
    _ri=os.path.join(_tf.mkdtemp(),"ri.json")
    subprocess.run([sys.executable,"scripts/to_render.py",_f,_ri],cwd=ROOT,capture_output=True)
    fails+= run(f"简表 {_f}", [sys.executable, "tests/brief_checks.py", _ri])
# T4（2026-12-07，V0 终验）：原文里用了直角引号的（网页查询记录「楼盘信息」），主要内容照录，简表不拒；
# 我们自己生成的文字（事项）里出现直角引号，仍拒
_ri = os.path.join(_tf.mkdtemp(), "ri.json")
subprocess.run([sys.executable, "scripts/to_render.py", "tests/casefile.json", _ri], cwd=ROOT, capture_output=True)
_D = json.load(open(_ri, encoding="utf-8-sig"))
_D["rows"][0]["content"] = "页面显示：单元状态「可售」。"; json.dump(_D, open(_ri, "w", encoding="utf-8"), ensure_ascii=False)
_r = subprocess.run([sys.executable, "tests/brief_checks.py", _ri], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
_ok1 = "OK   T4" in _r.stdout
_D["rows"][0]["item"] = "签订「协议」"; json.dump(_D, open(_ri, "w", encoding="utf-8"), ensure_ascii=False)
_r = subprocess.run([sys.executable, "tests/brief_checks.py", _ri], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
_ok2 = "FAIL T4" in _r.stdout
print(("  OK  " if _ok1 and _ok2 else "  FAIL") + " 直角引号：原文照录的放行（%s），自己生成的仍拒（%s）" % (_ok1, _ok2))
fails += 0 if _ok1 and _ok2 else 1
# 端到端跑一次示例：出表那一层（build_xlsx / build_docx）原先没有日常覆盖，
# X 组判据只在 pipeline 里执行，把母表的主体列、证据状态、序号公式改坏全都漏过。
_out = _tf.mkdtemp()
fails+= run("端到端（示例 · 含交付物自检）",
            [sys.executable, "scripts/pipeline.py", "tests/casefile.json", "", _out])

print("\n===== 规格一致性 =====")
V=json.load(open(os.path.join(ROOT,"references/verbs.json"),encoding="utf-8"))["verbs"]
B=json.load(open(os.path.join(ROOT,"references/ban.json"),encoding="utf-8"))["words"]
ok = len(V)==len(set(V)) and len(B)==len(set(B)) and not (set(V)&set(B))
print(("  OK  " if ok else "  FAIL")+f" 动词表 {len(V)} 个、定性词表 {len(B)} 个，无重复、无交集")
fails += 0 if ok else 1
print("\n" + ("全部通过" if not fails else f"{fails} 节未通过"))
sys.exit(1 if fails else 0)
