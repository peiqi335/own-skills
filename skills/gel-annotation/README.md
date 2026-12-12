# 凝胶标注

日常看图或准备组会时，给助手原图和上样说明即可。可以口述，也可以附 Excel、CSV、TSV 或 Markdown 表格。

## 先核对，再执行

**Plan 模式**下，助手先按排报孔位，再简述方案。以一张四孔图为例。

> A 排从左到右共 4 孔。
>
> | 孔号 | 拟显示标签 |
> |---|---|
> | A01 | M（Marker） |
> | A02–A03 | 依次为猪、牛 |
> | A04 | NTC（对照） |
>
> 我会在孔上方标短名，检查引线和文字，在原图旁保存标注图和孔位表。

**执行模式**下，回复“第三孔改成牛1，其他不变，直接执行”即可。默认用简洁版式。分组和有依据的尺寸刻度按需加。以 `PCR.png` 为例，每次只新增两个文件。

- `PCR_标注.png` 可直接查看或放进组会 PPT。
- `PCR_孔位.csv` 保存孔号、身份、显示名、坐标和图片匹配信息。下次改字时助手会核对原图并复用位置。

原图和旧结果保留。重名时两个文件用相同的 `_v2`、`_v3` 等后缀。无需手工编辑孔位表。用 Excel 查看含前导零的编号时，按文本列导入以免自动转成数字。详见[记录与绘图](references/records.md)。

## 首次使用

将完整技能目录安装到项目 `.agents/skills/`，重开会话。使用 Python 3.10+、[所列依赖](requirements.txt)和中文字体。读取 XLSX 需要 openpyxl。安装器已准备环境时优先选择项目 `.agents/own-skills-env/` 中版本和 READY 记录匹配的解释器。可用 `GEL_ANNOTATION_FONT_REGULAR` 和 `GEL_ANNOTATION_FONT_BOLD` 指定字体。

## 复现随包示例

以下命令在技能目录运行，仅供安装自检和演示。示例使用[合成图](examples/synthetic-input.png)和[示例记录](examples/records.csv)，保留完整目录输出。最后一条另生成前后对照图 `comparison.png`，目标目录须尚不存在。

```text
python scripts/run.py doctor
python scripts/run.py demo
python examples/run_example.py ../gel-demo
```
