# 严格证据图的已有材料

运行 `run spec.json --mode check` 核查已有输入。材料足够时使用 `run spec.json --mode strict -o 新目录`。输入采用 UTF-8，证据文件路径均相对于清单所在目录。不要把缺失的来源记录改写成默认值。无法追溯的图片仍可单独作为[普通图册](gallery.md)展示。

## 最小完整记录

参照[虚构输入](../examples/synthetic/spec.json)核对材料。

| 字段 | 依据 |
|---|---|
| locus_id | 本地标识，只接受英文字母、数字、下划线和连字符。跨模块关联另需明确登记。 |
| organism、display_name | 原有物种名称及向读者显示的名称。 |
| assembly_name、chromosome、sequence_role | 原有组装名称、序列名称及 chromosome 或 scaffold 类型。 |
| source_url | 已保存的 GDV HTTPS 来源地址，需包含有版本的组装号、序列标识、窗口和标记。只做本地解析。 |
| retrieved_date | 实际获取日期，YYYY-MM-DD。 |
| official_svg | 已有官方静态矢量画面，保留轨道几何和已显示的版本信息。 |
| chromosome_metadata | 已有 ESummary JSON，序列标识含版本，长度覆盖窗口。 |
| coordinate_note | 人工记录的坐标口径、端点差异及未核实问题。 |
| tracks | 各类轨道的原始状态和依据，见下节。 |
| notes | 可选的文字数组，注明窗口裁切、过滤、折叠等限制。 |
| synthetic | 合成示例填 true。主清单缺少此项时沿用序列或组装元数据中明确的合成标记。标记互相矛盾时暂停该图。合成示例也要完成结构核查。 |

有 `assembly_info` 时提供保存的组装 JSON，核对其中的组装号与序列记录。来源日期、原图及组装证据不匹配时保留差异并暂停该图。

## 轨道状态

每个 `role` 对应一条记录。严格模式核对 refseq、ensembl、rna_coverage、rna_spanning、rna_features、variants 六个角色。普通图册没有此限制。

- `loaded` 须保留真实 `title` 和 `evidence`，内容状态 `content_state` 为 `data`。
- `available_empty` 须保留标题和已查为空的依据，内容状态为 `empty`。若 SVG 中没有对应标题，图件和详情页将其标为“仅登记为空”，核查时提示复核。请对照同次原图和其他独立来源，不能凭登记直接认定为空。
- 以上两种情况还需 `content_evidence`，写明现有材料中能看到的内容及核查依据，不能只重复标题。
- `unavailable` 填写已记录的不可用原因。未核查不能填成不可用。
- `source_unverified_excluded` 用于来源兼容性待核且已从图中排除的轨道，保留原页面标题和原因。

程序检查资料结构与明确矛盾。曲线是否真实加载、来源是否可信仍由人看图核实。

## 可选的来源绑定

- 已有 SVG 标题与 URL 端点不一致时提供 `boundary_review`，并列记录 `observed_range`、`url_range` 和人工 `review`。保留原有几何。仅在需要替换唯一标题时给出 `export_title_to_remove` 的完整原文。
- 无序列标题时，`titleless_export` 需包含同次记录的 `page_url`、`exported_at`、`page_capture`、`official_svg_sha256`、至少两个已显示的 `ruler_labels` 和人工 `identity_review`。标题冲突不能走无标题路径。
- `marker_display` 只为已记录的标记提供显示名，不更改身份、分段、顺序和颜色。标记须落在已有窗口内。原有标记超过 20 个时请使用已明确划分的分图记录。
- 带有 `exN` 的记录须保留明确的 `exons` 和配套 `product_report` 来源。核对完整转录本版本、基因、方向、编号与各段端点。同名但不同版本的记录分开处理。
- 若同时提供已有 `primer_evidence`，核对其来源文件摘要、标识和全部已登记分段。机械检查无法验证生物学结论。

## 交付边界

保留源图的完整 `viewBox`、可见轨道和来源版本。即使底部有留白也不自动裁短画布，超过单次渲染限制时需调整输出尺寸。静态展示不执行原图脚本，不加载外部字体、样式或图像。标准 SVG 声明和 GDV 已知在线字体引用仅在生成的副本中处理。其他外部资源、活动内容和不支持的图形构造会明确报错。

严格成品包含增强 SVG、PDF、PNG 和 `provenance.json`。来源记录包含原图摘要、版本、窗口观测、排版和渲染环境。网站不复制输入清单、原始截图或来源附件，原数据请在已有资料目录中单独保留。
