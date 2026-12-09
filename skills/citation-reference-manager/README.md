# Citation Reference Manager

After completing the substantive work, run the additive post-processing pass:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile citation --skip-extract --preserve-status --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The additive post-processing pass audits local manuscripts and bibliographies, then writes
`citations.json`, `manuscript-cited.md`, `references.bib`, duplicate candidates,
and claim-context mappings. External DOI truth is not claimed without a verifier.
Version: 2.0.
