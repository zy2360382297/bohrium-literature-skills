---
name: methods-reproducibility-writer
description: Use when methods and experiments sections must be drafted from source materials, logs, configurations, or code with parameter provenance and a runnable reproducibility checklist, including protocol reconstruction, parameter tables, dataset splits, baselines, seeds, environments, commands, limitations, and missing-detail audits.
---

# Methods Reproducibility Writer

Write an exact, executable account of what was done. Capture absence as a fact.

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
