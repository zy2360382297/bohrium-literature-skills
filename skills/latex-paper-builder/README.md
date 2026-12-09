# LaTeX Paper Builder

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
