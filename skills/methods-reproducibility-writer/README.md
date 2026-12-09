# Methods Reproducibility Writer

After completing the substantive work, run the additive post-processing pass:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile methods --skip-extract --preserve-status --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The additive post-processing pass inventories supplied configs, logs, and commands and writes
`methods.md`, `hyperparameters.json`, and `config-check.json`. Secrets are
excluded. Missing parameters remain explicit. Version: 2.0.
