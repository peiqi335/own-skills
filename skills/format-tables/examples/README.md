# 五套可编辑工作簿

使用当前技能目录作为示例命令的起点。脚本路径也可替换为当前技能绝对路径，以便在新工作区运行。示例使用 [虚构记录](records.csv)，均可更换输入后重新生成。

以下五套演示不同阅读任务。`submission` 是简洁排版示例，仍可能带横线等与正式母版不同的样式。正式科研附表默认按[逐表规范](../references/strict-delivery.md)使用[附表母版](../assets/supplementary-table-template.xlsx)或项目已有构建器。指定期刊模板时保留其固定结构。

| 风格 | 文件 | 使用方式 |
|---|---|---|
| detail | [标准明细](../assets/templates/detail.xlsx) | 单层字段、冻结表头与首列、完整数据筛选 |
| summary | [分组汇总](../assets/templates/summary.xlsx) | 各组行数、全表行数和占比，数值列另算非空计数和均值 |
| wide | [宽表与分层表头](../assets/templates/wide.xlsx) | 前两列作为记录信息，其余列置于第二组。实际字段分组由助手依来源调整 |
| multi | [多工作表](../assets/templates/multi.xlsx) | 明细、汇总、定义三个工作表 |
| submission | [简洁投稿](../assets/templates/submission.xlsx) | 纯色表头文字，克制的横线，不冻结，不添加筛选 |

```text
python scripts/run.py demo --style multi --output trial
python scripts/run.py check trial/multi.xlsx --text-id "Records!A2:A6" --layout
```

## 更换材料

`demo --input my.csv` 按文本导入 UTF-8 CSV 或 TSV。汇总和多工作表默认需要 `group` 列。只有[随包材料](records.csv)在演示时自动声明 `reading_mm` 为数值。正式制作时助手可直接调用[示例生成器](create.py)，用 `--group` 指定任意分组列，用可重复的 `--number` 声明可用于计算的列。其他列保留文本类型，输出使用全新目录。

```text
python examples/create.py survey.tsv output --style multi --group "地区" --number "长度_mm"
```

此例只实现按行占比和非空值算术均值，空值不计入均值。汇总为静态值，更改明细后须重建。独立复核成员、缺失、统计分母与范围。用户的计算或模板规则优先，若需要公式、多来源连接或其他统计方法，另由助手处理。请勿将演示数据混入正式稿。

## 既有期刊模板检查示例

```text
python examples/make_workbook.py template-example
python scripts/run.py check template-example/Measurements.xlsx --template "template-example/Example template.xlsx" --template-range "Records!A1:C1"
```

正式制表可对照[简表、多表块和来源缺口的英文记录实例](records.md)，按实际输入和验收情况撰写。
