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

四例用同一份虚构毫米读数说明布局差异。内置数据标题为 Readings (mm)，自带输入默认用列名。多面板分组在 Z 后续用 AA、AB 等。演示字号和配色不覆盖正式新图默认值。新图按[科研表达目的](../references/scenarios.md)决定图形，其他图型可取用视觉参数和[共享样式](../assets/style.json)。

## 换用自己的数据

`panels` 将组内唯一、集合相同的标签按首个对应组的顺序对齐，数值随标签移动。重复标签保留该组原序，集合不同的组分别排列，程序会提示核对。行对齐只便于比较类别，不能证明观测之间存在配对关系。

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

## 制图记录示例

[三种英文 README 节选](records.md)使用虚构的单图、上二下一的合图和合成位图，分别演示简短图意、面板对齐测量及原图裁切记录。按图件需要组织内容，完整交付沿用[英文模板](../assets/figure-readme.md)的章节和必要字段。

## 不同宽高的面板如何居中

[可编辑 SVG](grouped.svg)使用虚构均值。A 的两列按对象逐行对齐，透明图标只区分对象。B 的箭头表示操作顺序，C 解释标记。文件保留可编辑的 Arial 数字、字母和 Noto Sans CJK SC 中文，打开时核对本机字形。

![三面板示例，上排为均值与流程，下排为居中的图例](grouped.svg)

| 主体 | 水平范围（mm） | 垂直范围（mm） | 对齐依据 |
|---|---|---|---|
| A | 5–69 | 5–33.8 | 垂直中心 19.4 mm |
| B | 75–173 | 11.9–26.9 | 垂直中心 19.4 mm |
| C | 39–139 | 36.8–45.8 | 水平中心 89 mm，与上排整组一致 |

画布 178 × 49 mm。按变换后的主体测量，排除白底和字母。A 与 B 之间留 6 mm，给 B 左侧编号腾出空间。C 与上排净距 3 mm。两个箭头各长 6 mm，两端各留 2 mm。移动面板时要一起移动对应编号，复查其与相邻面板的距离。

## 同一组数据，三个问题

| 要判断什么 | 怎样画 | 能读到什么 |
|---|---|---|
| 每季哪个站点最高？ | [按季分面](../assets/layouts/panels.svg)，两图保持同一尺度及站点行序 | 春季 Central 最高，秋季 South 最高 |
| 各站怎样变化？ | [配对点图](seasonal/preview.svg)，以站点配对，春圆秋方，数字错开放在点的上下两侧 | North 增加 3、Central 减少 5、South 增加 13 mm |
| 怎样从记录得到差值？ | [矢量流程图](workflow.svg)，两季分别输入，按站点核对是否齐全，再走相应分支 | 三站都能计算秋减春。虚线表示本例未进入的缺测分支 |

![分季比较](../assets/layouts/panels.svg)

![同站春秋配对，右列为秋减春](seasonal/preview.svg)

![站点配对和缺测分支](workflow.svg)

配对图保留邻近图例，数字靠近端点，右列对齐带符号的变化量。第一版格线穿过数值区，后来给数字加小块白底并补上站点列头。缩小后再看，圆点、方块和负号仍应可辨。若更换数据导致端点重合，需调整标记设计。

流程图是直接编辑的 178 × 59 mm SVG 母版。固定值来自[六条虚构记录](records.csv)，核对并同步修改 spring、autumn 和 summary 组。初稿深色匹配框与交叉连线分散注意力，改成浅底和平行连线后，深蓝标题突出最终变化量。四列标题分别对准主体，连接线在相邻边界间各留 2 mm。修改后逐条追踪实线和虚线。这个母版不会随 CSV 自动更新。配对图程序只接受完整的六条记录，缺项时报错。

### 从数据重建配对图

在技能的**临时工作副本**根目录运行。使用已安装 Pillow、pypdf 的 Python，准备 Inkscape、Poppler 及真实 Arial。输出目录必须为新位置或空目录。第一条命令生成[完整英文记录](seasonal/README.md)所链接的四件套，第二条检查现有文件并生成校样。

```bash
python examples/seasonal/build.py --output-dir examples/seasonal/results
python scripts/run.py check examples/seasonal/README.md --project . --font-family Arial
```

按[交付规范](../references/strict-delivery.md#可执行验收)另做隔离重建。宿主用户字体可能在隔离环境不可见。示例在 Linux 下优先使用本次 Python 环境已有的 `share/fonts/`，核对实际 PDF 字体及嵌入状态。对更新后的输入重新核对图意、标签、实际渲染和验收日期，不能照用本例结论。
