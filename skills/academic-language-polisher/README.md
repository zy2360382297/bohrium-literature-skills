# Academic Language Polisher

Create the contract skeleton before editing:

```bash
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

After completing the substantive work, run the additive post-processing pass:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile polish --skip-extract --preserve-status --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
python3 /skills/weekly-skill/scripts/audit_polish.py \
  --source /app/work/source.txt --result /app/output/result.json \
  --out /app/output/polish-audit.json
```

The additive post-processing pass preserves source meaning and writes `revised.md` plus
`edit_log.jsonl`. Only evidence-safe edits may replace the no-change post-processing pass.
Version: 2.0.

## One-command runtime

```bash
python3 /skills/weekly-skill/scripts/run_case.py \
  --profile polish \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The bootstrap preserves the live `output_contract`, writes `result.json` before optional work, runs evidence extraction and additive finalization, and records exact command exits in `run-command-log.json`. A failed optional backend therefore leaves an honest partial artifact instead of an empty output. Runtime declarations are in `environment/resources.yaml`.
