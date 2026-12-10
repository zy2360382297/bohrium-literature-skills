# LaTeX Paper Builder

Create the contract skeleton before editing the manuscript:

```bash
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

After completing the substantive work, run the additive post-processing pass:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile latex --skip-extract --preserve-status --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The additive post-processing pass copies editable source assets, creates a compilable main file when
needed, runs the available TeX engine, and writes `latex/`,
`latex-manifest.json`, `compile-status.json`, and a real PDF/preview when
successful. Missing engines/packages remain explicit failures. Version: 2.0.

## One-command runtime

```bash
python3 /skills/weekly-skill/scripts/run_case.py \
  --profile latex \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The bootstrap preserves the live `output_contract`, writes `result.json` before optional work, runs evidence extraction and additive finalization, and records exact command exits in `run-command-log.json`. A failed optional backend therefore leaves an honest partial artifact instead of an empty output. Runtime declarations are in `environment/resources.yaml`.
