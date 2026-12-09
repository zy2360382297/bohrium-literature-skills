---
name: latex-paper-builder
description: Use when source materials must become an editable LaTeX manuscript that is compiled, debugged, and verified for references, layout, and reproducibility, including template migration, formulas, tables, citations, BibTeX, multi-pass builds, log diagnosis, PDF previews, or delivery of compilable source.
---

# LaTeX Paper Builder

Deliver compilable source, not a static facsimile. Preserve the template and
record the build environment.

## Contract-safe baseline (required first)

Create a valid partial result before editing the manuscript:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile latex --skip-extract --preserve-status \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Preserve every live contract key and the partial status until a real build and
all requested source/evidence products exist.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, manuscript sources, template,
   bibliography, and resource declarations. Identify the required engine and
   output files.
2. Extract supplied PDF/text evidence:

   ```bash
   python3 "/skills/weekly-skill/scripts/pdf_evidence.py" \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Copy the provided template into `/app/output/latex` or the task-required
   location. Preserve its class, bibliography style, fonts, and required fields.
4. Adapt content with source-linked edits. Protect equations, numbers, units,
   citations, labels, and figure/table mappings.
5. Compile using the declared engine. When absent, try `latexmk -pdf`, then
   `pdflatex` plus `bibtex`/`biber` plus two more LaTeX passes. Record each
   command and exit code.
6. Diagnose the first root error using the `.log`; fix and rebuild. Do not hide
   overflow with font scaling or clipping.
7. Render at least the first PDF page to PNG when a renderer is available.
8. Verify that the `.tex`, `.bib`, assets, compiled PDF, build log, and source map
   are present and internally consistent.

## Outputs

Write `/app/output/result.json` with all original contract fields and:

- `source_files`
- `compiled_pdf`
- `build_commands`
- `tex_version`
- `package_versions`
- `warnings`
- `citation_checks`
- `source_map`
- `preview_files`
- `uncertainty`
- `change_records`
- `status`

Place editable sources under `/app/output/latex/`; place the PDF and real preview
under `/app/output/`. If compilation fails, retain source and logs, set
`status: partial` or `failed`, and explain the exact first error.

Read [references/evidence-contract.md](references/evidence-contract.md) for
source and partial-result rules.

## Safety and quality

- Never claim compilation success without an actual zero exit code and PDF.
- Never fabricate package versions; read them from the environment.
- Keep a source-to-claim map for substantive rewritten content.
- Check undefined references/citations and overfull boxes.
- Do not overwrite a user template without preserving a copy in the work area.
- Try at most three bounded compile-fix cycles. Record every command, timeout,
  exit code, first root error, log path, package/version probe, undefined
  citation/reference, and overfull-box count that affects delivery.
- Success requires an actual zero compiler exit code, a current readable PDF,
  editable source linked from `result.json`, and a real preview rendered from
  that PDF. If the engine or renderer is absent, retain source and logs and use
  an honest `partial` or `failed` result.

## Example (illustrative only)

```bash
latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex
```

Illustrative record:

```json
{"command":"latexmk -pdf ...","exit_code":0,"pdf":"/app/output/main.pdf","render":"/app/output/preview/page-001.png"}
```

This example does not claim a formal case was compiled.

## Post-processing audit

After producing source and a real PDF, run `case_finalizer.py --profile latex
--skip-extract --preserve-status`. This fills only missing build-manifest fields
and artifacts without replacing existing source, build records, or status. Run
the validator afterward.
