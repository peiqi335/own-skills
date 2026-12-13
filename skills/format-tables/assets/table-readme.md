# Supplementary Table S{{number}}. {{Descriptive English title}}

<!--
Use the six headings in order. Keep the field labels and both registration headers.
Replace every prompt, remove these comments and write for the readers of this table.
Use short prose for purpose, decisions and limitations. Use tables for comparable
details such as calculation rules, tool versions and check results. Add third-level
headings as needed. Omit unused examples and optional detail. State why a required
check is pending and what it affects. Keep the labelled lines outside tables.
-->

## Title, files and manuscript references

[Download the workbook](results/Table_S{{number}}_{{short_name}}.xlsx)

<!-- Link the main workbook first, then every other file in results/. For several
attachments, give the file links, corresponding blocks or figures and intended
uses in a single table. Keep private locations out of the public caption. -->

**Manuscript reference.** {{Section, figure or result supported. List any additional deliverables and their corresponding blocks.}}

**Public caption.** {{Write a publishable English caption. Identify the unit of observation, population, relevant denominators, symbols and exceptions. Name the relevant public data or approved access route where needed.}}

## Worksheets and field definitions

<!-- Use one continuous register per section. The checker reads only the first
populated table with the required header. Enter one row per block, including
its header and any summary rows in the A1 range. Use the exact sheet name for
the main workbook and filename.xlsx::Sheet for each additional workbook. -->

| Worksheet | Block range | Row unit and key | Fields, units and denominator |
|---|---|---|---|
| {{Exact worksheet name}} | {{Full A1 range, e.g. A1:D18}} | {{One row per object and its record key. Identify any summary rows.}} | {{Column names or groups, units, population, denominators and missing-value conventions.}} |

## Data sources and record locations

| Worksheet, block and fields | Input actually read | Upstream original record | Record locator | Processing and role |
|---|---|---|---|---|
| {{Sheet, block and fields supported}} | [{{File actually read}}]({{relative_input_path}}) | [{{Original record or itemized historical manifest}}]({{relative_original_path}}) | {{Exact file and version plus source field, record key, or sample, image and lane.}} | {{Selection, join and calculation. Name any check-only inputs and give the applicable public access route separately.}} |

<!-- Group fields only when they share the same sources and processing.
Keep all source rows in the register above. Use an additional table only for
details such as version history or publicly accessible records.
Input actually read. Link the local data read by the builder, such as a summary TSV or the current manuscript. Use “Same file” in the original-record column when the build reads the original directly.
Upstream original record. Link the original or an itemized register that gives the exact file, applicable version and record key. For an offline archive, preserve the recorded historical path and link the register that supplies it. For aggregated results, identify the full detail needed to check the counts and label any row locator that points only to a representative record.
Public access. Where applicable, label the original download URL from the archive and record the accession and version. If only a current public entry is known, label it as the current entry. For a restricted source, record the applicable access route. Keep internal archive paths in the project README.
During manual review, map every source row to its worksheet, block or fields, identifying any build-time check separately. Then trace every delivered block back to its source rows. For a discrepancy, record the source-row label or the uncovered worksheet and range. Shared inputs and multiple sources per block are allowed.
For unresolved provenance use “Unresolved —” followed by the missing record and its effect. When only addresses are being documented, cite the register used to check the address and report separately whether the original file was inspected.
-->

## Calculations and record matching

{{For a direct copy, name the fields and any type conversions. For derived results, explain inclusion, exclusions, duplicate handling, keys, expected and observed match counts, and unmatched records. Define the numerator, eligible denominator, pooling, zero and missing values, cutoff inclusivity, calculation precision and display rounding as applicable.}}

## Rebuild

<!-- Link the actual entry point and its required helpers or templates. Give a
command that writes to a fresh directory. For a manual-only export, describe the
real steps and the master file. Do not invent a command or claim a strict pass
when the required executable entry is absent. -->

**Working directory and environment.** {{Working directory, actual tool versions and their roles. Identify any environment-specific requirements.}}

**Code.** [{{Builder or reproducible export entry}}]({{relative_code_path}})

```bash
{{Command to generate the delivery in a new temporary output directory.}}
```

**Outputs.** {{List every generated file, including siblings from a shared builder, and identify the files installed for this table.}}

## Verification and submission status

<!-- Keep a short conclusion on each labelled line. For several files or checks,
expand results in a table with the file, sheet or range, evidence, method,
observed result and unresolved impact. Separate earlier reviews from this review.
A technical check does not establish scientific validity or author acceptance. -->

- **Version and date.** {{Identify the exact workbook reviewed and the check date.}}
- **Source addresses.** {{Identify the historical register used to check the URL or path, filename, applicable version and record key. For a recorded address whose original file was not inspected, say so explicitly.}}
- **Original records and calculations.** {{State which original records were inspected, the fields and coverage of the checks, and any remaining limits. Record checks outside the task scope as not performed.}}
- **Submission data access.** {{Record the public link or approved access route checked for reviewers under the target journal's requirements, or say that submission access has yet to be checked.}}
- **Rebuild and visual inspection.** {{Describe what was rebuilt and compared, any isolation limits and the result. Name the application, version, zoom, sheets and regions viewed. Distinguish proofs from direct workbook inspection. Identify any checks not run.}}
- **Project technical review.** {{State the checks passed, failed or pending.}}
- **Journal and submission stage.** {{Record the target, stage, official guideline URL and access date, or state that no journal has been selected. Specify actual upload names, caption location and data-access checks once known.}}
- **Detached submission review.** {{List the documents, attachments and permitted links examined without access to this README. Record what a reviewer could interpret and retrieve, and any remaining restrictions.}}
- **Author confirmation.** {{Record the version and date confirmed by the author, or state that confirmation is pending.}}
