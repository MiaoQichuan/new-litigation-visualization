#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底稿核心的全部自检：核对器（好底稿过、坏底稿拦）、修错前置、版本迁移、变形测试。用法：python tests/run_checks.py"""
import os, subprocess, sys
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__))
fails = 0
for name, f in (("核对器：好底稿过、坏底稿全拦", "test_core.py"), ("修错前置与格式宽容", "test_autofix.py"),
                ("版本迁移：升版前后核对一致", "test_registry.py"), ("变形测试：改坏全拦、等价改写不误报", "metamorphic.py"),
                ("投影进 V2、V3、V4，写法照规矩（一件事几行、日期不详、期限、译文、识读稿）", "test_91.py"),
                ("其余模块接底稿：V5、V8、V1、V6、V7 出成、同一编号核对、改坏全拦", "test_more.py"),
                ("从底稿出图（draw.py）：好底稿出图过核对、坏底稿不出图", "test_draw.py"),
                ("依赖守卫：只硬依赖标准库、jsonschema、openpyxl，其余第三方包都可选", "test_deps.py")):
    r = subprocess.run([sys.executable, os.path.join(HERE, f)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0
    fails += not ok
    print(("  OK    " if ok else "  FAIL  ") + name + ("" if ok else "\n" + (r.stdout + r.stderr)[-800:]))
print("\n全部通过" if not fails else f"\n{fails} 项不过"); sys.exit(1 if fails else 0)
