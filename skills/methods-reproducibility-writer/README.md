# Methods Reproducibility Writer

Create the contract skeleton before extracting facts:

```bash
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

After completing the substantive work, run the additive post-processing pass:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile methods --skip-extract --preserve-status --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The additive post-processing pass inventories supplied configs, logs, and commands and writes
`methods.md`, `hyperparameters.json`, and `config-check.json`. Secrets are
excluded. Missing parameters remain explicit. Version: 2.0.

## One-command runtime

```bash
python3 /skills/weekly-skill/scripts/run_case.py \
  --profile methods \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The bootstrap preserves the live `output_contract`, writes `result.json` before optional work, runs evidence extraction and additive finalization, and records exact command exits in `run-command-log.json`. A failed optional backend therefore leaves an honest partial artifact instead of an empty output. Runtime declarations are in `environment/resources.yaml`.
