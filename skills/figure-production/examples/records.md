# Three ways to document a figure

These excerpts use fictional artwork on a 76.2 × 50.8 mm canvas. Each test produced SVG, PDF, PNG and TIFF files. The two raster outputs measured 1800 × 1200 px at 600 dpi. Use the [full outline](../assets/figure-readme.md) for the five sections and required fields. The excerpts show how the detail changes with the figure.

## A simple bar chart

**Figure structure and purpose**

The bars compare completed runs at two test benches. East completed 18 runs and West completed 32. Both bars start at zero. Each millimetre of bar length represents one run.

**Tools and roles**

Versions checked on 2026-12-13 in the export environment.

| Tool | Version | Role in this figure |
|---|---|---|
| Python | 3.14.4 | Run the export script |
| Inkscape | 1.4.3 | Export the editable SVG to PDF and PNG |
| Pillow | 13.0.0 | Write the TIFF from the PNG pixels |

**Verification**

- Content: The bars in the master start at x = 24 mm and extend 18 and 32 mm, respectively. The source contains only totals.
- Visual: At 127 dpi the four proofs show East above West, with both values clear of the bar ends.

## Two modules above one receiving unit

**Figure structure and purpose**

A and B depict two modules. C represents the receiving unit. The rectangles illustrate placement only. Their areas do not encode quantities.

| Panel | Master group | Size at 1:1 (mm) | Visible bounds in mm (left, top, right, bottom) |
|---|---|---|---|
| A | panel-A | 20 × 12 | 8, 7, 28, 19 |
| B | panel-B | 34 × 16 | 34, 5, 68, 21 |
| C | panel-C | 40 × 20 | 18, 24, 58, 44 |

**Verification**

- Content: Measurements use the three coloured rectangles in the SVG master. The white background and separate panel letters are excluded.
- Visual: In the first proof, the letter B touched A. Increasing the horizontal gap to 6 mm cleared the letter in all four 127 dpi proofs.

| Check | Measurement in the master | Result |
|---|---|---|
| Upper row | A and B have vertical midpoints of (7 + 19)/2 and (5 + 21)/2 mm | Both at y = 13 mm |
| Lower panel | The upper group spans x = 8–68 mm. C spans x = 18–58 mm. | Both centred at x = 38 mm |
| Horizontal clearance | Left edge of B minus right edge of A | 6 mm |
| Vertical clearance | Top of C minus lower edge of B | 3 mm |
| Lettering | Editable Arial Bold at final size | PDF font embedded, estimated at 9 pt |

## A cropped raster image

**Local data and artwork**

The synthetic field contains three discs. It was drawn for this example to test cropping and placement. The original file is retained separately from the crop embedded in the SVG.

| Asset | Original size | Crop in px (left, top, width, height) | Placed size | Effective density |
|---|---|---|---|---|
| `field.png` | 800 × 600 px | 40, 60, 720, 480 | 50.8 × 33.8667 mm | 360 × 360 ppi |

**Verification**

- Source raster: Field | 720 x 480 px | 50.8 x 33.8667 mm | 300 ppi
- Content: The crop retains all three discs in their original orientation. The source exceeds the 300 ppi target on both axes.
- Visual: The four proofs show the smallest disc below the two larger discs. All edges remain visible.
- Raster comparison: identical
- Display background: #FFFFFF

The source density uses the cropped pixels before any resampling. The 600 dpi setting describes the exported page.
