# 发行资源与来源

2026-12-12 核对。此表按文件组区分原创材料、外部来源和个人记录。独立包以 [public-files.txt](../tools/public-files.txt) 为准，原始仓库和历史提交包含额外资料。

| 资源 | 来源和改动 | 发行处理 |
|---|---|---|
| 六个技能的脚本、说明、CSS、HTML 模板和样式 | 裴崎维护的仓库源码，打包时只复制登记文件并增加版本号 | 随包提供作者版权声明与 [MIT 全文](../LICENSE) |
| [凝胶演示](../skills/gel-annotation/examples/records.csv) | 使用[随包合成图片](../skills/gel-annotation/examples/synthetic-input.png)的虚构输入。新版示例从本轮标注生成对照图，未使用真实实验照片 | 分发合成 PNG、上样记录和通用标注脚本。系统字体由使用者本地提供 |
| [Primer-BLAST 示例](../skills/primer-blast/examples/north.html)与 [BLASTN 示例](../skills/blastn/examples/observations.xml) | 本仓库自制占位网页与虚构 XML。参考用户提供的页面布局自行编写样式和控件 | 只分发示例、样式与程序，不附真实页面、用户截图和原站脚本 |
| [GDV 合成图](../skills/gdv/examples/synthetic/README.md) | 本地绘制的示意轨道、虚构参数与元数据，预览来自本地渲染。保留 URL 字段只为演示输入格式 | 随包提供，不能用作真实位点证据 |
| 制图、附表与汇报示例 | 本仓库虚构测量记录、四套可编辑 SVG、[正式附表母版](../skills/format-tables/assets/supplementary-table-template.xlsx)、五份 XLSX 演示工作簿及[虚构记录实例](../skills/format-tables/examples/records.md)、三套可执行幻灯片排版和[虚构基准研究](../experimental/paper2ppt/examples/paper.md) | 制图和附表随包提供，汇报示例仅在试验区。无外部期刊模板、论文全文或原图 |
| 旧版 CAT_1 原始来源 | 2026-09-12 归档的 NCBI GDV 导出、序列元数据和产品报告。图中另有 Ensembl、变异等轨道。增强图增加本地排版、标记和来源说明 | 仅保留在旧版备份。上游署名与逐项再分发条件待核，不随独立包发放 |
| 历史文献汇报节选 | 既有 Chang 等 2024 年论文汇报中的中文讲解文字节选，文献 DOI 10.1016/j.foodcont.2024.110518。裁切范围与旧稿摘要保存在私有归档的 `docs/examples/paper2ppt-provenance.md` | 未收录原论文图表。节选未另行确认再分发条件，不随独立包发放 |
| 历史 GEL 及 BLAST 示例、旧截图 | 本仓库合成素材和旧渲染记录，保留历史效果及来源说明 | 旧渲染、历史示例及说明由维护者单独归档。发行包只使用当前清单中的虚构示例 |
| CI 测试字体与外部运行依赖 | Linux 使用系统字体，其他系统的 CI 从 [Noto CJK 上游](https://github.com/notofonts/noto-cjk/tree/f8d157532fbfaeda587e826d4cd5b21a49186f7c/Sans)读取测试字体。Cairo、Office 软件和 Python 包由运行环境提供 | 均未打包，按各自许可使用 |

复核外部材料时参考 [NCBI 版权与数据政策](https://www.ncbi.nlm.nih.gov/home/about/policies/)及 [Ensembl 声明](https://useast.ensembl.org/info/about/legal/disclaimer.html)。原始提供者的条件需按具体记录判断。仅有来源链接不足以确定全部资源的再分发条件。

## 既有公开历史

旧提交 `dde954b` 中的凝胶图在 `b474760` 已从文件树移除。复核缩略图可见实验标签、分组和读数标注，未看到明显人名。旧 BLAST 测试中有项目查询参数，当前真实档案对照改为从外部指定的身份记录读取。以上信息需要作者结合未发表资料的公开范围判断。此次变更不删除历史、不改变远端可见性，也不对权属作法律结论。

分享自己生成的报告前，另查原始归档、名称、路径、查询内容和运行记录。离线运行不会自动对用户输入匿名化。

### figure-production 1.0.1 新增示例

[三面板 SVG](../skills/figure-production/examples/grouped.svg)与[英文制图记录](../skills/figure-production/examples/records.md)为本仓库原创示例，使用虚构数据和几何图形，按仓库 MIT 许可分发。SVG 引用字体名称，未嵌入字体文件。

### figure-production 1.0.2 新增示例

[流程图](../skills/figure-production/examples/workflow.svg)和[配对图](../skills/figure-production/examples/seasonal/preview.svg)使用随包虚构站点读数。矢量母版、绘图程序和示例记录为本仓库原创，按 MIT 许可分发。字体由本机提供。四格式成品在工作副本重建。
