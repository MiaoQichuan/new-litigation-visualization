#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V0 规范引擎的入口。引擎本体在插件的 core/engine/scripts/nlv.py（与底稿核心放在一起，V1—V8 共用），
这里只转过去，命令与参数完全相同，免得两处各放一份代码。"""
import os, runpy, sys
ENGINE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "core", "engine", "scripts", "nlv.py"))
if not os.path.isfile(ENGINE):
    raise SystemExit("找不到引擎本体 core/engine/scripts/nlv.py。V0 规范引擎要整个插件一起装（它调用 V1—V8 与底稿核心），不能单独拷走这个技能目录。")
sys.argv[0] = ENGINE
runpy.run_path(ENGINE, run_name="__main__")
