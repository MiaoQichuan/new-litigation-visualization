#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V0 的全部自检：引擎各环节、出图与同一编号核对、真实运行查出的缺陷回归、材料格式。
变异测试（每条防护拆掉都要被发现）较慢，单独跑：python tests/mutants.py"""
import os, subprocess, sys
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8")
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__))
fails = 0
for name, f in (("引擎各环节：状态、三问、进料核对、方案、律师决定", "test_engine.py"),
                ("出图、台账与同一编号核对", "test_e4.py"),
                ("真实运行查出的缺陷回归（记载不一、重点、风格、代理方、改事项名、留痕……）", "test_e5fix.py"),
                ("材料格式：文字稿、Word、PDF；乱码与图片说清怎么办", "test_formats.py")):
    r = subprocess.run([sys.executable, os.path.join(HERE, f)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0
    fails += not ok
    print(("  OK    " if ok else "  FAIL  ") + name + ("" if ok else "\n" + (r.stdout + r.stderr)[-1200:]))
print("\n全部通过" if not fails else f"\n{fails} 项不过"); sys.exit(1 if fails else 0)
