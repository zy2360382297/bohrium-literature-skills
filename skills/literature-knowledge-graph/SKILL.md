---
name: literature-knowledge-graph
description: Use when building or querying a scientific knowledge graph from papers, JATS/XML, JSON corpora, or mixed literature, especially for evidence-bound entities, directed relations, cross-paper alias decisions, conflicts, provenance, and executable graph queries.
---

# Literature Knowledge Graph

Build only nodes and edges supported by the supplied corpus. Keep source
identity and experimental scope separate across papers.

## Workflow

1. Read `/input/case.json`, `/input/task.md`,
   `/input/environment/resources.yaml`, and any corpus manifest. Identify each
   independent paper's source id, DOI/title/authors, paragraph ids, and requested
   entity/relation types.
2. Extract evidence:

   ```bash
   python3 "$SKILL_ROOT/scripts/pdf_evidence.py" \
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

   Run the bundled deterministic query engine on the exported graph:

   ```bash
   python3 "$SKILL_ROOT/scripts/query_graph.py" \
     --graph /app/work/graph.json \
     --queries /app/work/queries.json \
     --out /app/work/query-results.json
   ```

   Copy the executed `query-results.json` into the result's `queries` field and
   retain the query specification and evidence. Do not report an unsupported
   query as a successful fact.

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
