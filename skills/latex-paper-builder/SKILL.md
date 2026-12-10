---
name: latex-paper-builder
description: Use when source materials must become an editable LaTeX manuscript that is compiled, debugged, and verified for references, layout, and reproducibility, including template migration, formulas, tables, citations, BibTeX, multi-pass builds, log diagnosis, PDF previews, or delivery of compilable source.
---

# LaTeX Paper Builder

## Completion protocol (mandatory)

The one-command bootstrap is a safety checkpoint, not the finished answer.
After it succeeds, continue the task-specific workflow below and inspect
`result.json`, `quality.quality_gate`, `contract_completeness`, the source
evidence, and the domain-specific artifacts. Fix every value in
`quality.missing` before declaring the run complete. Never copy source text into
a translation field, invent a missing fact, or upgrade `status` manually; the
bundled finalizer computes the state from evidence and semantic gates. A genuine
partial result is acceptable, but it must name the exact missing section,
parameter, source, page, block, build, or verification step. If a requested
editable binary artifact is produced, retain a real rendered PDF/PNG preview.

## One-command bootstrap (recommended)

Run the deterministic bootstrap first. It preserves the live output contract,
attempts evidence extraction, finalizes truthful artifacts, and always leaves a
readable `result.json` even if an optional backend fails. Do not stop after the
baseline: refine it from the actual source evidence.

```bash
python3 /skills/weekly-skill/scripts/run_case.py \
  --profile latex \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

Deliver compilable source, not a static facsimile. Preserve the template and
record the build environment.

## Contract-safe baseline (required first)

Create a valid partial result before editing the manuscript:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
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
   `xelatex`/`lualatex`/`pdflatex` with `bibtex`/`biber`, then Tectonic via a
   `tectonic` command or an absolute `TECTONIC` executable. Record each command
   and exit code; Tectonic uses `--keep-logs --reruns 2`.
6. Diagnose the first root error using the `.log`; fix and rebuild. Do not hide
   overflow with font scaling or clipping.
7. Render the first PDF page and up to eight pages to PNG when a renderer is
   available. Retain `preview_files`, page count, image hashes, and the actual
   build log; never substitute a source screenshot for a PDF render.
8. Verify that the `.tex`, `.bib`, assets, compiled PDF, build log, and source map
   are present and internally consistent.

## Build and diagnosis gates

1. Discover the actual main `.tex`; if several projects/mains exist, follow the
   task or record the ambiguity instead of choosing by filename alone.
2. Snapshot the original project in `/app/work`; never overwrite the supplied
   template in place.
3. Record a baseline build when possible: command, engine version, package
   versions, log path, exit code, and first root error.
4. For each repair round, address one root cause, record file/line and
   before/after anchors, then rebuild. Stop after three unsuccessful rounds
   using the same strategy.
5. Keep bibliography mode consistent: BibTeX/natbib versus Biber/biblatex.
   Perform the required passes until citations and cross-references stabilize.
6. Build the final PDF from the exact source delivered under `/app/output`, not
   from a different working copy.
7. Run a second clean build in an empty build directory when practical and
   record whether the resulting PDF hash is identical. A different hash must be
   investigated and disclosed. Also compare normalized extracted text so
   metadata-only hash drift is not confused with changed scientific content.
8. Inspect the rendered affected pages for clipping, overlap, missing fonts,
   table overflow, and equation errors. Never claim visual success without
   opening a real render.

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
- `preview_hashes`
- `build_log`
- `build_diagnostics`
- `clean_rebuild`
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
- `success` additionally requires all required files present, citations and
  references resolved, template fields preserved, requested equations/tables
  retained, and no unresolved first root error.
- Do not use `\resizebox`, global font shrinking, clipping, or a screenshot to
  hide layout failures when a semantic table/equation repair is required.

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
