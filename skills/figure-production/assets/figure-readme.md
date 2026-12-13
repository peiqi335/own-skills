# Figure X — Descriptive title

[SVG](results/Figure_X.svg) · [PNG](results/Figure_X.png) · [PDF](results/Figure_X.pdf) · [TIFF](results/Figure_X.tiff)

Canvas: 180 × 150 mm  
Raster: 4252 × 3543 px at 600 dpi

<!-- Adapt this outline to the actual release. Replace all examples and prompts.
Keep the five headings in order. Use short prose for decisions and tables for
comparable records. Combine related details and remove unused optional blocks.
If a required check is incomplete, explain the gap and its effect. -->

## Figure structure and purpose

Explain what the reader should compare, which observations are shown and what the marks mean. Specify units, denominators and limits on interpretation where relevant. Link the approved caption if available.

<!-- For several panels, consider a table of panel, question, data subset and encoding.
A short paragraph may cover a single chart. -->

## Local data and artwork

| Use in figure | Local file | Values or processing |
|---|---|---|
| Measurement axis | [Measurements](measurements.tsv) | Give the input version, columns, units, filters and mapping to marks. |

<!-- One input link per Local file cell. Include every file actually read, such as
style settings, adopted panel masters and artwork. Put origin, rights, credit and
edits in the last column or link the corresponding registry entry. Separate upstream
evidence used only for provenance from build inputs. Identify source versions or
hashes when needed to distinguish files. For a few verified constants in code,
link that file here and identify the constants, units and original evidence.
For approved generated illustrations, document the specific asset and authorized
use, origin, edits, scientific review and applicable disclosure. -->

## Tools and roles

Versions checked on YYYY-MM-DD in the build environment.

| Tool | Version | Role in this figure |
|---|---|---|
| Tool name | Checked version | State the actual drawing, assembly, export or verification step. |

<!-- Give different check dates within the corresponding cells. Record historical
analysis software separately. Mark an unchecked version as not verified. -->

## Rebuild

Working directory: .  
Environment: Identify the interpreter, libraries and rendering environment.

Code: [Figure builder](build_figure_x.py)  
Outputs: Name the files written to the target directory and any other writes or replacements.

```bash
python3 Figure_X/build_figure_x.py --output-dir /tmp/figure-results
```

<!-- For scripted builds, use one command from the project-relative working
directory and link all project code on Code lines. For manual work, describe the
actual editable master, layers and export settings instead of inventing a command.
Use individual file checks for manual or nonstandard deliveries.
For a composite, link panel build records and identify the adopted layout.
Where useful, add a separate table with Panel, Source, Generation method and
Editable source. Distinguish drawing from data, assembling existing panels and
exporting a master. Locate any manual edits and explain how to repeat them.
These details do not replace the input table or the Code lines.
A useful layout table combines panel version, source size, placed size, scale and
alignment reference. Explain any intentional exceptions. -->

## Verification

YYYY-MM-DD, identify the reviewed version.

- Inputs: State which files and mappings were checked and whether isolated rebuilding was verified.
- Content: Report what matched the source, the coverage and any discrepancies.
- Exports: Identify the examined files, actual dimensions and format-specific findings.
- Visual: Give the viewed export or proof, display size, visible findings and limitations.

<!-- Keep the four summary lines. Use a table for repeated measurements or checks.
Group by panel, format or check as appropriate. Include the basis, observed result
and unresolved items. Distinguish master measurements, export measurements and
visual observations. Separate inherited findings from current checks. Report
the observed effects of changing an input and withholding a required one when
testing a new or changed data mapping. Identify the restored release version.
Note checks of editable objects, standalone files and the visual reading order
where relevant. Cover the applicable details below only once.

Style and fonts: configuration, final width, overrides, requested and actual faces,
weights, final point sizes, stroke widths, editable or converted text, raster sources,
PDF embedding and relevant renderer settings.
Layout: visible bounds, excluded elements, reference axes or groups, scaling,
measured midpoint offsets and gaps. Link existing panel checks when applicable.
Images: credit, original pixels after cropping, placement and effective ppi on
both axes. Add a separate line for every original photo or gel crop in this form:
`- Source raster: panel O | 600 x 400 px | 50 x 30 mm | 300 ppi`
The last value is the target. Use the actual crop and placement in the first two fields.

Set the proof background below. Use identical for same-source, same-colour
lossless raster exports. For intentional differences use visual, explain why
and review the four-format proof. -->

- Raster comparison: identical
- Display background: #FFFFFF

<!-- For submission, give the guideline, date, stage, exceptions and actual upload
files with dimensions, colour mode, compression, size and readability. Distinguish
technical findings, publication rights and author approval. Remove these notes. -->
