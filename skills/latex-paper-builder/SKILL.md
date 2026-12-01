---
name: latex-paper-builder
description: Use when scientific material must be delivered as editable, compilable LaTeX, especially for template migration, equations, tables, bibliographies, multi-pass builds, log diagnosis, rendering verification, or reproducible source and PDF delivery.
---

# LaTeX Paper Builder

Deliver compilable source, not a static facsimile. Preserve the template and
record the build environment.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, manuscript sources, template,
   bibliography, and resource declarations. Identify the required engine and
   output files.
2. Extract supplied PDF/text evidence:

   ```bash
   python3 "$SKILL_ROOT/scripts/pdf_evidence.py" \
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

## Exception handling

- Missing LaTeX engine: preserve source and attempt another declared engine; if
  none exists, return `failed` with the missing executable named.
- Missing package or font: quote the first package/font error from the log and
  leave an explicit installation or fallback instruction.
- Missing template asset: stop adapting the body until the required asset or a
  documented safe substitute is available.
- Unresolved citation/reference: retain the source marker, report the undefined
  key, and do not insert a fabricated bibliography entry.
- Compilation timeout or overfull box: keep the generated source, return a
  partial result, and identify the file, line, and root error from the log.

## Example (illustrative only)

```bash
latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex
```

Illustrative record:

```json
{"command":"latexmk -pdf ...","exit_code":0,"pdf":"/app/output/main.pdf","render":"/app/output/preview/page-001.png"}
```

This example does not claim a formal case was compiled.
