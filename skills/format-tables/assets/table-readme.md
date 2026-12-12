# Supplementary Table S{{number}}. {{Descriptive English title}}

## Title, files and manuscript references

[Download the workbook](results/Table_S{{number}}_{{short_name}}.xlsx)

**Manuscript reference.** {{Section, figure or result supported. List any additional deliverables and their corresponding blocks.}}

**Public caption.** {{Write a publishable English caption. Identify the unit of observation, population, relevant denominators, symbols and exceptions. Name the relevant public data or approved access route where needed.}}

## Worksheets and field definitions

<!-- Link every delivered XLSX in the first section. For additional files use filename.xlsx::Sheet in the Worksheet column below. -->

| Worksheet | Block range | Row unit and key | Fields, units and denominator |
|---|---|---|---|
| {{Exact worksheet name}} | {{A1:D18}} | {{One row per object and its record key. Identify any summary rows.}} | {{Column names or groups, units, population, denominators and missing-value conventions.}} |

## Data sources and record locations

| Worksheet, block and fields | Input actually read | Upstream original record | Record locator | Processing and role |
|---|---|---|---|---|
| {{Sheet, block and fields supported}} | [{{File actually read}}]({{relative_input_path}}) | [{{Original record or itemized historical manifest}}]({{relative_original_path}}) | {{Exact file and version plus source field, record key, or sample, image and lane.}} | {{Selection, join and calculation. Name any check-only inputs and give the applicable public access route separately.}} |

<!-- Distinguish these roles when filling the table. Remove this guidance from the completed README.
Input actually read. Link the local data read by the builder, such as a summary TSV or the current manuscript. Use “Same file” in the original-record column when the build reads the original directly.
Upstream original record. Link the original or an itemized register that gives the exact file, applicable version and record key. For an offline archive, preserve the recorded historical path and link the register that supplies it. For aggregated results, identify the full detail needed to check the counts and label any row locator that points only to a representative record.
Public access. Where applicable, label the original download URL from the archive and record the accession and version. If only a current public entry is known, label it as the current entry. For a restricted source, record the applicable access route. Keep internal archive paths in the project README.
During manual review, map every source row to its worksheet, block or fields, identifying any build-time check separately. Then trace every delivered block back to its source rows. For a discrepancy, record the source-row label or the uncovered worksheet and range. Shared inputs and multiple sources per block are allowed.
For unresolved provenance use “Unresolved —” followed by the missing record and its effect. When only addresses are being documented, cite the register used to check the address and report separately whether the original file was inspected.
-->

## Calculations and record matching

{{Specify inclusion, exclusions, deduplication, keys, expected cardinality and unmatched rows. Explain pooled results, thresholds, underlying precision and display rounding. For direct transcription identify the source and fields.}}

## Rebuild

**Working directory and environment.** {{Directory, tool names and actual versions.}}

**Code.** [{{Builder or reproducible export entry}}]({{relative_code_path}})

```bash
{{Command to generate the delivery in a new temporary output directory.}}
```

**Outputs.** {{List every generated file, including siblings from a shared builder, and identify the files installed for this table.}}

## Verification and submission status

- **Version and date.** {{Identify the exact workbook reviewed and the check date.}}
- **Source addresses.** {{Identify the historical register used to check the URL or path, filename, applicable version and record key. For a recorded address whose original file was not inspected, say so explicitly.}}
- **Original records and calculations.** {{State which original records were inspected, the fields and coverage of the checks, and any remaining limits. Record checks outside the task scope as not performed.}}
- **Submission data access.** {{Record the public link or approved access route checked for reviewers under the target journal's requirements, or say that submission access has yet to be checked.}}
- **Rebuild and visual inspection.** {{Report the observed result, application and version, sheets and regions inspected. Identify any checks not run.}}
- **Project technical review.** {{State the checks passed, failed or pending.}}
- **Journal and submission stage.** {{Record the target, stage, official guideline URL and access date, or state that no journal has been selected. Specify actual upload names, caption location and data-access checks once known.}}
- **Detached submission review.** {{List the documents, attachments and permitted links examined without access to this README. Record what a reviewer could interpret and retrieve, and any remaining restrictions.}}
- **Author confirmation.** {{Record the version and date confirmed by the author, or state that confirmation is pending.}}
