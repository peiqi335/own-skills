# 科研制图 · figure-production

把数据、原图或要检查的成品发给助手，说明想让读者看懂什么。也可以直接说“根据这份表比较各组，同时显示个体差异，给我论文用图和可编辑源文件”。只需核对尺寸时说“只查这个 PDF 每页的可见尺寸，单位 mm”。

把解压后的 `figure-production/` 放到项目的 `.agents/skills/` 下，在项目中新开会话。可明确点名 `figure-production`。不知道选哪种图时，告诉助手目标和已有材料即可。未指定期刊时先按最终用途选尺寸，遇到单位、误差定义等关键歧义才追问。

- **只检查**　收到尺寸、分辨率或需要复核的具体问题。不会要求重建项目。
- **正式制图**　默认按[交付目录](references/strict-delivery.md#交付目录)保留英文 README、构建源或母版，在 `results/` 交付 SVG、PNG、PDF 和 TIFF。面板也独立交付时，整图放在 `combined/results/`。指定图型、工具、格式或路径时按你的要求制作。
- **预览或局改**　只交所需试样或修改指定部分，保留原件和其他手改。只改独立面板时不会自动更新整图。
- **看示例**　说“检查环境，再给我做一个多面板示例”。打开回复中的 `panels.svg`，可用浏览器查看，矢量编辑器修改。

## 制作与设计

先核对科研问题、数据和认可稿。可以只用专业工具得到可靠的结构或布局，再自主设计构图、色彩、文字和图形。允许直接编写复杂可编辑 SVG。默认不用生成式图像模型，即使是预览也保留制作依据。仅在明确授权的素材和用途内允许经科学核实的非证据性插画，不生成或改变实验观察、数据和科学证据。未经授权不上传敏感材料。

打开实际渲染，在目标尺寸检查重点、对照、阅读顺序和细节，主动修改源文件再看效果。完整新图核对输入变化，纯组版核对采用的面板及位置，局改检查受影响部分。分别说明哪些内容能从数据重绘、从面板组版或从母版导出。

## 制图规则

| 需要解决的问题 | 规则与例子 |
|---|---|
| 怎样选工具和保留可修改的源？ | [工具与生成方式](references/tools-and-generation.md)涵盖工具调查、直接编写 SVG、源文件质量及随机性。 |
| 怎样判断构图是否有效？ | [视觉设计](references/visual-design.md)从比较目的安排视觉中心、分区、颜色和标注，按渲染结果优化。见[同一数据的不同画法](examples/README.md#同一组数据三个问题)。 |
| 哪些记录能放在一起比较？ | [数据表达和图型](references/scenarios.md)涵盖独立观测、配对、分布、趋势、比例及热图。 |
| 缩成论文栏宽后还能否读清？ | [字体与排版](references/typography-layout.md)按最终尺寸计算真实 Arial 字形、字号、线宽和标记。 |
| 上面两块、下面一块怎样居中？ | [合图与测量](references/composition.md)按上方整组可见边界定位下图。横排对齐垂直中点，竖排对齐水平中点。共享数据行、列或基线优先。 |
| 箭头、照片或图片标记如何定位？ | [图形与素材](references/artwork.md)说明各自的参照物、数据映射和跨格式检查。 |
| 怎样交给他人复核？ | [英文模板](assets/figure-readme.md)保留五节和检查字段，[三类实例](examples/records.md)展示如何按图件选用表格和正文。 |

## 可选命令

以下在本技能目录运行。使用 Python 3.10+ 的独立环境，同一解释器安装依赖。启动自检只需标准库。

```text
python scripts/run.py doctor
python -m pip install -r requirements.txt
python scripts/run.py demo --style panels --output trial
python scripts/run.py check trial/panels.svg
```

省略 `--output` 时在当前工作区创建唯一目录。指定目录须不存在。查看 [四种风格及变更数据的用法](examples/README.md)。完整校样按需使用 Inkscape 和 Poppler，Linux 的可选隔离重建还需要可用的 Bubblewrap。没有相关软件时仍可进行基础检查和 SVG 示例。自检只列工具位置，不承诺可用的系统权限或宿主视觉能力。

[图形选择与验收要点](references/scenarios.md) · [完整交付规范](references/strict-delivery.md) · [许可](LICENSE)

## 检查单个成品

直接交给助手已有的 SVG、PDF、PNG、TIFF 或 JPEG。指定目录、命名或后缀与默认四件套不同的，也可按实际路径逐件检查，保留原名。省略期望值时列出可测属性。需要核对目标尺寸或分辨率时，可从技能目录执行下列命令，将示例文件和阈值换成实际要求。

```text
python scripts/run.py check "Figure 1.pdf" --size-mm 85 62
python scripts/run.py check "Figure 2.tif" --min-ppi 300 --mode RGB
```

上述命令转交[原有检查器](scripts/verify_figure.py)，仍可直接调用。PDF 单件和四格式验收都按裁切、旋转及 UserUnit 换算后的可见尺寸核对。单件检查时若可见范围与 MediaBox 的尺寸不同，两者均列出。可加 `--max-bytes` 检查文件大小。对 PDF 或 SVG，可用 `--font-family "Arial"` 查 PDF 字体资源或本机 SVG 字体映射，多个字体可重复传入，限制见[严格规范的字体检查](references/strict-delivery.md)。

位图分辨率检查读取元数据。照片按裁切后原始像素分别除以最终放置宽高（英寸）求两方向有效 ppi。若曾放大，回查放大前的像素。PDF 内嵌图像的放置密度也要单独核对。退出码 0 只表示已运行的技术检查通过。
