# Figure X — Descriptive title

[SVG](results/Figure_X.svg) · [PNG](results/Figure_X.png) · [PDF](results/Figure_X.pdf) · [TIFF](results/Figure_X.tiff)

Canvas: 180 × 150 mm  
Raster: 4252 × 3543 px at 600 dpi

## Figure structure and purpose

Describe the question, plotted population, units, encodings and denominators. For a composite, identify each panel and its role. Use a small panel table when this helps the reader.

## Local data and artwork

| Use in figure | Local file | Values or processing |
|---|---|---|
| Measurement axis | [Measurements](measurements.tsv) | Specify the version, fields, units, selection and identifier mapping. |

List each input actually read, including dedicated settings, panel sources and external artwork. Link artwork credits, license evidence, modifications and required attribution in the third column. Place links to upstream evidence used only for provenance below the table.

## Tools and roles

| Tool | Version | Role in this figure |
|---|---|---|
| Tool name | Checked version | Name the operation performed on this figure. |

## Rebuild

Working directory: .  
Environment: System Python with the libraries listed above.  
Code: [Figure builder](build_figure_x.py)  
Outputs: The four Figure_X files in the output directory. State every other write or replacement.

```bash
python3 Figure_X/build_figure_x.py --output-dir /tmp/figure-results
```

For a composite, link the panel build records separately and identify the editable layout and export entry. List shared project code on Code lines. Replace the example command, dimensions, paths and rows with the actual delivery values.

## Verification

YYYY-MM-DD, identified build or source version.

- Inputs: Record the files and mappings checked and the outcome of the isolated build.
- Content: Give the source comparison, observed result and coverage. Link applicable panel checks.
- Exports: Name the files checked and report measured dimensions and format-specific results.
- Visual: Identify the inspected export, display size, features examined and findings.

- Style: Identify the shared configuration, target width and overrides. Give the guideline, date and submission stage for a journal override.
- Fonts: Record requested and actual font families and weights for ordinary labels, panel letters and sequence text where applicable. Identify editable, outlined and rasterized text. Record PDF font embedding and any renderer font configuration used in the build.
- Measurements: Record final text sizes and stroke widths, panel scales and alignment. Identify direct export measurements, master-only measurements and visual observations separately. For photographs or gels, give the original crop pixels, placed size and effective ppi.
- Raster comparison: identical
- Display background: #FFFFFF

Use `identical` for same-source, same-colour lossless raster outputs. For intentional colour or rendering differences select `visual`, explain the difference and review the four-format proof. Set the actual display background. For each original photo or gel crop, add a Verification line such as `- Source raster: panel O | 600 x 400 px | 50 x 30 mm | 300 ppi`, substituting its source pixels, placed size and applicable target. For submission, name the exact upload file, its dimensions, colour mode, compression and size; record the observed readability and any journal-specific exceptions.

Record outstanding publication rights, author confirmation or journal-specific checks when applicable.
