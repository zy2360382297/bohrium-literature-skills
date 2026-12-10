---
name: evidence-preserving-translator
description: Use when scientific papers must be translated into complete bilingual, paragraph-aligned output with locked terminology and source evidence, including titles, abstracts, body sections, captions, formulas, references, or long multi-page papers that require preservation of numbers, units, citations, negation, qualifications, and original locators.
---

# Evidence-Preserving Translator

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
  --profile translation \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

Translate only from the actual source. Optimize for terminology consistency,
complete coverage, and paragraph-level auditability rather than fluent rewriting.

## Contract-safe baseline (required first)

Create `/app/output/result.json` before translating:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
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

## Protected-content checks

Apply these checks to every translated segment:

| Check | Must remain unchanged |
|---|---|
| numbers and units | digits, decimals, `+/-`, `>=`, `%`, orders of magnitude, units |
| formulas | variables, operators, formula labels, equation numbers |
| citations | `[1]`, author-year, `\cite{}`, superscript markers and positions |
| figure/table refs | each `Fig. 3`, `Table 2`, `Eq. (4)` and its target |
| negation | `not`, `cannot`, `not necessarily`, Chinese negation equivalents, and their scope |
| conditions/quantifiers | `if`, `unless`, `only when`, `all`, `some`, `most` |
| causal relation | preserve causation vs correlation vs concession |
| hedging | never promote `may/suggest/indicate` into `prove/confirm` |

Use this qualifier ladder:

`unclear` < `may/might/could` < `suggest/indicate` < `show/demonstrate` <
`confirm/prove`. Preserve qualifiers such as `preliminary`, `in vitro`, and
`under these conditions`; they are part of the result.

Each bilingual row should contain a `verification` object with
`numbers`, `units`, `citations`, `figrefs`, `negation`, `qualifiers`, and
`referents`, each set to `ok` or `warn`. A warning requires a concrete
`needs_human_review` item; it must not be silently ignored.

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
- Compare source and target segment counts; no segment may be merged, split, or
  reordered unless the source layout proves a cross-page continuation.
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

## Completion thresholds

- `success`: every requested segment translated, every protected-token check
  passes, and every glossary term is consistently rendered.
- `partial`: useful translation exists, but unreadable segments, unresolved
  glossary conflicts, or residual checks are named by `paragraph_id`.
- `unable`: the source text cannot be recovered.
- `failed`: no useful translation exists.

Do not claim success from fluent output alone. Fluency without source alignment
and protected-token fidelity is a rewrite, not a verified translation.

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
{"paragraph_id":"p0003-b0012","page":3,"source_text":"The rate increased by 12%.","translation":"\u901f\u7387\u63d0\u9ad8\u4e86 12%\u3002","checks":{"numbers":true,"units":true}}
```

This is a format example, not a formal case answer.

## Post-processing audit

After completing semantic translation, run `case_finalizer.py --profile
translation --skip-extract --preserve-status`. This additive pass fills only
missing contract fields and artifacts without replacing translated rows or an
Agent-confirmed status. Then run the translation validator.

Run the two deterministic gates from the Skill directory:

```bash
python3 scripts/audit_translation.py --result /app/output/result.json --report /app/output/translation-audit.json --write-result
python3 scripts/validate_result.py --case /input/case.json --result /app/output/result.json --skill-root . --profile translation --report /app/output/validation.json
```

Fix every hard token, glossary, locator, omission, or untranslated-row error
before claiming success. Preserve `review_queue.jsonl` for warnings that need
human review.
