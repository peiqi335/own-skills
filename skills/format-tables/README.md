# 科研制表 · format-tables

把 CSV、制表符文本、工作簿、期刊模板或已确认的数据交给助手，直接说“将这两份记录整理为英文投稿附表。保留编号和缺失值，按组汇总，注明各列单位和分母”。也可以说“只检查这个 XLSX 的编号和公式，不要改文件”。

把解压后的 `format-tables/` 放到项目的 `.agents/skills/` 下，在项目中新开会话。可明确点名 `format-tables`。材料能确定的字段无需重新说明。合并键或汇总口径不清时，先整理已确定的明细，只询问影响结果的问题。

- **正式附表**　默认按[逐表交付规范](references/strict-delivery.md)在 `Table_Sn/` 维护英文 README，在 `results/` 交付可编辑工作簿和指定附件。已有项目沿用原约定。
- **普通工作簿或指定模板**　按指定范围和版式制作，保留原件。只填模板或只改局部时不额外建立附表目录。
- **检查**　报告实际检查范围、错误位置和待复核事项。仅需检查时不用准备整套项目说明。
- **试用**　说“检查环境，再做一份多工作表示例”。打开输出的 `multi.xlsx`，可查看记录、汇总和字段定义三张表。

## 可选命令

以下在本技能目录运行。使用 Python 3.10+ 的独立环境，同一解释器安装依赖。自检只需标准库。

```text
python scripts/run.py doctor
python -m pip install -r requirements.txt
python scripts/run.py demo --style multi --output trial
python scripts/run.py check trial/multi.xlsx --text-id "Records!A2:A6" --layout
```

省略 `--output` 时在当前工作区创建唯一目录。指定目录须不存在。查看 [五种版式及变更数据的用法](examples/README.md)。检查退出码 0 表示本次机器检查通过，1 表示错误，2 表示待核。需要目视确认实际显示或重算公式时，另用 Excel、Calc、WPS 等可用应用。

[表格选择与复核](references/scenarios.md) · [严格交付](references/strict-delivery.md) · [许可](LICENSE)

## 检查工作簿

普通工作簿、期刊模板、项目归档分别按以下方式检查。只运行适用的一项，文件名、工作表和范围换成实际值。命令转交[原有只读检查器](scripts/verify_table.py)，无需联网或运行项目构建脚本。

```text
python scripts/run.py check "Results.xlsx" --block "Records!A1:C4"
python scripts/run.py check "Results.xlsx" --template "Journal.xlsx" --template-range "Records!A1:C1"
python scripts/run.py check "Table_S1/README.md" --profile strict
```

- **通用**　可直接给 XLSX。单行表头的区域可重复传入 `--block`。用 `--text-id` 检查指定范围内非空编号是否存为文本，`--layout` 提示自动转换、间距和截断风险。不能凭此找回丢失的前导零。
- **期刊**　传入单独的官方模板和一个或多个 `--template-range`，只框选需保留的区域，避开应替换的示例值。检查器逐格比对模板中非空内容的值、类型和公式，以及选区内的样式和合并范围。模板空白格可填写。公式计算结果、筛选、冻结、Excel 表对象、数据验证、保护和打印设置另行核对。
- **严格**　以项目 README 为入口核对所有登记的工作簿。如需文本编号或布局检查，另对相应 XLSX 运行。其他附件按其类型单独核对。
