# Deterministic baseline and contract completion

Create a minimal contract skeleton before semantic drafting:

```bash
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

After substantive work, run the local finalizer to fill only missing fields:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile PROFILE \
  --case /input/case.json \
  --task /input/task.md \
  --work /app/work \
  --out /app/output
```

Run the finalizer once at the beginning with
`--skip-extract --preserve-status` to create a contract-safe partial baseline.
Run it again after substantive work with the same flags to fill only missing
contract fields and artifacts. It never overwrites existing files or an
Agent-confirmed status in this mode.

The command:

1. runs `pdf_evidence.py` unless `/app/work/evidence/document.json` already
   exists;
2. reads the runtime `output_contract`;
3. ensures every contract key exists and is not `null`;
4. fills evidence-bearing keys from extracted blocks, sections, tables, figures,
   formulas, references, and source metadata;
5. writes a valid baseline `/app/output/result.json`;
6. writes real topic artifacts under `/app/output`;
7. records what was written in `/app/output/case-finalizer.json`.
8. writes cross-topic semantic evidence to `semantic-packet.json`,
   `claims.json`, `answers.json`, `preserved-facts.json`,
   `consistency-audit.json`, and `section-plan.json`.

The generated baseline is a starting point, not a fabricated complete result.
Inspect `uncertainty`, `translation_status`, `status`, and quality flags. Replace
untranslated or no-change placeholders only when the source supports the edit.
Keep `partial` or `unable` when the material cannot support the requested item.
The deterministic baseline intentionally remains `partial` for semantic tasks;
do not stop merely because the command exits zero or all contract keys exist.
After the Agent has completed and verified every required product, update
`status` to `success`; retain `partial` or `unable` only when a real unresolved
gap remains and name that gap in `uncertainty` or `status_reason`.

If `case-finalizer-error.json` exists, the deterministic pass encountered an
exception but still preserved a contract-complete `result.json`. Read the error
report and continue manually; never delete the preserved result or pretend the
failed stage succeeded.

## Artifact map

| Profile | Baseline artifacts |
|---|---|
| `parsing` | `document-structure.json` |
| `translation` | `bilingual.jsonl`, `translation.md` |
| `notes` | `paper-card.json`, `section-notes.json` |
| `nanopublication` | `nanopublication.json`, `assertion-log.md` |
| `graph` | `knowledge-graph.json`, `graph-queries.json`, `graph-stats.json`, `graph_check.json` |
| `polish` | `revised.md`, `edit_log.jsonl` |
| `citation` | `citations.json`, `renumber-diff.json`, `merge-log.md` |
| `related` | `intro.md`, `related_work_matrix.json`, `gap-contribution.json`, `citation-check.json` |
| `methods` | `methods.md`, `hyperparameters.json`, `config-check.json` |
| `latex` | `latex/`, `latex-manifest.json`, `compile-status.json`, and a real PDF/preview when the engine is available |

After modification, run the profile validator and retain its report. Do not
delete the deterministic artifacts merely because semantic editing is also
performed.

See [scorecard.md](scorecard.md) for the rubric-to-artifact mapping used in the
final package audit.
