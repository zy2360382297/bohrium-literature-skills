# Evidence-Bound Nanopublications

Run:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile nanopublication --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
python3 /skills/weekly-skill/scripts/audit_nanopublications.py \
  --result /app/output/result.json --blocks /app/work/evidence/blocks.jsonl \
  --out /app/output/nanopublication-audit.json
```

Baseline assertions are evidence-bearing candidates. Resolve
`predicate_requires_review` and atomicity warnings before success. Version: 2.0.
