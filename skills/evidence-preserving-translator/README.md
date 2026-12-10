# Evidence-Preserving Translator

Create the contract skeleton before translating:

```bash
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

After completing the substantive work, run the additive post-processing pass:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile translation --skip-extract --preserve-status --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The additive post-processing pass writes locator-bearing `bilingual.jsonl`, `glossary.csv`, and
`translation.md`, then marks unfinished rows as `untranslated`. Complete those
rows from the source and rerun the translation validator. Python 3.10+ is
required; no network access is assumed. Version: 2.0.

## One-command runtime

```bash
python3 /skills/weekly-skill/scripts/run_case.py \
  --profile translation \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The bootstrap preserves the live `output_contract`, writes `result.json` before optional work, runs evidence extraction and additive finalization, and records exact command exits in `run-command-log.json`. A failed optional backend therefore leaves an honest partial artifact instead of an empty output. Runtime declarations are in `environment/resources.yaml`.
