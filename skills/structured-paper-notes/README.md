# Structured Paper Notes

Run:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile notes --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The baseline writes `paper-card.json` and `section-notes.json`, each tied to
source spans. Unknown or absent conclusions remain explicit. Validate with
`--profile notes`. Version: 2.0.
