---
name: evidence-preserving-translator
description: Use when scientific papers must be translated into complete bilingual, paragraph-aligned output with locked terminology and source evidence, including titles, abstracts, body sections, captions, formulas, references, or long multi-page papers that require preservation of numbers, units, citations, negation, qualifications, and original locators.
---

# Evidence-Preserving Translator

Translate only from the actual source. Optimize for terminology consistency,
complete coverage, and paragraph-level auditability rather than fluent rewriting.

## Contract-safe baseline (required first)

Create `/app/output/result.json` before translating:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile translation --skip-extract --preserve-status \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

This preserves every live `output_contract` key and leaves a valid partial
result if a later extraction or model call fails. Extend the baseline; never
replace its contract with the illustrative keys below.

## Workflow

1. Read `/input/case.json` and `/input/task.md`. Determine the source language,
   target language, requested section range, glossary requirements, and every
   `output_contract` field.
2. Extract evidence with the bundled parser:

   ```bash
   python3 "/skills/weekly-skill/scripts/pdf_evidence.py" \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Confirm source order from `pages.jsonl` and `blocks.jsonl`. Do not translate
   repeated headers/footers as body text. Treat captions, footnotes, table cells,
   and formulas as distinct units.
   If extraction produced no usable text, inspect the material paths and inline
   source fields in `case.json`, then record the fallback method. Never translate
   from a filename or topic label.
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

## Translation checks

Before completion:

- Every source paragraph accepted by the task appears exactly once.
- The same concept uses the same target term, or a documented exception exists.
- Negation, modality, causality, comparison, and scope remain unchanged.
- Digits, units, citation markers, and equation numbers match their sources.
- No sentence is translated from a bare topic label or prior knowledge.
- Bilingual rows retain source locators and a short source quote.
- Complete translations before optional style polishing. Do not spend more than
  two passes on a paragraph, and finalize at the 900-second boundary with a
  complete coverage manifest and explicit omissions.
- Treat 60 model requests as the hard operating limit. At that point stop
  opening new sections, finalize translated paragraphs, and list deferred
  paragraph ids with `status_reason: budget_exhausted`.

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
python3 scripts/pdf_evidence.py --case case.json --task task.md --out /app/work/evidence
python3 scripts/validate_result.py --case case.json --result /app/output/result.json --skill-root .
```

Illustrative bilingual row:

```json
{"paragraph_id":"p0003-b0012","page":3,"source_text":"The rate increased by 12%.","translation":"速率提高了 12%。","checks":{"numbers":true,"units":true}}
```

This is a format example, not a formal case answer.

## Post-processing audit

After completing semantic translation, run `case_finalizer.py --profile
translation --skip-extract --preserve-status`. This additive pass fills only
missing contract fields and artifacts without replacing translated rows or an
Agent-confirmed status. Then run the translation validator.
