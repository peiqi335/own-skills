# primer-blast · 成对报告归档和离线矩阵

> `$primer-blast` “我手里只有几对引物的基础信息，还没有结果。帮我列出需要取得的资料，最后做成能逐格查看的离线矩阵。”

将包中的 `primer-blast` 放入项目的 `.agents/skills/`，新开会话后手动调用。上例使用 Codex 语法，OpenCode V2 用 `@primer-blast`，Antigravity 用 `/primer-blast`。OpenCode V1 可在对话中明确要求使用 `primer-blast` 技能。部分客户端无法强制关闭自动调用。无需先下载报告、建目录或写配置。

## 从提出需求到打开结果

1. **说需求。** 告诉助手想整理哪批对象。已有任务编号（Job ID）或本地网页时可直接指出。完整的本地报告可跳过接下来的两步，全程离线。
2. **看清单，确认一次。** 助手列明已有和缺少的资料、访问平台、外发内容及数量、需要你操作的环节、预计成果和保存位置。即使涉及多个技能也只确认一次。若要扩大范围，助手会先说明变化、重新确认。
3. **接收资料。** 你同意后，助手可协助查看和保存已有官方页面。需要新任务时，由你本人在官方页面提交，登录与验证也由你完成。告知助手“已完成，继续”并指出可用页面或导出位置，助手接着归档。任务过期不会自动重查，受阻时先处理已有部分。
4. **查看成果。** 助手给出离线入口、完成数量、报告预览和仍缺的内容。对应关系清楚时可在矩阵中逐格打开详情。

程序不会自动抓取网页或提交任务。完整详情需有 UTF-8 报告网页，Text、CSV、Tabular 仅作补充归档，无法据此恢复完整比对。网页交接尚未进行真实联网验收。

交接时如果第一份文件没保存完整，提供补交文件并说“这是刚才那份的完整文件，继续”即可。原文件保留，已确认可用的主文件不会被自动替换。不同对象的文件可以重名，只需说明各自对应谁。

## 首次试用

说“检查并演示 primer-blast”，或在技能目录内用 Python 3.10 及以上版本运行，仅需标准库。

```text
python scripts/run.py doctor
python scripts/run.py demo -o ../../../demo-pairs
python scripts/run.py run /path/to/reports -o /path/to/new-results
```

将正式输出放到输入和技能目录外的新目录。打开输出的 `index.html`，通过虚构的[北区](examples/north.html)与[南区](examples/south.html)报告查看矩阵和单页。

## 怎样得到矩阵

助手从本批次报告和明确的对应记录中整理矩阵，按需复用或整理 `links.json`。同一页有多对时，打开报告即可逐对查看。页级名称不足以把每一对放进矩阵。仅剩部分详情的报告可补交，原页写明“未找到引物”时与“未报告产物”分开显示。已有登记也可用 `links.csv` 或 `--labels` 指定。下面两行用虚构资料演示相对于登记表的路径。

```csv
file,assay,organism,dataset,is_target,namespace,subject
north.html,Example 07,Example North,Illustration,true,example-study,example-object-07
south.html,Example 07,Example South,Illustration,false,example-study,example-object-07
```

`assay` 和 `organism` 决定行列。`is_target` 仅按原记录填写。`namespace` 和 `subject` 共同标识跨模块研究对象。关系不清时保留单页，不编造分组。仅查看时不更新登记。确认过的身份或版本变化时，助手先说明差异。

## 阅读、复核和携带

- 矩阵中的 `—` 表示报告或保存的汇总页明确未报告产物。帮助文字、隐藏字段和空白页不算结果。等待、未完成、无结果信息和缺件分别显示。
- 查看 Search Summary、表单登记和等宽比对，抽查矩阵格与原报告。Download primer pairs 用本地属性表导出 Text、CSV、Tabular。表格会防止潜在公式被执行，逐字核对请看原文和 Text。详见[读取和核对规则](references/reports.md)。
- 资料齐备后可要求“把检索报告和轨道图整合成离线网站”。混合材料用 `site`，处理相应原件需安装对应技能。已有标准成果用 `assemble`。扫描默认跳过嵌套成品。用 `site.json` 的 `matrix_groups` 中的 `href` 可直达指定分区。
- 浏览网站无需联网。带 ↗ 的手动入口可能含研究信息，打开带参表单会发送对应内容，重新查询会发起新任务。移动时携带整个网站目录。网站默认不附原始 HTML，仍可能含链接、文件名和报告内容，分享前核对授权。

技术说明见独立包的 `scripts/shared/INTERFACE.md`，源码仓库见根目录的 `shared/INTERFACE.md`。重要缺口在对话中说明，其他整理备注按需写入 `整理说明.txt`。
