# paper2ppt · 单篇论文汇报

将独立发行包解压到项目的 `.agents/skills/`，确认只嵌套一层 `paper2ppt/SKILL.md`，再打开该项目的新会话。附上论文 PDF、可用的原图和补充材料，说清要讲给谁、讲多久。可以直接说：

> 请给本科生做一次 8 分钟中文汇报，保留关键原图和讲者备注，直接制作。

想先讨论可以说“带我读懂这篇论文，先讲表 2”。改稿时附当前 PPTX，指出要改的页。无需自己填写配置。材料不足时先完成可核对的部分。仅有摘要时无法据此制作已覆盖全文的汇报。

- **交付**　打开 PPTX 的备注查看讲述和出处。原图和图像版原表保留为独立图片，文本来源的表格优先保留为可编辑表，正文和辅助表格可编辑。授权直接制作后连续完成。只做讲解、审阅或局改时不额外生成整套文件。
- **首次试用**　说“检查 paper2ppt 能否运行，再做一次随包演示”。输出目录内的 `presentation.pptx` 可以打开和编辑，`review.json` 记录逐页来源、素材和结构检查。视觉与内容需要另行核对。
- **依赖**　智能体可使用宿主已有的论文阅读、制作和渲染能力。随包脚本需要 Python 3.10+，在独立环境运行 `python -m pip install -r requirements.txt`。本地 PDF 文字和原图提取另可安装 `python -m pip install "PyMuPDF>=1.24"`。视觉复核可用 LibreOffice 或宿主可用的演示软件。请准备覆盖材料文字的字体，模板默认在 Linux 使用 Noto Sans CJK SC，Windows 使用 Microsoft YaHei，macOS 使用 PingFang SC。

## 脚本试用

在解压后的技能目录运行，或从工作区指定脚本的完整路径。省略输出目录会在当前工作区新建 `paper2ppt-*`。演示只读取随包虚构论文，不上传文件。

```text
python scripts/run.py doctor
python scripts/run.py demo
python scripts/run.py check "汇报.pptx" --require-notes
```

`doctor` 报告本地制作依赖和可选能力，不能探测所有宿主工具。`check` 只读检查文件结构。各命令可加 `--json`，退出码 0 表示此命令完成，1 表示遇到问题，2 表示命令行参数错误。

[更换演示版式](examples/README.md) · [智能体分页与布局辅助](references/presentation-planning.md) · [能力与故障处理](references/tool-routing.md) · [许可](LICENSE)
