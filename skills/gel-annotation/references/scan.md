# 局部核对

仅在执行时按需使用。清晰图可跳过。所有预览放本轮系统临时目录，以下 `TMP` 指该目录，`VIEW` 指与成图方向一致的图片。方向不变时直接使用原图。需要网格或调整方向时，先在技能目录运行下列命令，并与绘图使用一致的旋转、镜像参数。后续用 `TMP/locate/view.png`，不重复旋转。

```text
python scripts/run.py run 原图.png --locate --output TMP/locate
```

## 孔位

根据疑点选择命令，每次使用新的临时子目录。

```text
python scripts/scan_gel.py --out-dir TMP/wells-A wells VIEW --row y0,y1
python scripts/scan_gel.py --out-dir TMP/candidates-A detect-wells VIEW --row y0,y1
python scripts/scan_gel.py --out-dir TMP/zoom-A zoom VIEW --at x,y --size 240
python scripts/scan_gel.py --out-dir TMP/lanes-A lanes VIEW --xs x1,x2,x3 --ys y1,y2,y3
```

- 孔壁不清时用 `wells` 看增强对照，`detect-wells` 提供候选，`zoom` 放大局部。候选序号不能当作原孔号。孔壁仍不清时保留疑点。
- 密集或倾斜时用 `lanes` 叠线，逐孔提供对应的 x、y。查看疑点及边缘孔，确认红线与青色横线交于孔心。修正后用相同坐标绘图。只要求定位时交付孔表与叠线预览。

## 尺寸刻度

仅在用户需要且有本图规格依据时使用。可以用以下命令看候选或核对刻度。亮带数不能确定 Marker 型号。

```text
python scripts/scan_gel.py --out-dir TMP/peaks detect-bp VIEW --marker-x x --y-range y0,y1
python scripts/scan_gel.py --out-dir TMP/ticks bp VIEW --marker-x x --bands label:y,label:y
```

给[绘图命令](records.md#定位与核对)加 `--scales TMP/scales.csv`，表头为 `排号,孔号,y,显示名,依据`。一行一个已核实刻度，省略无法确认的档位。成图后检查刻度与标签是否遮挡。
