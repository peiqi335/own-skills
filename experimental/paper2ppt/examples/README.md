# 从虚构的目录检索研究到可编辑 PPTX

请智能体读 [paper.md](paper.md)，然后说“用这份研究做一次 3 分钟中文组会汇报，保留表格、主要反例和讲者备注，直接完成”。本例的 Markdown 表格是所给原文，可按原次序、表头和数值排成原生表格。

也可直接在技能目录运行以下任一命令。三个例子使用同一篇虚构研究。输出路径须未被占用。

```text
python scripts/run.py demo --theme seminar --output demo-seminar
python scripts/run.py demo --theme conference --output demo-conference
python scripts/run.py demo --theme dense --output demo-dense
```

查看 `presentation.pptx` 中的短目录、长目录和合计，各列与原表应逐项相同。比较三种页面的标题、字号和图文位置。打开讲者备注核对解释和出处。检查记录在 `review.json`。预览时查看实际渲染，留意中文替代字体和表格截断。

演示将这篇已经分节并配有讲述提示的 Markdown 排成幻灯片。真实论文的理解、选材和交叉核查由智能体完成。可以换用[其他材料和分页底稿](../references/presentation-planning.md)。
