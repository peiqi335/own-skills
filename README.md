# own-skills · 科研工作流技能集

裴崎维护的七个中文科研技能。适合整理已有结果、制作科研图表和准备单篇文献汇报。每个技能都能单独安装，附可在本地试用的材料。

七个技能各自完成 **v1.0.0** 本地定档，今后分别更新和安装。每个技能有自己的 `VERSION`、变更记录和摘要。尚未公开发布。查看[版本索引](CHANGELOG.md)、[安装与回退](docs/maintenance.md)、[本机验收](docs/validation.md)、[协作接口](shared/INTERFACE.md)和[版本备份说明](docs/maintenance.md#版本备份与恢复)。

## 第一次使用

有单个 `.skill` 文件时，用 ZIP 解压工具展开，将其中的技能文件夹放在目标项目的 `.agents/skills/` 下。每个包都带有自己的中文 README。重新打开项目对话，说出需求即可。需要助手确认环境时，说“检查这个技能能否正常运行，给我看随包示例”。只改局部可以直接点明修改范围。

## 选一个技能

| 技能 | 可以这样提问 | 随包示例 |
|---|---|---|
| [gel-annotation](skills/gel-annotation/SKILL.md) | 先按排核对孔位和标签，确认后再标注胶图。 | [合成胶图和复核分栏](skills/gel-annotation/README.md#复现随包示例) |
| [primer-blast](skills/primer-blast/SKILL.md) | 只有基础信息，先列出所需资料，收到报告后做成离线矩阵。 | [离线结果、参数与归档核对](skills/primer-blast/README.md) |
| [blastn](skills/blastn/SKILL.md) | 我还没下载结果，帮我核对哪些已有报告可以取回，最后做成离线报告。 | [查询、命中和逐段比对](skills/blastn/README.md) |
| [gdv](skills/gdv/SKILL.md) | 我还没有轨道图，帮我理清要保存哪些资料，齐备后做成证据图。 | [轨道图册和严格证据图](skills/gdv/README.md) |
| [figure-production](skills/figure-production/SKILL.md) | 根据这份数据制作适合论文的分组比较图。 | [生成并检查四种格式](skills/figure-production/examples/README.md) |
| [format-tables](skills/format-tables/SKILL.md) | 把几份数据做成英文附表，保留编号和单位。 | [虚构工作簿与模板](skills/format-tables/examples/README.md) |
| [paper2ppt](skills/paper2ppt/SKILL.md) | 用这篇论文直接做一次三分钟的中文汇报，保留原图和备注。 | [虚构算法研究](skills/paper2ppt/examples/README.md) |

前四项为生产类技能。制图、附表、文献汇报提供工作流程、模板和检查工具，由助手完成专业创作。

## 三个资料技能如何一起用

“我现在只有对象的基础信息，希望把 Primer-BLAST、BLASTN 和 GDV 整理成一个离线网站。请先列出需要取得的资料。”

助手先整理需求，再把所有访问合成一份清单。你确认范围后，助手按授权接收和归档，最后给你网站入口、完成数量和预览。新任务提交、登录和验证由本人完成。有本地材料时可直接说“把这些报告和图件整理成离线网站”。

将需要处理原始材料的技能并排安装。三个正式版入口都能运行 `site`，只需要调用其中一个。与旧 2.0.2 混装时请从新版入口启动。若别人已经交付标准成果目录，只需任意一个新版技能即可用 `assemble` 组合网站。扫描材料目录时跳过子目录中的标准网站，需要合入时单独指明。共同项目和对象标识须有明确依据，重名文件不自动关联。原始 HTML、XML 和原图不随网站复制。移动时复制整个输出目录，双击 `index.html`。已保存的带参链接只在主动点击时联网，重新查询会发起新请求。输出仍可能含科研内容，分享前自行核对。

仅在需要下载原件时，请助手为网站和原件建立相对链接。移动时保留两者的相对位置。部分浏览器会直接打开本地文件，需要另存时可右键选择“链接另存为”。本机 Chrome 已实测可按住 Alt 单击下载。

本地材料足够时直接离线制作。资料不足时先展示访问清单，经整批确认才可取回指定的已有报告或公开版本摘要。网页交接与本人提交分开，程序不提交新查询。真实服务可用性尚未实测。解压单个发行包或使用安装器以获得所需共用文件。源码目录单独复制会遗漏共享组件。旧版 `blast-results` 与 `gdv-offline-evidence` 已退出发行清单，新旧命令、清单和回放工具分开使用。

## 安装到项目

需要 Python 3.10 或更新版本。以下命令从本仓库根目录运行，目标项目须已存在。建议使用虚拟环境。将技能名与项目路径换成实际值。默认安装器只复制[公开文件清单](tools/public-files.txt)中的资源并写入版本号，不安装依赖，不覆盖同名目录。

使用安装器时，以下两种写法任选其一。带 `--with-deps` 会用独立环境安装声明的 Python 依赖，可能访问软件包索引。已经有合适的环境或仅使用规则时可省略这个选项。只有安装成功才切换目录。

**Bash**

```bash
python3 tools/distribute.py install gel-annotation --project "/path/to/project" --require-version 1.0.0 --with-deps
```

**Windows PowerShell**

```powershell
py -3 -X utf8 tools/distribute.py install gel-annotation --project "D:\科研项目" --require-version 1.0.0 --with-deps
```

只有发行包时，将单个 `.skill` 作为 ZIP 解压至目标项目的 `.agents/skills/`，保留一层技能名目录。核对 `.agents/skills/<技能名>/SKILL.md`、`LICENSE` 和 `VERSION`。依赖安装在运行脚本的同一 Python 环境。用包旁的 SHA256SUMS 与实际摘要核对，保存对应版本的安装包可离线复装。

**查版本和升级**

运行 `python tools/distribute.py --version` 查看各技能，或用 `python tools/distribute.py version gel-annotation` 只查一项。项目中使用已安装副本。修改开发仓库不会自动改变项目。

升级前用 `python tools/distribute.py status gel-annotation --project "/path/to/project"` 对照文件。先分离项目规则与自定义脚本，再按[升级与回退](docs/maintenance.md#项目升级与回退)操作。旧目录会完整备份，项目定制不会自动合并。当前本地定档没有远程标签。

对话为主入口。也可以在项目工作区使用安装器给出的 Python，运行 `python .agents/skills/技能名/scripts/run.py doctor` 或将末尾换成 `demo`。生产类的 `run` 接收已有材料；制图、附表和文献汇报的 `check` 用于核验成品，创作方案由助手依据材料选定。复杂输入、可变示例和精确参数见各自的 README。

## 启动和确认

在目标项目启动新会话。三端均支持项目目录 `.agents/skills/`。可以自然描述任务，也可以明确选择技能。

| 客户端 | 示例 |
|---|---|
| [Codex](https://learn.chatgpt.com/docs/build-skills) | 输入 `$gel-annotation`，说明图片和记录位置 |
| [OpenCode V1](https://opencode.ai/v1/docs/skills/) | 在目标项目运行 `opencode debug skill` 确认加载位置，再在对话中点名技能。支持 [新版语法](https://opencode.ai/docs/skills/) 时可用 `@gel-annotation` |
| [Google Antigravity 桌面端](https://antigravity.google/docs/skills/) | 在消息框输入 `/gel-annotation`，也可直接描述任务 |

具体脚本以已加载的技能目录定位。宿主的文件、终端、读图和渲染权限分别核查。仅显示路径或收到脚本成功提示，不能代替目视验收。

## 环境与项目偏好

- BLAST 离线工具仅需标准库。凝胶标注还需中文字体，详见[字体设置](skills/gel-annotation/README.md#首次使用)。GDV 转换依赖系统 Cairo，详见[安装与验证](skills/gdv/README.md#依赖与初次运行)。
- 单张图的 PDF 尺寸检查使用 pypdf。完整四格式校样另需 Inkscape 和 Poppler。Bubblewrap 隔离重建与 GDV 进程映射审计仅在受支持的 Linux 环境启用。
- 附表按需使用 Excel、Calc 或 WPS 目检。文献汇报需要可编辑幻灯片制作和实际渲染能力。仅当本地提取 PDF 时另需 PyMuPDF，预检不下载论文。
- 三个资料技能直接内置专业默认，按本次要求和材料登记执行。其他技能先按用户本次要求，再依次采用其选用的项目配置、已确认的任务约定及公共默认。设置示例见[凝胶](skills/gel-annotation/references/records.md#版式)、[制图](skills/figure-production/references/strict-delivery.md)、[附表](skills/format-tables/references/strict-delivery.md)和[文献汇报](skills/paper2ppt/references/project-profile.md)。项目偏好不改变证据和授权范围。

## 开发与许可

七个技能的源码在 [skills/](skills/)，共享组件在 [shared/](shared/)。[维护说明](docs/maintenance.md)列出测试入口、历史记录和本地发行目录。

在开发环境中运行 `python -m pip install -r requirements-dev.txt`，准备上面的系统依赖和中文字体，再运行 `python -X utf8 -B -m unittest discover -s . -v`。用 `python tools/distribute.py package --skill primer-blast --output dist/check/primer-blast` 在新目录试打单个包。正式定档使用独立的 `freeze` 命令，详见[维护说明](docs/maintenance.md#独立构建)。

原创代码与配套文档采用 [MIT 许可](LICENSE)。第三方数据、历史演示材料和用户输入的权利归属见[资源登记](docs/assets.md)。
