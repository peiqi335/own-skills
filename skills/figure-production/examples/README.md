# 可编辑的图形与版式示例

使用当前技能目录作为命令示例的起点。请给每次运行选择新的输出目录。将脚本路径换成实际技能路径后，也可从工作区运行。以下命令默认使用 [虚构记录](records.csv)。

```text
python scripts/run.py demo --style panels --output example-panels
python scripts/run.py check example-panels/panels.svg
```

| 风格 | 可编辑 SVG | 选择依据 |
|---|---|---|
| journal | [期刊](../assets/layouts/journal.svg) | 单栏、共用尺度和直接数值标签 |
| panels | [多面板](../assets/layouts/panels.svg) | 分组并列，按行换面板 |
| dense | [高密度](../assets/layouts/dense.svg) | 缩短行距，保留单位、分组和零基线 |
| talk | [汇报](../assets/layouts/talk.svg) | 放大标签及标记 |

四例用同一份数据说明布局差异。新图按[科研表达目的](../references/scenarios.md)决定图形，其他图型可取用视觉参数和[共享样式](../assets/style.json)。

## 换用自己的数据

示例入口支持 UTF-8 CSV/TSV。`demo --input my.csv` 默认需要 `label,value` 列，可选 `group`。换列名或说明单位时，助手可直接调用[绘图示例](draw.py)。

```text
python examples/draw.py observations.tsv new-plot --label "站点" --value "长度" --group "季度" --title "长度 (mm)" --style journal
```

每行是已有的一个观测或明确的汇总值，按源顺序和分组绘制。空数值显示 NA，不画点。全部缺失、非有限数值及超宽标签会被拒绝。示例不聚合数据，不自动生成误差线。核对成品各组的值、标签、共享尺度和文字空间。样式由示例内可修改的 STYLES 参数定义。

## 单文件技术检查样例

旧示例仍可生成四种小型测试文件，PDF 包含位图，仅用于验证检查器。

```text
python examples/make_figure.py tiny-proof
python scripts/run.py check tiny-proof/example.png --pixels 400 240 --min-ppi 200 --mode RGB
python scripts/run.py check tiny-proof/example.pdf --size-mm 50.8 30.48
```
