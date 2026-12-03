# PDF Evidence Parser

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
