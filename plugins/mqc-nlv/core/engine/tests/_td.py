# -*- coding: utf-8 -*-
"""测试材料：仓库里的路径一律 ASCII（Windows 自带解压遇到中文文件名会失败），
材料文件名本身是中文（引擎把文件名当材料名给律师看），所以中文名的材料存在 materials.json 里，
测试开跑时写进临时目录。"""
import json, os, tempfile
_HERE = os.path.dirname(os.path.abspath(__file__))
_DIR = None


def mat_dir():
    global _DIR
    if _DIR is None:
        _DIR = tempfile.mkdtemp(prefix="nlv-mat-")
        for name, text in json.load(open(os.path.join(_HERE, "testdata", "materials.json"), encoding="utf-8")).items():
            open(os.path.join(_DIR, name), "w", encoding="utf-8").write(text)
    return _DIR
