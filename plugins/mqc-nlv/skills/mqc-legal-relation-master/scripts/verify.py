# -*- coding: utf-8 -*-
"""核对交到手里的法律关系图是不是本技能原样出的。

用法：python verify.py 产物目录

逐个读目录里的 *-fingerprint.json，重算每个交付文件的 SHA-256：
  一致　　　原样，判据结论照指纹里写的；
  不一致　　出图后被改过（手工改图、换色、另存都会变），要回到 make.py 重出；
  文件缺了　交付不全。
SVG 还会再跑一遍判据（含 G19 配色），确认风格就是指纹里写的那种。
退出码：全部原样且判据通过为 0，否则为 1。
"""
import sys, os, json, glob, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def main(d):
    fps = glob.glob(os.path.join(d, "*-fingerprint.json"))
    if not fps:
        print("没有指纹文件：这个目录不是本技能（这一版）出的图，或指纹被删了。")
        return 1
    bad = 0
    for fp in fps:
        rec = json.load(open(fp, encoding="utf-8"))
        print(f"{os.path.basename(fp)}　风格 {rec.get('style')}　出图时判据 {'通过' if rec.get('guard_ok') else '未通过'}")
        if not rec.get("guard_ok"):
            bad += 1
        for name, h in rec.get("files", {}).items():
            p = os.path.join(d, name)
            if not os.path.isfile(p):
                print(f"  缺　　{name}"); bad += 1; continue
            same = hashlib.sha256(open(p, "rb").read()).hexdigest() == h
            print(f"  {'原样' if same else '改过'}　{name}")
            bad += 0 if same else 1
            if same and name.endswith(".svg"):
                import guard_lib
                ok, res = guard_lib.check(p)
                st = [x for x in res if x["name"] == "G19"]
                if not ok:
                    print("        判据未过：" + "；".join(f"{x['name']} {x['msg']}" for x in res if not x["ok"])); bad += 1
                elif not st or st[0]["warn"] or rec.get("style") not in st[0]["msg"]:
                    print("        风格对不上指纹"); bad += 1
    print("结论：" + ("全部原样，判据通过" if not bad else f"有 {bad} 处问题，见上"))
    return 0 if not bad else 1


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):   # 中文 Windows 默认 GBK：固定成 UTF-8，与其余脚本一致
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if {"-h", "--help"} & set(sys.argv[1:]):   # 只打印用法、什么都不做
        print(__doc__.strip())
        raise SystemExit(0)
    try:                                       # 常见输入错误说人话，不甩堆栈
        __import__("_cli_errors").install()
    except ImportError:
        pass
    if len(sys.argv) != 2:
        print(__doc__.strip()); sys.exit(2)
    if not os.path.isdir(sys.argv[1]):
        print(f"找不到产物目录：{sys.argv[1]}"); sys.exit(2)
    sys.exit(main(sys.argv[1]))
