# 底稿核心（nlv-base/0）

一份案件底稿，供本插件各模块共用：材料只读一次，事实、主体、客体、法律关系、主张各有编号，每条记载带出处（哪份材料、第几行、原文引语）。各模块的图从同一份底稿投影出来，图上每个元素都回得到底稿编号。

这一目录只放共用的那一层，不是一个技能：

| 文件 | 做什么 |
|---|---|
| `schema.json` | 底稿的格式（字段、枚举、编号前缀） |
| `scripts/core.py` | 核对器：格式、编号与引用、照录（引语逐字出自原文）、状态码、记载不一待律师裁决、截止日后的材料、信息不穿越等；每条结果写明路径、规则、问题、改法。错误阻断出图，提醒不阻断 |
| `scripts/autofix.py` | 修错前置：只修不改意思的机械错误（空白与全半角、日期写法、补行号与定位、按日期原文补精度、金额文字换算、by 写成数组），每处留痕；改了字的不修，交核对器退回 |
| `scripts/registry.py`、`scripts/migrate_v8.py` | 版本迁移：认出底稿版本，把 V8 案件看板的旧底稿（v8-base/1）升到 nlv-base/0，升版前后核对一致 |
| `scripts/draw.py` | 从底稿出图：投影进各模块、调各模块自己的脚本画图、出图后做同一编号核对；底稿核对有错就不出图 |
| `scripts/project.py`、`scripts/project_more.py` | 投影：底稿 → V2、V3、V4 与 V1、V5、V6、V7、V8 各自的输入；没上图的写进取舍清单，写明原因 |
| `scripts/crosscheck.py`、`scripts/crosscheck_more.py` | 同一编号核对：图上每个元素回得到底稿编号，投影了的都在图上 |
| `engine/` | V0 规范引擎（`mqc-spec-engine`）：三问与代理方、分批进料成底稿、律师定记载不一与重点与风格、方案经律师同意、调各模块出图并核对；律师决定与质检结论写进底稿。给模型的用法见技能 `skills/mqc-spec-engine/SKILL.md` |
| `examples/lending.nlv.json` | 虚构的民间借贷案件底稿（张三诉李四、王五） |
| `examples/lending-analysis.nlv.json` | 同一案件加法律分析层（请求权基础、要件、举证、争点），用来出 V5 庭审对抗图 |

记载核对与案件类型要点清单只有一份，在 V8 案件看板（`skills/mqc-fact-chronology-master`），核对器直接调用它，不另抄。

## 依赖

`jsonschema`（`python -m pip install jsonschema`）。

## 用法

```
python scripts/core.py 底稿.json          核对，打印错误与提醒
python scripts/autofix.py 底稿.json 修好.json
python scripts/registry.py 旧底稿.json 新底稿.json
python scripts/draw.py 底稿.json 输出目录 [--modules V2,V3,V4,V1,V5,V6,V8,V7]
python tests/run_checks.py                全部自检
```

`draw.py` 不写 `--modules` 就出时间轴、法律关系图、大事记简表。各模块原来的入口不变，照旧可以单独用。
