# blastn · BLASTN 已有结果取回和离线报告

> `$blastn` “我还没有 BLASTN 结果，只有这批对象的基础信息。帮我理清需要取得哪些资料，最后做成能拷到 U 盘的离线报告。”

将包中的 `blastn` 放入项目的 `.agents/skills/`，新开会话后手动调用。上例使用 Codex 语法，OpenCode V2 用 `@blastn`，Antigravity 用 `/blastn`。OpenCode V1 可在对话中明确要求使用 `blastn` 技能。部分客户端无法强制关闭自动调用。无需先下载报告、建目录或写配置。

## 从提出需求到打开结果

1. **说需求。** 告诉助手想整理哪批对象。已有任务编号（RID）或本地 XML 时可直接指出。完整的本地报告可跳过接下来的两步，全程离线。
2. **看清单，确认一次。** 助手列明已有和缺少的资料、访问平台、外发内容及数量、需要你操作的环节、预计成果和保存位置。即使涉及多个技能也只确认一次。若要扩大范围，助手会先说明变化、重新确认。
3. **接收资料。** 你同意后，程序可按指定的已有 RID 请求单文件 XML2。新任务由你本人在官方页面提交，登录和验证也由你完成。交接后告诉助手“已完成，继续”并指出取得的文件或任务编号。助手接着归档，涉及新增外发信息时先征得你同意。
4. **查看成果。** 助手给出离线入口、完成数量、报告预览和仍缺的内容。打开报告，可在命中图、结果表和逐段比对之间跳转。

RID 有时效，等待、失效、访问受限和无法读取都不能当作无命中。程序不会自动重新查询，受阻时先处理已有材料。在线取回尚未进行真实联网验收。

交接时如果第一份文件没保存完整，提供补交文件并说“这是刚才那份的完整文件，继续”即可。原文件保留，已确认可用的主文件不会被自动替换。不同对象的文件可以重名，只需说明各自对应谁。

## 首次试用

Python 3.10 及以上版本，仅需标准库。浏览成品无需 Python。可说“检查并演示 blastn”，或从项目根目录执行以下命令，每次指定输入和技能目录之外的新输出目录。

```text
python .agents/skills/blastn/scripts/run.py doctor
python .agents/skills/blastn/scripts/run.py demo -o demo-site
python .agents/skills/blastn/scripts/run.py run .agents/skills/blastn/examples/observations-xml2.xml -o demo-xml2
python .agents/skills/blastn/scripts/run.py run .agents/skills/blastn/examples/observations.xml --query "Example B" -o one-report
```

[经典 XML](examples/observations.xml)和[单文件 XML2](examples/observations-xml2.xml)均使用虚构数据。打开示例目录下的 `index.html`，选择 Example A 查看色条和逐段比对，选择 Example B 查看无命中页。`one-report` 应只含 Example B。

## 处理自己的材料

- 直接提供一份经典 XML、完整单文件 XML2 或文件夹。多查询报告按每条查询分别展示。当前不读取 ZIP、分卷或依赖外部文件的 XML2。报告统计自相矛盾时保留原件和说明，其他有效查询仍可浏览。其他 BLAST 程序和不完整文件需另行核对。
- 只允许一项时提供一份 XML 和完整查询标题。标题缺失或为占位文字时使用该条查询 ID。两者均区分大小写，重复或找不到时停止导出。此时不能加 `--source-root` 附上整份原件。
- 用 [检查说明](references/reading.md)核对标题、长度、命中和比对。点击 Graphic Summary 色条或 Descriptions 标题可前往 Alignments 并返回。
- 混合材料用 `site`，需安装相应专业技能。助手按本次明确的关系维护 `links.json`，仅查看时不写入。一个多查询文件可能涉及不同对象，缺少明确依据时保持独立。
- 仅合并标准成果用 `assemble`。扫描目录会跳过已有网站，需加入的成品请明确指定。含矩阵的综合网站可通过 `site.json` 中的 `matrix_groups` 获取分区直达链接。

移动时复制整个网站目录。网站默认不附原始 XML，仍可包含研究内容、RID、来源文件名和摘要，分享前请核对范围。助手直接说明交付缺口，其他整理备注按需写入 `整理说明.txt`。

技术说明见独立包的 `scripts/shared/INTERFACE.md`，源码仓库见根目录的 `shared/INTERFACE.md`。
