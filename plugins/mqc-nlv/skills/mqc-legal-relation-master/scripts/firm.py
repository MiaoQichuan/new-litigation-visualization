# -*- coding: utf-8 -*-
"""自定义风格：规矩与实现只有一份，在 V1 的 firm_accent.py（V2 时间轴也用它）。
这里只把它接过来，判据脚本（route_guard 单独起进程跑）与 make.py 都 import firm。
单独分发时 V1 随包放在 vendor/v1/scripts，和 styles.py 一样先找那里。"""
import os as _os, sys as _sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_V1 = _os.path.normpath(_os.path.join(_HERE, "..", "vendor", "v1", "scripts"))
if not _os.path.exists(_os.path.join(_V1, "firm_accent.py")):
    _V1 = _os.path.normpath(_os.path.join(_HERE, "..", "..", "mqc-litigation-visual-redraw", "scripts"))
if _V1 not in _sys.path:
    _sys.path.insert(0, _V1)
from firm_accent import *            # noqa: F401,F403
from firm_accent import FirmError, BASE_ACCENT, QC_SUB, load, apply, normalize, sub_tint, contrast, patch_pptx   # noqa: F401
