---
name: academic-language-polisher
description: Use when academic prose needs auditable minimal edits while preserving meaning, evidence, qualifications, citations, numbers, and units, including grammar correction, journal-style revision, terminology consistency, translationese reduction, register adjustment, or manuscript proofreading with a complete edit log.
---

# Academic Language Polisher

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
  --profile polish \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

Improve language without changing the science. Treat every substantive
alteration as a reviewable edit.

## Contract-safe baseline (required first)

Create a valid partial result before revising prose:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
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

## Edit taxonomy

Use one of these concrete types for each substantive edit:

`grammar`, `syntax`, `collocation`, `punctuation`, `wording`, `terminology`,
`register`, `split`, `connector`, `translation`, or `format`.

Each edit record must contain `original`, `revised`, `type`, `reason`,
`location`, and `risk`. The reason must identify the actual problem; generic
"optimized expression" or "improved fluency" is not a valid reason.

## Conservation rules

Never change any of the following unless the task explicitly requests it:

- numbers, units, significant digits, symbols, percentages, orders of magnitude
- citation numbers, figure/table references, equation labels
- negation scope, conditions, quantifiers, comparison direction
- causal versus correlational meaning
- hedging strength

Qualifier ladder:

`unclear` < `may/might/could` < `suggest/indicate` < `show/demonstrate` <
`confirm/prove`.

Preserve scope words such as `preliminary`, `in vitro`, `under these
conditions`, `some`, `most`, and `only when`.

## Register checks

| Target genre | Preserve | Reject |
|---|---|---|
| journal paper | concise objective claims and calibrated hedging | promotional or absolute language |
| thesis | coherent chapter-level terminology | colloquial repetition or term drift |
| grant proposal | concrete feasibility and bounded impact | unsupported promises |
| reviewer response | direct point-by-point professionalism | defensive or emotional wording |
| abstract | background/method/result/conclusion/significance | connector-heavy or translationese prose |

For Chinese-to-English or English-to-Chinese work, back-translate high-risk
sentences containing negation, quantities, conditions, or causal claims.

## Outputs

Write `/app/output/result.json` with all `output_contract` fields and:

- `revised_text`
- `polished_text` (contract-compatible synonym; keep both equal when present)
- `paragraph_revisions`
- `edit_log`
- `edits` (contract-compatible synonym; keep both equal when present)
- `hedge_changes`
- `protected_content_checks`
- `terminology`
- `sources`
- `uncertainty`
- `change_records`
- `status`

Also write `revised.md`, `polished.md`, `edit_log.jsonl`, and `terminology.md`.
Keep the original text unchanged when a requested edit cannot be made safely.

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
- `success` requires all requested paragraphs covered and all protected-token
  checks passing. Otherwise use `partial` and name every unresolved locator and
  reason.

## Exception handling

- Ambiguous intended meaning: retain the original and flag a requested
  clarification instead of selecting one interpretation.
- Missing style guide: follow the task's examples; otherwise make conservative
  edits and disclose the convention used.
- Source unreadable: return a partial result with exact missing locations.

Read [references/evidence-contract.md](references/evidence-contract.md) for
result and provenance rules.

## Optional Vale audit

When Vale is available, run it as an advisory language check after the
meaning-preserving audit:

```bash
python3 scripts/audit_polish.py \
  --source /app/work/source.md \
  --revised /app/output/polished.md \
  --result /app/output/result.json \
  --out /app/output/polish-audit.json \
  --vale "${VALE:-vale}"
```

Set `VALE` to an installed executable when it is not on `PATH`. Preserve the
`external_lints.vale` section in the audit. Vale findings are advisory: never
accept a suggestion that changes a protected number, citation, negation,
qualifier, or scientific claim without source review. If Vale is unavailable or
returns invalid JSON, record the exact reason and continue with the internal
protected-content audit.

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
