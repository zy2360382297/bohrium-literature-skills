# Academic Language Polisher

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
