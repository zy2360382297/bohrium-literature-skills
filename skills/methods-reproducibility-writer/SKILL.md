---
name: methods-reproducibility-writer
description: Use when writing methods or experiments from papers, protocols, logs, configs, code, or run records, especially when parameters, datasets, baselines, seeds, environments, commands, limitations, missing details, and source provenance must be reproducible.
---

# Methods Reproducibility Writer

## Deterministic baseline (run first)

Run `scripts/case_finalizer.py --profile methods` with the live case paths. It
inventories configs, logs, and commands, then writes `methods.md`,
`hyperparameters.json`, and `config-check.json`. Replace placeholders only with
source-backed facts. See
[references/finalizer-workflow.md](references/finalizer-workflow.md).

Write an exact, executable account of what was done. Capture absence as a fact.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, manuscript, configs, logs, code, and
   supplied data manifests. Identify each output contract field.
2. Extract textual/PDF evidence:

   ```bash
   python3 /skills/weekly-skill/scripts/pdf_evidence.py \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Inventory deterministic method facts from the actual configs, logs, and code:

   ```bash
   python3 /skills/weekly-skill/scripts/inventory_methods.py \
     --case /input/case.json --out /app/work/methods-inventory.json
   ```

   Then inspect the cited lines. The inventory skips sensitive keys and never
   treats a guessed value as reported. For every retained value record name,
   value, unit, affects, source path, and exact locator.
4. Separate data preparation, training/experiment execution, validation, testing,
   baselines, metrics, and statistical treatment.
5. Reconstruct ordered executable steps. Give each step inputs, operation,
   output, and decisions. Include software versions, hardware, environment,
   seeds, commands, and repetitions only when present.
6. Compare baselines under matched budgets and conditions. Preserve unavailable
   or unreported fields in a missing-information checklist.
7. Attach limitations to concrete failure scenarios and ranges.

## Outputs

Write `/app/output/result.json` with all live-contract fields and:

- `methods_text`
- `experiments_text`
- `steps`
- `parameter_table`
- `dataset_split`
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

Read [references/evidence-contract.md](references/evidence-contract.md) before
finalizing source locators.

## Completion contract

- Start `/app/output/result.json` from the extractor's
  `result-skeleton.json` and preserve every live-contract field.
- Respect the 64-request, 900-second, 16K-response budget. Use the persisted
  parameter inventory and write method sections in bounded passes.
- Deliver the requested methods/experiments prose together with the complete
  parameter and reproducibility records supported by the case.
- Run the validator with the live case and result paths, then resolve every
  reported error:

  ```bash
  python3 /skills/weekly-skill/scripts/validate_result.py \
    --case /input/case.json \
    --result /app/output/result.json \
    --skill-root /skills/weekly-skill \
    --profile methods \
    --report /app/output/validation.json
  ```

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
