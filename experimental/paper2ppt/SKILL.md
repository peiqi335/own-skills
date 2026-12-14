---
name: paper2ppt
description: 将单篇论文精读、讨论、编排成可编辑的中文文献汇报 PPTX，或续做、修订该汇报。适用于论文转 PPT、组会单篇文献汇报、paper2ppt 工作流。一般论文问答、文献检索、多篇综述汇总和普通演示文稿不默认触发。
license: MIT
---

# 单篇文献汇报

用户给论文和需求即可。先核对论文、图表、补充材料的身份和可读范围。按本次要求、用户选用的[项目设置](references/project-profile.md)、已确认的约定、公共默认值依次决定形式。默认中文组会，15–20 分钟，在当前工作区交付。保护原件和手改稿，不自动写入知识库或发布。

| 用户需要 | 怎么做 |
|---|---|
| 精读、讨论或仅启动工作流 | 按[工作流](references/workflow.md)、[引导](references/guidance.md)和[精读方法](references/close-reading.md)讲解论文，完整精读覆盖所给全文、图表和补充材料。只讨论时停在请求范围。进入引导式制作时默认分别确认主线与分页。仅指定时长不授权制作。 |
| 要求制作 PPTX | 按[听众、时长与证据](references/presentation-planning.md)选材。已有制作授权时连续完成分页、制作和验收，不重复确认。用户只要成品时把出处和必要说明放到讲者备注，无需另交台账。 |
| 单独讲解、续做、修订 | 只回查相关材料。改稿按[任务文件与手改保护](references/task-files.md)读取最新 PPTX 和备注，保留未授权区域。完整任务也按该文档归档。 |
| 只检查 | 按[质量检查](references/quality-gates.md)核查指定项目，不重做汇报。 |

## 从论文到讲述

1. 用一句话提出听众要判断的问题。按[研究设计](references/paper-types.md)找到最能改变判断的比较、反例与限制。区分作者主张、原文观察、外部依据和汇报者推断。阅读范围与上屏范围分开记录。
2. 先说明怎么读，再指出关键数据和结论边界。把对照、单位、分母和必要的不确定性放在读者能一起看到的位置。区分不适用、原文未报告和材料缺失。图表缺件在对应结果页说明影响，继续其余部分，禁止仿造原图。
3. 制作前按[工具选择](references/tool-routing.md)运行 `scripts/preflight.py`。按[页面设计](references/slide-design.md)和[原图规范](references/original-figures.md)制作，优先用户模板，其余版式自由选择。正文和辅助表可编辑，备注能直接讲述并回指原文。
4. 按[质量检查](references/quality-gates.md)核对实际内容、结构、讲述和渲染。缺少读图或渲染能力时说明未核范围。

[快速入门](README.md)与[虚构示例](examples/README.md)供试用。用已加载目录的 `scripts/run.py doctor`、`demo` 或 `check FILE` 按需自检、演示或检查。要求备注时加 `--require-notes`。若安装器已准备环境，优先用项目 `.agents/own-skills-env/` 中 READY 匹配本技能及版本的最新解释器。
