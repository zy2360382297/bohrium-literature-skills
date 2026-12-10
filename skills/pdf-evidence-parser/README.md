# PDF Evidence Parser

Before semantic work, create only the live contract skeleton:

```bash
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

Run:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile parsing --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
python3 /skills/weekly-skill/scripts/validate_result.py \
  --case /input/case.json --result /app/output/result.json \
  --skill-root /skills/weekly-skill --profile parsing \
  --report /app/output/validation.json
```

Artifacts include `document-structure.json`, `provenance.json`,
`reading_ir.json`, and `anomaly-report.json`. Python 3.10+ is required;
PyMuPDF is preferred and Poppler/pypdf are fallbacks. Scanned pages without a
text layer remain `partial` unless OCR succeeds. Version: 2.0.

## One-command runtime

```bash
python3 /skills/weekly-skill/scripts/run_case.py \
  --profile parsing \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The bootstrap preserves the live `output_contract`, writes `result.json` before optional work, runs evidence extraction and additive finalization, and records exact command exits in `run-command-log.json`. A failed optional backend therefore leaves an honest partial artifact instead of an empty output. Runtime declarations are in `environment/resources.yaml`.
