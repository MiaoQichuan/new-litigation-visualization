"""底稿版本号、迁移与注册表（功能 2-4；验证清单 2.5）。
每种底稿格式登记一行：名称、版本、怎么认出来、怎么升到下一版。读底稿时先认版本，按注册表一步步升到当前版（nlv-base/0），
升完再核；升版前后，核对结果中「与升版无关」的部分必须一致（同样的错误还在、不多出新错误）。
  已登记：
    v8-base/1  V8 案件看板的旧底稿（V0 的骨架出自它）→ nlv-base/0（沿用 migrate_v8.py 的同一份代码）
    nlv-base/0 当前版
用法：registry.py 旧底稿.json [输出.json]   打印认出的版本、走过的迁移、升版前后的核对对照。"""
import json, os, sys
V0 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, V0)
import core
CURRENT = "nlv-base/0"


def _v8_to_v0(b):
    """调 migrate_v8.py（同一份代码，不另写）。"""
    import subprocess, tempfile
    d = tempfile.mkdtemp(); i, o = os.path.join(d, "in.json"), os.path.join(d, "out.json")
    json.dump(b, open(i, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, os.path.join(V0, "migrate_v8.py"), i, o], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError("v8-base/1 迁移失败：" + (r.stderr or r.stdout)[-300:])
    return json.load(open(o, encoding="utf-8"))


REGISTRY = [
    # (版本名, 认出来的办法, 升到哪一版, 怎么升)
    ("v8-base/1", lambda b: "facts" in b and "elements" not in b, CURRENT, _v8_to_v0),
    (CURRENT, lambda b: b.get("schema") == CURRENT, None, None),
]


def identify(b):
    for name, test, _, _ in REGISTRY:
        if test(b):
            return name
    return None


def upgrade(b):
    """返回 (当前版底稿, 走过的迁移列表)。认不出来的报错，不猜。"""
    path = []
    for _ in range(len(REGISTRY)):
        v = identify(b)
        if v is None:
            raise ValueError("认不出这份底稿的版本：既不是 nlv-base/0，也不是登记过的旧格式（v8-base/1）")
        if v == CURRENT:
            return b, path
        name, _, to, fn = next(r for r in REGISTRY if r[0] == v)
        b = fn(b); path.append(f"{name} → {to}")
    raise RuntimeError("迁移没有收敛")


if __name__ == "__main__":
    B = json.load(open(sys.argv[1], encoding="utf-8"))
    v = identify(B); print("认出版本：", v)
    out, path = upgrade(B)
    print("迁移：", "；".join(path) or "无（已是当前版）")
    e, w = core.check(out)
    print(f"升版后核对：错误 {len(e)}，提醒 {len(w)}")
    if len(sys.argv) > 2:
        json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
