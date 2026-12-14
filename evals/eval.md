# 科研技能对照评估

用于判断一项改动是否值得保留，或试验技能能否转为正式技能。文字勘误、路径修复只需检查受影响的部分。能用程序直接判定的问题，优先复用已有检查。

## 1. 先写下要做的决定

运行前用几行记下对照版、候选版、任务、必过条件、排除理由和采纳标准。先选能改变决定的案例，避免把全部任务重跑一遍。

- 改触发描述时，从[客户端验收表](../docs/client-checks.md)选一个目标任务和一个容易误触发的相邻任务。手动技能分别试点名和不点名。调用策略有变化时，按各版本约定分别判定。
- 改跨技能分工时，选[连续任务](cases/routing.md)，逐轮检查调用和文件变化。
- [试验技能](../experimental/README.md)转正时，选代表任务、边界任务和历史失败案例。没有稳定旧版时，可与不加载该技能的同条件会话比较。另按[维护流程](../docs/maintenance.md)检查独立安装和发行条件。

例如，评估 paper2ppt 的局部改稿能力时，用虚构论文和一份手改过的汇报。只给助手这句请求：“把第 3 页图例中的 A 组改成甲组，其他地方保持原样。”提前约定检查目标文字、图例对应关系、其余页面与备注，渲染查看改动页。再用“解释论文中的一个术语”检查是否误启动制稿。若新版修正了旧版的误改，且两个任务均满足约定，才支持保留这项修改。这个案例本身不足以判定整个技能成熟。

## 2. 分开运行

固定客户端、模型、推理强度、工具权限和输入材料。每个版本使用独立的新会话和普通项目目录，保留相同的必要上下文。仅提供自然请求与任务材料，隔离评分表、版本标记、其他产物和仓库历史。不要要求助手自述用了哪些技能。无法隔离时说明限制。

先试跑基线，检查任务能否暴露目标问题。若调整了任务或标准，重新跑两组。随机波动可能改变决定时，每组至少独立运行两次并报告差异。多项修改一起生效、难以归因时，可只保留关键改动再试一次。

## 3. 核查证据，再评价质量

1. 只查看本次任务获准访问的执行记录和成品。核对实际加载的版本、读取的资料、文件变化和越界操作。无法观察调用时记为未测。把漏触发、运行中断和意外读取另一版本的情况计入总记录，单列排除原因。
2. 先复用程序核对可计算的指标，再对照来源检查数据、图表、结论和授权范围。编造数据、改变科学含义或覆盖受保护的原件均判失败。涉及版式时查看实际渲染结果。
3. 仍需主观判断时，提前选 3–6 项标准，如科学表达、叙事连贯性、可读性。随机匿名标记成品，交给同一位独立评审按同一标准评价。成对比较时交换顺序复评，胜负随顺序反转则记平局。若只做自评，注明未独立盲评。
4. 逐件复核产物，保留分歧及依据。差异落在重复运行的波动范围内时，说明证据不足。

## 4. 记录结论

按需在 `local/evaluations/` 保存日期、版本与环境、原请求、各组通过数与总次数、失败或未测原因、证据位置和建议。明确建议采纳、精简后复测、放弃或暂缓判断。评估结论不自动触发修改或发布。公开案例仅用合成或虚构材料，不上传真实材料，不发起真实检索或外部提交。

---

改编自 Lauren Tan 的 [pstack Eval playbook](https://github.com/cursor/plugins/blob/0a7e681e52d45436846fd182ca728e7d5b5f7435/pstack/skills/poteto-mode/playbooks/eval.md)。本版采用仓库已有案例和科研验收要求，不依赖特定客户端或模型。

<details>
<summary>上游 MIT 许可证</summary>

MIT License

Copyright (c) 2026 Lauren Tan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

</details>
