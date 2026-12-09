---
name: literature-knowledge-graph
description: Use when evidence-bound scientific knowledge graphs must be built from papers, JATS or XML, JSON corpora, or mixed literature inputs, including entity and relation extraction, alias resolution across papers, provenance binding, graph export, query execution, conflict tracking, or incremental corpus updates.
---

# Literature Knowledge Graph

Build only nodes and edges supported by the supplied corpus. Keep source
identity and experimental scope separate across papers.

## Contract-safe baseline (required first)

Before evidence extraction, create a valid partial graph result:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile graph --skip-extract --preserve-status \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

The finalizer must extend the live `output_contract`, not replace it. If any
later parser, entity, edge, or query stage fails, retain this result and record
the exact gap.

## Workflow

1. Read `/input/case.json`, `/input/task.md`,
   `/input/environment/resources.yaml`, and any corpus manifest. Identify each
   independent paper's source id, DOI/title/authors, paragraph ids, and requested
   entity/relation types.
2. Extract evidence:

   ```bash
   python3 "/skills/weekly-skill/scripts/pdf_evidence.py" \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. For JATS/XML/JSON, use the supplied paragraph ids as locators. Do not convert
   them to invented PDF page numbers.
4. Extract entities that appear in the corpus. For each entity retain its surface
   form, normalized label, type, source id, paragraph/page locator, and quote.
5. Extract directed relations only when the source supports them. Include
   relation type, direction, conditions, evidence strength, and direct/inferred
   status.
6. Align aliases only with explicit evidence such as a defined acronym, exact
   bibliographic identity, or task-provided mapping. Keep merge candidates and
   non-merge conflicts. Similar generic method/material names do not prove the
   same sample, dataset, model instance, or experimental condition.
7. Export a graph and execute at least three task-relevant queries. Query results
   must include supporting node/edge ids and evidence; impossible or unsupported
   queries return an explicit empty/unknown answer.

## Outputs

Write `/app/output/result.json` with all original contract fields, plus:

- `nodes`
- `edges`
- `alias_decisions`
- `conflicts`
- `queries`
- `provenance`
- `sources`
- `uncertainty`
- `change_records`
- `status`

Also write `nodes.jsonl`, `edges.jsonl`, `graph.json`, and `queries.json`.
Every substantial node and edge needs at least one independent source locator.

## Cross-paper rules

- Keep a separate source id for each actual paper.
- Do not transfer root DOI/title/authors to a secondary paper.
- Never combine different paper conditions or observations into one result edge.
- Record candidate merges even when not accepted.
- Preserve conflicts, contradictions, and unresolved identity.
- Persist a usable graph after each pass. Do not merge generic concepts merely
  because their labels match, and stop after two unproductive extraction passes.
- Before finalization, require every node and edge to have a source locator,
  every edge endpoint to resolve, at least three executed query records, and a
  complete non-merge/rejected-alias record for same-name candidates.

## Exception handling

- Missing paper: report it in `sources`/`uncertainty`; do not replace it with a
  similarly titled paper.
- No usable relations: return the verified entity graph and explain why relation
  extraction is partial.
- Invalid query: return `status: unable` for that query with the reason.

Read [references/evidence-contract.md](references/evidence-contract.md) before
finalizing provenance.

## Example (illustrative only)

Illustrative edge:

```json
{"edge_id":"e01","source":"method-M","relation":"evaluated_on","target":"dataset-D","source_id":"paper-02","paragraph_id":"p-0042","quote":"Method M was evaluated on dataset D.","evidence_type":"direct"}
```

This is not a formal case result.

## Post-processing audit

After reviewing the graph and queries, run `case_finalizer.py --profile graph
--skip-extract --preserve-status`. This fills only missing graph fields and
artifacts. Run `query_graph.py` and the validator next.
