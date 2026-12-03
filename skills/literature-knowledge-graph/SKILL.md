---
name: literature-knowledge-graph
description: Use when building or querying a scientific knowledge graph from papers, JATS/XML, JSON corpora, or mixed literature, especially for evidence-bound entities, directed relations, cross-paper alias decisions, conflicts, provenance, and executable graph queries.
---

# Literature Knowledge Graph

## Deterministic baseline (run first)

Run `scripts/case_finalizer.py --profile graph` with the live case paths. It
writes evidence-bound nodes, edges, executed queries, graph statistics, and a
dangling-edge check before any alias or semantic relation merge. See
[references/finalizer-workflow.md](references/finalizer-workflow.md).

Build only nodes and edges supported by the supplied corpus. Keep source
identity and experimental scope separate across papers.

## Workflow

1. Read `/input/case.json`, `/input/task.md`,
   `/input/environment/resources.yaml`, and any corpus manifest. Identify each
   independent paper's source id, DOI/title/authors, paragraph ids, and requested
   entity/relation types. When the input contains both an index-only
   `material.json` and separate `primary-material.json` /
   `secondary-material.json` bodies, use the latter two as the paper sources and
   attach root bibliographic metadata only to the primary paper.
2. Extract evidence:

   ```bash
   python3 /skills/weekly-skill/scripts/pdf_evidence.py \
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
   python3 /skills/weekly-skill/scripts/query_graph.py \
     --graph /app/work/graph.json \
     --queries /app/work/queries.json \
     --out /app/work/query-results.json
   ```

   Copy the executed `query-results.json` into the result's `queries` field and
   retain the query specification and evidence. Include at least one entity
   query, one relation query, and one provenance or cross-paper comparison
   query. Do not report an unsupported query as a successful fact.

   Render an inspectable, editable preview from the same exported graph:

   ```bash
   python3 /skills/weekly-skill/scripts/render_graph.py \
     --graph /app/work/graph.json --out /app/output/graph-preview.svg
   ```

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
Record `graph-preview.svg` under `preview_files`; it must be rendered from the
actual graph, never drawn from memory.
For every query retain `query_id`, `kind`, `query`, `status`, returned node/edge
ids, and supporting evidence. Use `paragraph_id` for JATS/JSON sources; set
`page: null` rather than inventing page numbers.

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

## Completion contract

- Start `/app/output/result.json` from the extractor's
  `result-skeleton.json` and preserve every live-contract field.
- Respect the 64-request, 900-second, 16K-response budget. Persist graph JSONL
  incrementally and keep large evidence in locators/sidecars without overflowing
  one response.
- Keep only evidence-supported nodes and edges; every edge must resolve to a
  real node and retain a source locator.
- Run the query helper for at least three real queries, then validate with the
  live case and result paths and resolve every reported error:

  ```bash
  python3 /skills/weekly-skill/scripts/validate_result.py \
    --case /input/case.json \
    --result /app/output/result.json \
    --skill-root /skills/weekly-skill \
    --profile graph \
    --report /app/output/validation.json
  ```

## Example (illustrative only)

Illustrative edge:

```json
{"edge_id":"e01","source":"method-M","relation":"evaluated_on","target":"dataset-D","source_id":"paper-02","paragraph_id":"p-0042","quote":"Method M was evaluated on dataset D.","evidence_type":"direct"}
```

This is not a formal case result.
