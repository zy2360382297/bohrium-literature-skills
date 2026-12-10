---
name: pdf-evidence-parser
description: Use when a scientific PDF, OCR text, or paper corpus must be parsed into page-anchored structure, especially for multi-column reading order, complex tables, section hierarchy, formulas, captions, footnotes, references, or uncertain scanned pages.
---

# PDF Evidence Parser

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
  --profile parsing \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

## Contract-safe baseline (required first)

Before extracting the full document, create a valid partial result so an
optional parser failure cannot erase the run:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

This creates every live `output_contract` key plus a valid `case_id` and keeps
`status: partial`. Do not replace the contract, and do not stop merely because
the partial baseline is incomplete. Refine it from actual evidence, then run
the additive finalizer after extraction:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile parsing --skip-extract --preserve-status \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

See
[references/finalizer-workflow.md](references/finalizer-workflow.md).

Turn the actual PDF into a traceable evidence layer before answering. Optimize
for complete text, correct reading order, explicit structure, and honest gaps.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, and
   `/input/environment/resources.yaml` when present. Record the requested
   output fields and their expected types, language, page limits, and source
   files. The live contract, not the illustrative JSON below, decides the final
   top-level keys.
2. Run the bundled extractor from the Harbor contract's fixed install path:

   ```bash
   python3 /skills/weekly-skill/scripts/pdf_evidence.py \
     --case /input/case.json \
     --task /input/task.md \
     --out /app/work/evidence
   ```

   If the extractor is unavailable or exits non-zero, continue by reading the
   actual material paths from `case.json`; record the extractor failure in
   `uncertainty`. Never stop with an absent `result.json`.

3. Inspect `evidence/document.json`, `blocks.jsonl`, `pages.jsonl`,
   `tables.json`, `figures.json`, `formulas.json`, and `sections.json`.
   Use the clean page files under `evidence/pages/` for quotation.
4. If a page is scanned and has no useful text layer, retry that run with
   `--ocr always` when Tesseract is declared by the runtime. If OCR is absent,
   mark the page unreadable; never reconstruct it from memory.
5. Build the parsing result from the exported evidence. Preserve text verbatim,
   using the original page and block locator. Distinguish body text from
   repeated headers/footers, footnotes, captions, references, formulas, tables,
   and image regions.
6. For two-column pages, trust the extractor's column-aware sequence, then
   inspect doubtful blocks. Merge a paragraph across pages only when the source
   text visibly continues; cite both pages and blocks.
7. Save a useful partial result early. Continue improving only from actual input
   evidence.

## Parser quality gates

Write `/app/output/parse-summary.json` after extraction and update it after any
repair. It must report actual values, not estimates:

```json
{
  "backend": "actual reader/OCR backend",
  "pages_total": 0,
  "pages_with_text": 0,
  "coverage": 0.0,
  "blocks": 0,
  "sections": 0,
  "tables": 0,
  "formulas": 0,
  "unreadable_pages": [],
  "encoding_warnings": [],
  "reading_order_review_pages": []
}
```

Use these checks:

1. `coverage = pages_with_text / pages_total`; any page with no useful text is
   listed with the OCR attempt/result.
2. Search `(cid:NN)`, U+FFFD, private-use glyphs, broken symbols, and missing
   Greek/sub-superscript characters. Preserve what exists and flag the rest.
3. Inspect doubtful two-column pages using the page preview or block
   coordinates. A line crossing both columns is evidence of wrong reading order.
4. Check tables cell-by-cell before quoting numbers. Keep row/column identities
   and merged-cell spans; raw rows remain available if reconstruction is
   uncertain.
5. Check formula symbols and equation numbers against the rendered page. A
   linearized formula that cannot be verified is uncertainty, not a guessed
   equation.

## Evidence-only answering

For each requested question, search `blocks.jsonl`, `sections.json`,
`tables.json`, and `formulas.json`. Copy the shortest exact source sentence,
then cite `source_id`, physical `page`, and `block_id` or bbox. Look again in
table cells and captions before concluding that a value is absent. If it remains
absent, return `null` or an explicit "not reported" statement and add a precise
uncertainty entry. Never infer a number from neighboring prose, a chart shape,
or domain knowledge.

## Required result

Write `/app/output/result.json` and preserve every original
`output_contract` field. A robust default shape is:

```json
{
  "case_id": "actual case id",
  "status": "success|partial|unable|failed",
  "document_metadata": {},
  "pages": [],
  "sections": [],
  "blocks": [],
  "tables": [],
  "figures": [],
  "formulas": [],
  "footnotes": [],
  "references": [],
  "headers_footers": [],
  "sources": [],
  "uncertainty": [],
  "change_records": []
}
```

Also write `document.md` or the task-requested structured format when useful.
Every non-trivial item must carry `source_id`, `page`, `block_id` or bbox, and a
short verbatim quote. For XML/JATS inputs, use `paragraph_id` rather than
inventing a PDF page.

Read [references/evidence-contract.md](references/evidence-contract.md) before
choosing the final fields or locator format.

## Completion contract

- Start `/app/output/result.json` from
  `/app/work/evidence/result-skeleton.json`; preserve every live-contract field.
- Respect the 64-request, 900-second, 16K-response budget. Write a compact
  partial result early; keep bulk text in sidecar files and keep each response
  bounded to the requested scope.
- An unreadable source or missing tool produces an honest `partial`, `unable`,
  or `failed` result, not a guessed answer or a stopped run.
- Do not use `success` while a requested page is unreadable, requested questions
  remain unanswered, or table/formula structure has unresolved failures. State
  the exact page/block in `status_reason`.
- Use `partial` when usable structure and answers exist with named gaps;
  `unable` when the source cannot support the requested result; `failed` only
  when no useful artifact exists.
- Run the validator with the live case and result paths, then resolve every
  reported error:

  ```bash
  python3 /skills/weekly-skill/scripts/validate_result.py \
    --case /input/case.json \
    --result /app/output/result.json \
    --skill-root /skills/weekly-skill \
    --profile parsing \
    --report /app/output/validation.json
  ```

## Exception handling

- Encrypted PDF: report `failed` or `partial`, name `encrypted_pdf_requires_password`,
  and stop without guessing.
- No text layer: attempt declared OCR, retain the rendered page image, and mark
  OCR confidence/limits.
- Missing or corrupt font mapping: preserve the Unicode that is available and
  list suspect characters or blocks for manual checking.
- Table ambiguity or merged cells: preserve cell coordinates and raw rows; flag
  uncertain row/column ownership instead of flattening it silently.
- Page numbering conflict: record both the physical PDF page and visible printed
  page number; never replace one with the other.

## Repair order

1. Retry the failed page with OCR only when the runtime declares OCR.
2. Re-run a doubtful page alone and inspect block coordinates before accepting
   a different reading order.
3. If a table has no ruling lines, preserve the raw text rows and mark cell
   ownership uncertain rather than silently flattening it.
4. If a missing backend prevents extraction, use another declared text tool or
   emit an honest partial result with the exact error.

## Example (illustrative only)

Input: `{"case_id":"demo","output_contract":{"sections":"array","tables":"array"}}`.

Call:

```bash
python3 /skills/weekly-skill/scripts/pdf_evidence.py --case /input/case.json --task /input/task.md --out /app/work/evidence
python3 /skills/weekly-skill/scripts/validate_result.py --case /input/case.json --result /app/output/result.json --skill-root /skills/weekly-skill --profile parsing
```

- Finish with every requested page/section in scope represented exactly once,
  page-anchored blocks for substantive text, separate table/figure/formula
  records, and explicit unreadable-page ranges.
- Allow at most two repair passes per artifact or optional OCR/render call. If a
  pass yields no new evidence, stop and finalize honestly instead of exhausting
  the 900-second budget.

An illustrative output row is:

```json
{"section":"Methods","source_id":"src-01","page":3,"block_id":"p0003-b0012","quote":"Samples were heated at 353 K for 2 h."}
```

This example is not a formal case result.
