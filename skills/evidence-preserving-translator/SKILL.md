---
name: evidence-preserving-translator
description: Use when translating scientific papers or manuscript sections into another language, especially when terminology, paragraph alignment, citations, formulas, numbers, units, negation, qualifications, captions, or source locators must remain verifiable in bilingual output.
---

# Evidence-Preserving Translator

## Deterministic baseline (run first)

Run `scripts/case_finalizer.py --profile translation` with the live case paths.
It writes locator-bearing bilingual rows, protected-token inventories, glossary
candidates, and `bilingual.jsonl`. Rows marked `untranslated` must then be
translated. See
[references/finalizer-workflow.md](references/finalizer-workflow.md).

Translate only from the actual source. Optimize for terminology consistency,
complete coverage, and paragraph-level auditability rather than fluent rewriting.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Determine the source language,
   target language, requested section range, glossary requirements, and every
   `output_contract` field.
2. Extract evidence with the bundled parser:

   ```bash
   python3 /skills/weekly-skill/scripts/pdf_evidence.py \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Confirm source order from `pages.jsonl` and `blocks.jsonl`. Do not translate
   repeated headers/footers as body text. Treat captions, footnotes, table cells,
   and formulas as distinct units.
4. Build a glossary from terms supported by the source. Record source term,
   target term, source locations, and rationale. Reuse each target term in every
   occurrence unless a documented domain distinction requires a variant.
5. Translate in short semantic units. Carry only the immediately preceding
   context and locked glossary entries. Merge across pages only when the text
   visibly continues, preserving both locators.
6. Protect numbers, units, symbols, equations, citation markers, figure/table
   labels, and proper nouns. Mark an untranslatable or uncertain segment instead
   of smoothing it into an unsupported statement.
7. Run a mechanical check comparing source and translation for digits, units,
   bracketed citations, equation identifiers, and glossary terms.

## Outputs

Write `/app/output/result.json` with all live-contract fields plus:

- `translations`: paragraph objects containing `paragraph_id`, `source_id`,
  `page`, `block_id`, `source_text`, `translation`, `glossary`, and `checks`.
- `glossary`: stable source-target entries with evidence.
- `quality_checks`: preserved-number/unit/citation checks and omissions.
- `sources`, `uncertainty`, `change_records`, and an honest `status`.

Also create `bilingual.jsonl`, `glossary.csv`, and `translation.md` unless the
task defines different filenames. Use one JSON object per translated paragraph.

Read [references/evidence-contract.md](references/evidence-contract.md) for
locators and partial-result rules.

## Completion contract

- Start `/app/output/result.json` from the extractor's
  `result-skeleton.json` and preserve every live-contract field.
- Respect the 64-request, 900-second, 16K-response budget. Write a compact
  partial result early; split translation work into semantic batches and do not
  repeat unrelated source text.
- Produce the complete requested translation; do not substitute a sample,
  summary, or writing advice.
- Run the validator with the live case and result paths, then resolve every
  reported error:

  ```bash
  python3 /skills/weekly-skill/scripts/validate_result.py \
    --case /input/case.json \
    --result /app/output/result.json \
    --skill-root /skills/weekly-skill \
    --profile translation \
    --report /app/output/validation.json
  ```

## Translation checks

Before completion:

- Every source paragraph accepted by the task appears exactly once.
- The same concept uses the same target term, or a documented exception exists.
- Negation, modality, causality, comparison, and scope remain unchanged.
- Digits, units, citation markers, and equation numbers match their sources.
- No sentence is translated from a bare topic label or prior knowledge.
- Bilingual rows retain source locators and a short source quote.

## Exception handling

- Text layer absent: use declared OCR, retain OCR provenance, and mark uncertain
  characters.
- Long document: translate by section and save progress; never restart from
  generated summaries.
- Conflicting term translations: keep both candidates and flag the decision.
- Missing target-language instruction: inspect the task; if still absent, use
  Simplified Chinese only when the task language implies it, otherwise ask for
  direction in the output rather than guessing silently.

## Example (illustrative only)

Input contract: `{"paragraphs":"array","glossary":"array"}`.

```bash
python3 /skills/weekly-skill/scripts/pdf_evidence.py --case /input/case.json --task /input/task.md --out /app/work/evidence
python3 /skills/weekly-skill/scripts/validate_result.py --case /input/case.json --result /app/output/result.json --skill-root /skills/weekly-skill --profile translation
```

Illustrative bilingual row:

```json
{"paragraph_id":"p0003-b0012","page":3,"source_text":"The rate increased by 12%.","translation":"速率提高了 12%。","checks":{"numbers":true,"units":true}}
```

This is a format example, not a formal case answer.
