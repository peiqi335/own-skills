# Seasonal readings at three fictional sites

[SVG](results/Seasonal.svg) · [PNG](results/Seasonal.png) · [PDF](results/Seasonal.pdf) · [TIFF](results/Seasonal.tiff)

Canvas: 101.6 × 50.8 mm

Raster: 2400 × 1200 px at 600 dpi

## Figure structure and purpose

How did each site change between spring and autumn? Each row links the site's spring circle and autumn square on a shared scale. The signed change at right is autumn minus spring. Central fell by 5 mm while North and South rose by 3 and 13 mm. Each site has a single reading per season. The segments show pairing, with no observations between the two seasons implied.

## Local data and artwork

| Use in figure | Local file | Values or processing |
|---|---|---|
| Endpoints and changes | [Fictional readings](../records.csv) | Pair integer millimetres in value by label (site) and group (season). All six keys must occur exactly once. |
| Text, marks and exports | [Style settings](../../assets/style.json) | Arial labels at 8 pt, bold headers at 9 pt, 3.5 pt symbols, 1 pt links and 0.4 pt grid lines. |

## Tools and roles

Checked on 2026-12-13 for the bundled example.

| Tool | Version | Role in this figure |
|---|---|---|
| Python | 3.14.4 | Read inputs and write editable SVG objects |
| Inkscape | 1.4.3 | Export the SVG to PDF and PNG |
| Pillow | 13.0.0 | Save the raster pixels as RGB TIFF with LZW compression |
| Poppler | 26.01.0 | Inspect PDF fonts and render the PDF for review |
| pypdf | 6.21.4 | Check PDF page geometry |

## Rebuild

The package includes the [editable preview](preview.svg). The four links above become active after a local build in a working copy of the skill. To populate them, replace the trial path in the command below with `examples/seasonal/results` and use a new or empty destination.

Working directory: .

Environment: Use the skill directory as project root, Python with Pillow, Inkscape on PATH and Arial Regular and Bold installed. The technical review also uses pypdf and Poppler. For Linux isolation, pass a prepared virtual environment with `--runtime`. If the system lacks Arial, use authorized Regular and Bold files under that environment’s `share/fonts/` for the Inkscape export. Check the PDF with `--font-family Arial` and verify the viewing environment separately. No fonts ship with the example.

Code: [Paired plot builder](build.py)

Outputs: Write Seasonal.svg, Seasonal.pdf, Seasonal.png and Seasonal.tiff to a new or empty directory. The preview is a copy of the reviewed SVG and is not overwritten.

```bash
python3 examples/seasonal/build.py --output-dir /tmp/figure-results
```

The fixed 15–40 mm scale keeps positions comparable across runs. The example rejects values outside that range and coincident markers. Adapt the scale or symbol design before using such data.

## Verification

2026-12-13, original six readings in the distributed example. Repeat these checks for changed inputs.

- Inputs: All three site keys paired across seasons. In a temporary copy, reordering autumn records and changing Central from 27 to 29 moved its square by 12 pt and changed its difference to −3. Removing a pair member or the CSV stopped the build. Restoring the original inputs reproduced the SVG objects. The first isolated export substituted Liberation Sans. After supplying Arial in the private runtime, the isolated SVG, PNG and TIFF matched the ordinary build byte for byte. The PDF embedded Arial and its 127 dpi rendering matched.
- Content: North 18 → 21, Central 32 → 27 and South 26 → 39. Positions follow x = 52 + 6 × (reading − 15) in points. North and South stayed unchanged in the perturbation test.
- Exports: One PDF page with embedded Arial Regular and Bold. All four formats match the canvas above. PNG and TIFF show the same pixels on white.
- Visual: At 127 dpi on the four-format proof, circles and squares remain distinct, the three differences align at right and the minus sign is visible. White backing behind endpoint values keeps grid lines clear of the digits.
- Raster comparison: identical
- Display background: #FFFFFF
