#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依赖守卫（2026-12-07）：V0 的代码与测试只许硬依赖标准库、jsonschema 与 openpyxl（V4 出 Excel 本来就要）；其余第三方包（openpyxl、pypdf、python-docx、
reportlab、python-pptx……）只能放在 try/except ImportError 里当可选，缺了要说清怎么办或跳过。
来历：PR #21、#22 在 GitHub 上连红两次——课件核对用了 python-pptx、PDF 测试用了 pypdf，本机装着、CI 和律师电脑上不一定有。"""
import ast, os, sys
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SK = os.path.normpath(os.path.join(ROOT, "..", "skills"))
REQUIRED_OK = {"jsonschema", "openpyxl"}   # openpyxl：大事记表（V4）出 Excel 本来就要，插件版随包带
local = set()
for a, _, fs in os.walk(ROOT):
    local |= {f[:-3] for f in fs if f.endswith(".py")}
for a, _, fs in os.walk(SK):              # 引擎会调用各模块的脚本（如 V2 的 read_source），它们算本插件内的模块
    local |= {f[:-3] for f in fs if f.endswith(".py")}
std = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}
bad = []
def guarded(node, parents):
    return any(isinstance(p, ast.Try) and any((h.type is None) or ("ImportError" in ast.unparse(h.type) or "Exception" in ast.unparse(h.type))
                                             for h in p.handlers) for p in parents)
def walk(node, parents, path):
    for ch in ast.iter_child_nodes(node):
        if isinstance(ch, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in ch.names] if isinstance(ch, ast.Import) else ([ch.module] if ch.module and ch.level == 0 else [])
            for n in names:
                top = n.split(".")[0]
                if top in std or top in local or top in REQUIRED_OK:
                    continue
                if not guarded(ch, parents):
                    bad.append(f"{os.path.relpath(path, ROOT)}:{ch.lineno} 硬依赖 {top}")
        walk(ch, parents + [ch], path)
n = 0
for a, _, fs in os.walk(ROOT):
    for f in fs:
        if f.endswith(".py"):
            p = os.path.join(a, f); n += 1
            walk(ast.parse(open(p, encoding="utf-8").read()), [], p)
ok = not bad
print(("  OK    " if ok else "  FAIL  ") + f"V0 的 {n} 个 Python 文件只硬依赖标准库、jsonschema、openpyxl，其余第三方包都是可选" + ("" if ok else "：\n    " + "\n    ".join(bad)))
# 反向验证：守卫自己能报错
_t = ast.parse("import pptx\n"); bad2 = []
for ch in ast.iter_child_nodes(_t):
    if isinstance(ch, ast.Import) and ch.names[0].name not in std and not guarded(ch, []): bad2.append(1)
print(("  OK    " if bad2 else "  FAIL  ") + "反向验证：不加 try 的 import pptx 会被抓住")
sys.exit(0 if ok and bad2 else 1)
