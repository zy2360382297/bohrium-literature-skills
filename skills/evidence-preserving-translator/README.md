# Evidence-Preserving Translator

Run:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile translation --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The baseline writes locator-bearing `bilingual.jsonl`, `glossary.csv`, and
`translation.md`, then marks unfinished rows as `untranslated`. Complete those
rows from the source and rerun the translation validator. Python 3.10+ is
required; no network access is assumed. Version: 2.0.
