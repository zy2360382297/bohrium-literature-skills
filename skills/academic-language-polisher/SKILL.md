---
name: academic-language-polisher
description: Use when academic prose needs auditable minimal edits while preserving meaning, evidence, qualifications, citations, numbers, and units, including grammar correction, journal-style revision, terminology consistency, translationese reduction, register adjustment, or manuscript proofreading with a complete edit log.
---

# Academic Language Polisher

Improve language without changing the science. Treat every substantive
alteration as a reviewable edit.

## Contract-safe baseline (required first)

Create a valid partial result before revising prose:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile polish --skip-extract --preserve-status \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Preserve every live contract field. The baseline may be partial; do not stop
there, but also never leave the run without a valid `result.json`.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Capture target language, audience,
   document type, style guide, protected terms, and all output fields.
2. Extract the actual manuscript or supporting evidence:

   ```bash
   python3 "/skills/weekly-skill/scripts/pdf_evidence.py" \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Preserve a verbatim source text. Align revisions to paragraph or block ids.
4. Build a protected inventory of numbers, units, symbols, citations, figure and
   table references, negation, modality, quantifiers, and hedging.
5. Make the smallest edit that fixes the diagnosed issue. Do not remove a
   limitation, strengthen a correlation into causation, change a comparison
   direction, or replace terminology without evidence.
6. Record each substantive edit with source text, revised text, edit type,
   rationale, locator, and verification result.
7. Re-read the full revised text for terminology drift and citation consistency.

Before forcing changes, run a no-edit check. If the source already meets the
requested grammar, terminology, and register, keep the text identical and emit
one `no_change` edit-log entry with the reason. Never create edits merely to make
the log non-empty.

## Outputs

Write `/app/output/result.json` with all `output_contract` fields and:

- `revised_text`
- `paragraph_revisions`
- `edit_log`
- `protected_content_checks`
- `terminology`
- `sources`
- `uncertainty`
- `change_records`
- `status`

Also write `revised.md` and `edit_log.jsonl`. Keep the original text unchanged
when a requested edit cannot be made safely.

## Checks

- Every changed content word has a reason.
- All protected tokens match before and after.
- Terminology and abbreviation forms are consistent.
- The register fits the requested venue/genre.
- The revision remains within source evidence.
- Finish all requested paragraphs before optional wording refinement. Use at
  most two rewrites per paragraph and keep the original when evidence or
  intended meaning remains ambiguous.
- Treat 60 model requests as the hard operating limit. Finalize covered
  paragraphs, mark unprocessed locators as `deferred`, and never let polishing
  prevent the contract-complete result from being written.

## Exception handling

- Ambiguous intended meaning: retain the original and flag a requested
  clarification instead of selecting one interpretation.
- Missing style guide: follow the task's examples; otherwise make conservative
  edits and disclose the convention used.
- Source unreadable: return a partial result with exact missing locations.

Read [references/evidence-contract.md](references/evidence-contract.md) for
result and provenance rules.

## Example (illustrative only)

```json
{"source":"The results is significant.","revised":"The result is significant.","type":"grammar","reason":"subject-verb agreement"}
```

This is an interface example, not a formal case result.

## Post-processing audit

After completing the revision and edit ledger, run `case_finalizer.py --profile
polish --skip-extract --preserve-status`. This additive pass preserves the
existing revision and edit log while filling missing fields/artifacts. Run
`audit_polish.py` and the validator.
