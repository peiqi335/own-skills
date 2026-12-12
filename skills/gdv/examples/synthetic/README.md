# 虚构轨道排版示例

[spec.json](spec.json) 记录虚构的标记、窗口和轨道状态。[tracks.svg](tracks.svg) 仅含几何图形和示意文字。[metadata.json](metadata.json) 给出虚构的序列标识和长度。示例中的来源 URL 仅用于检查输入结构，不发起网络访问。

按[快速入门](../../README.md#依赖与初次运行)执行 `demo`。在结果网页中打开图件，检查页眉的虚构说明、轨道标题、已有标记、缺少轨道的说明和页脚。分别查看 PNG 及 PDF 的实际显示效果。成品不应携带三个原始输入文件。

若只想试普通图册，可使用 `run examples/synthetic/tracks.svg -o ../../../gdv-gallery`。此路径按技能安装在项目的 `.agents/skills/gdv/` 计算。此时不使用 spec 的证据身份或来源记录。
