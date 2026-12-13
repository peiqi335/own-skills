# Writing a supplementary table README

These excerpts use the five fictional observations in [records.csv](records.csv). Each case illustrates a different part of the [six-section template](../assets/table-readme.md). The workbooks and file names below describe temporary test cases. In a delivery, link the actual files relative to the table README.

## One sheet with one observation per row

**Public caption.** Five measurements were scheduled at five sites. Each row represents one site visit. The reading is in millimetres. A blank means that no reading was recorded. The reason is unknown.

| Worksheet | Block range | Row unit and key | Fields, units and denominator |
|---|---|---|---|
| Visits | A1:D6 | One visit per ID | ID, group, reading (mm) and location. All five visits are included. |

| Worksheet, block and fields | Input actually read | Upstream original record | Record locator | Processing and role |
|---|---|---|---|---|
| Visits A1:D6, all columns | [Visit log](records.csv) | Same file | Five rows keyed by id in the supplied example | Copy id, group and location as text. Convert nonblank reading_mm values to numbers. |

**Calculations and record matching.** The five IDs are unique. The workbook preserves source order, including the blank reading for ID `0018`. No rows were joined or excluded.

## Two summary blocks and a separate source workbook

The first section links `Table_S2_visit_summary.xlsx` first and `Source_Data.xlsx` second. All three blocks belong in the same register.

| Worksheet | Block range | Row unit and key | Fields, units and denominator |
|---|---|---|---|
| Summary | A1:C3 | One row per group | Group, scheduled visits and visits with a numeric reading |
| Summary | A5:C8 | One row per group and one pooled row | Population, number at or above 10 mm and percentage of measured visits |
| Source_Data.xlsx::Visits | A1:D6 | One visit per ID | ID, group, reading (mm) and location for all scheduled visits |

| Worksheet, block and fields | Input actually read | Upstream original record | Record locator | Processing and role |
|---|---|---|---|---|
| Source_Data.xlsx::Visits A1:D6 | [Visit log](records.csv) | Same file | id, group, reading_mm and location for all five IDs | Preserve IDs and blanks in the source workbook. |
| Summary A1:C3 | [Visit log](records.csv) | Same file | All IDs by group | Count visits before and after excluding blank readings. |
| Summary A5:C8 | [Visit log](records.csv) | Same file | All numeric reading_mm values by group and across groups | Apply the inclusive threshold before rounding. |

**Calculations and record matching.** A numeric zero would count as measured. The pooled percentage uses all four measured visits, with each visit counted once. Averaging the two percentages is unnecessary even though the group denominators happen to be equal here.

**Original records and calculations.** The values below were checked against the visit log. The percentages use unrounded readings.

| Population | Scheduled | Measured | At least 10 mm | Percentage |
|---|---:|---:|---:|---:|
| North | 2 | 2 | 2 | 100% |
| East | 3 | 2 | 1 | 50% |
| Pooled | 5 | 4 | 3 | 75% |

## A known input with an unidentified upstream version

In this alternative scenario, the visit log is a transcription. An earlier instrument export should support its readings. The log can be opened, but the export version is unknown.

| Worksheet, block and fields | Input actually read | Upstream original record | Record locator | Processing and role |
|---|---|---|---|---|
| Visits A1:D6, all columns | [Visit log](records.csv) | Unresolved — the instrument export version supporting the readings is unknown | Five IDs in the transcription, four with readings | Copy the log without filling the missing reading. |

- **Source addresses.** The local transcription is available. Its register does not identify the instrument export version.
- **Original records and calculations.** All five rows match the transcription. The four numeric readings remain unverified against the instrument records.
- **Submission data access.** Access to the instrument records has not been established.

This disclosure triggers review. If a register identifies the exact upstream file, version and keys but the file is offline, link the register in the upstream column instead. Record separately that the address was checked and the file was not inspected.
