# Academic Language Polisher

Run:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile polish --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
python3 /skills/weekly-skill/scripts/audit_polish.py \
  --source /app/work/source.txt --result /app/output/result.json \
  --out /app/output/polish-audit.json
```

The baseline preserves source meaning and writes `revised.md` plus
`edit_log.jsonl`. Only evidence-safe edits may replace the no-change baseline.
Version: 2.0.
