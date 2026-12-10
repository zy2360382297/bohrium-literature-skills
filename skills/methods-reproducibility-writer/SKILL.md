---
name: methods-reproducibility-writer
description: Use when methods and experiments sections must be drafted from source materials, logs, configurations, or code with parameter provenance and a runnable reproducibility checklist, including protocol reconstruction, parameter tables, dataset splits, baselines, seeds, environments, commands, limitations, and missing-detail audits.
---

# Methods Reproducibility Writer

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
  --profile methods \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

Write an exact, executable account of what was done. Capture absence as a fact.

## Contract-safe baseline (required first)

Create a valid partial methods result before reading every log/config:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

Preserve every live contract key. The baseline is a safety net, not a completed
methods section.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, manuscript, configs, logs, code, and
   supplied data manifests. Identify each output contract field.
2. Extract textual/PDF evidence:

   ```bash
   python3 "/skills/weekly-skill/scripts/pdf_evidence.py" \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Inventory parameters by reading the actual files. For every value record name,
   value, unit, affects, source path, and exact locator.
4. Separate data preparation, training/experiment execution, validation, testing,
   baselines, metrics, and statistical treatment.
5. Reconstruct ordered executable steps. Give each step inputs, operation,
   output, and decisions. Include software versions, hardware, environment,
   seeds, commands, and repetitions only when present.
6. Compare baselines under matched budgets and conditions. Preserve unavailable
   or unreported fields in a missing-information checklist.
7. Attach limitations to concrete failure scenarios and ranges.

## Six required sections

Cover these six elements explicitly, unless the live task says otherwise:

1. `method_steps`: ordered operations with input, action, output, decision
   conditions, preprocessing, checkpoints, and stopping rules.
2. `experimental_setup`: train/validation/test separation, hardware, software
   versions, seeds, repetitions, and environment.
3. `parameters`: name, value, unit, affected object, and exact source locator.
4. `datasets`: name, version, size, preprocessing, split method/ratio/seed, and
   role of each subset.
5. `comparisons`: baseline identity/version, matched and unmatched budgets,
   metrics, and statistical treatment.
6. `reproducibility_limitations`: code/data access, exact commands, environment,
   and concrete failure scenarios or applicability boundaries.

Absence is a factual result: write "not reported in supplied material" and add
the item to `missing_information` or `human_confirm`.

## Fact and number verification

Each parameter, seed, command, version, hardware item, metric, dataset, split,
baseline, and method claim should have a fact record:

```json
{
  "claim": "what the output states",
  "value": "exact value or descriptor",
  "kind": "parameter|seed|command|version|hardware|metric|dataset|split|method|baseline|other",
  "source": "relative path:line or supplied paragraph locator",
  "source_quote": "verbatim source excerpt"
}
```

Re-check every numeric value used in prose against its declared source. Values
found only in prose but absent from config/log/code are `reported_only`; values
with no source are `needs_confirm`. Preserve conflicting values from different
files rather than averaging or silently choosing one.

Run the finalizer's mechanical numeric gate. `numeric-provenance.json` must list
every checked output path/value and `unsupported_numeric_values`; a non-empty
list blocks `success`. `provenance-coverage.json` reports whether each
parameter, step, baseline, and limitation has a source id, locator, and quote.
Do not clear an unsupported value unless the evidence has actually been fixed.

## Outputs

Write `/app/output/result.json` with all live-contract fields and:

- `methods_text`
- `experiments_text`
- `steps`
- `parameter_table`
- `dataset_split`
- `numeric_provenance`
- `provenance_coverage`
- `baselines`
- `reproducibility_checklist`
- `missing_information`
- `limitations`
- `sources`
- `uncertainty`
- `change_records`
- `status`

Also write `methods.md`, `parameters.jsonl`, and
`reproducibility_checklist.json`.

## Rules

- Do not invent omitted parameters or infer a sample/version from a similar run.
- Keep numbers, units, variable names, and file paths exact.
- Distinguish executable evidence from prose description.
- Record conflicting values and their source locations.
- Do not describe a run as reproducible if required commands, data, or versions
  are absent; return `partial`.
- Mark every parameter `confirmed`, `reported_only`, `inferred`, or `missing`.
  Reconcile prose values against configs and logs; preserve conflicts instead
  of choosing one silently.
- Preserve `source_quote` and a line/page/block locator for prose-only values.
  A label such as "temperature" may be inferred from an explicit phrase such as
  "heated at 353 K", but the status must remain `inferred_from_source`.
- Treat a prose sentence as a candidate step until semantic ordering is checked.
  Emit `method-sequence.json` with executable commands and candidate steps kept
  separate rather than implying that every sentence is an ordered protocol step.
- Before success, cover ordered steps, input/output contracts, dataset splits,
  matched budgets, seeds, commands, environment, metrics, statistics, and a
  concrete missing-information list.
- `success` requires all six sections present, no unverified numeric fact, and
  no contract key silently missing. Material gaps already disclosed through
  `needs_confirm` do not prevent success when the task requested an honest
  reconstruction.

Read [references/evidence-contract.md](references/evidence-contract.md) before
finalizing source locators.

## Exception handling

- Only a paper is available: reconstruct what is reported and list every missing
  reproducibility item.
- Figure-only values: identify the image region and mark digitization uncertainty.
- Multiple conflicting logs: preserve both and flag the discrepancy.

## Example (illustrative only)

```json
{"name":"learning rate","value":"0.001","source":"config.yaml","locator":"optimizer.lr","affects":"training step"}
```

This is not a formal case result.

## Post-processing audit

After drafting the methods chapter and provenance tables, run
`case_finalizer.py --profile methods --skip-extract --preserve-status`. This
fills only absent contract fields/artifacts. Run `inventory_methods.py` and the
validator, then retain the missing-information list.
