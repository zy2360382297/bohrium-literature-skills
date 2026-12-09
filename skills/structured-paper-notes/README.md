# Structured Paper Notes

After completing the substantive work, run the additive post-processing pass:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile notes --skip-extract --preserve-status --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The additive post-processing pass writes `paper-card.json` and `section-notes.json`, each tied to
source spans. Unknown or absent conclusions remain explicit. Validate with
`--profile notes`. Version: 2.0.
