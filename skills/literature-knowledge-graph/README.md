# Literature Knowledge Graph

Run:

```bash
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile graph --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The baseline writes `knowledge-graph.json`, queries, graph statistics, and a
dangling-edge check. Every node and edge carries a supplied-source locator.
Alias merges are not inferred without explicit source evidence. Version: 2.0.
