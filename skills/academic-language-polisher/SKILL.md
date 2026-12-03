---
name: academic-language-polisher
description: Use when academic prose needs grammar, register, terminology, translationese, or journal-style polishing, especially when the revision must preserve meaning, qualifications, numbers, units, citations, figure references, and a complete auditable edit ledger.
---

# Academic Language Polisher

## Deterministic baseline (run first)

Run `scripts/case_finalizer.py --profile polish` with the live case paths. It
writes a conservative `revised.md`, a complete result skeleton, protected-token
counts, and an explicit edit log. Replace no-change baselines only with
evidence-safe edits. See
[references/finalizer-workflow.md](references/finalizer-workflow.md).

Improve language without changing the science. Treat every substantive
alteration as a reviewable edit.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Capture target language, audience,
   document type, style guide, protected terms, and all output fields.
2. Extract the actual manuscript or supporting evidence:

   ```bash
   python3 /skills/weekly-skill/scripts/pdf_evidence.py \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Preserve a verbatim source text. Align revisions to paragraph or block ids.
4. Build a protected inventory of numbers, units, symbols, citations, figure and
   table references, negation, modality, quantifiers, and hedging. Apply the
   minimum-edit order and genre defaults in
   [references/style-profiles.md](references/style-profiles.md).
5. Make the smallest edit that fixes the diagnosed issue. Do not remove a
   limitation, strengthen a correlation into causation, change a comparison
   direction, or replace terminology without evidence.
6. Record each substantive edit with source text, revised text, edit type,
   rationale, locator, and verification result.
7. Re-read the full revised text for terminology drift and citation consistency.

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

## Exception handling

- Ambiguous intended meaning: retain the original and flag a requested
  clarification instead of selecting one interpretation.
- Missing style guide: follow the task's examples; otherwise make conservative
  edits and disclose the convention used.
- Source unreadable: return a partial result with exact missing locations.

## Meaning-preservation audit

After writing the revised text and edit ledger, run:

```bash
python3 /skills/weekly-skill/scripts/audit_polish.py \
  --source /app/work/source.txt \
  --result /app/output/result.json \
  --glossary /app/work/glossary.json \
  --out /app/output/polish-audit.json
```

Resolve every protected-content error before the general validator. A removal
or addition in the number, citation, reference, or negation multisets requires a
restored token or a documented task-authorized change. Review claim-strength and
glossary warnings explicitly; do not treat `associated` and `causes`, or
`may` and `will`, as interchangeable.

Read [references/evidence-contract.md](references/evidence-contract.md) for
result and provenance rules.

## Completion contract

- Start `/app/output/result.json` from the extractor's
  `result-skeleton.json` and preserve every live-contract field.
- Respect the 64-request, 900-second, 16K-response budget. Save bounded
  paragraph batches and a compact edit ledger instead of reprocessing the whole
  manuscript in every response.
- Deliver the complete revised manuscript plus a sentence-level edit ledger.
- Run the validator with the live case and result paths, then resolve every
  reported error:

  ```bash
  python3 /skills/weekly-skill/scripts/validate_result.py \
    --case /input/case.json \
    --result /app/output/result.json \
    --skill-root /skills/weekly-skill \
    --profile polish \
    --report /app/output/validation.json
  ```

## Example (illustrative only)

```json
{"source":"The results is significant.","revised":"The result is significant.","type":"grammar","reason":"subject-verb agreement"}
```

This is an interface example, not a formal case result.
