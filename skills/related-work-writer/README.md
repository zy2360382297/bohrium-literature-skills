# Related Work Writer

After completing the substantive work, run the additive post-processing pass:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile related --skip-extract --preserve-status --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
python3 /skills/weekly-skill/scripts/audit_related_work.py \
  --result /app/output/result.json --out /app/output/related-work-audit.json
```

Artifacts include `intro.md`, the grouped `related_work_matrix.json`,
`gap-contribution.json`, and `citation-check.json`. Missing literature facts are
reported instead of reconstructed. Version: 2.0.
