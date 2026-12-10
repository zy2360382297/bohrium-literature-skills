---
name: literature-knowledge-graph
description: Use when evidence-bound scientific knowledge graphs must be built from papers, JATS or XML, JSON corpora, or mixed literature inputs, including entity and relation extraction, alias resolution across papers, provenance binding, graph export, query execution, conflict tracking, or incremental corpus updates.
---

# Literature Knowledge Graph

## Completion protocol (mandatory)

The one-command bootstrap is a safety checkpoint, not the finished answer.
After it succeeds, continue the task-specific workflow below and inspect
`result.json`, `quality.quality_gate`, `contract_completeness`, the source
evidence, and the domain-specific artifacts. Fix every value in
`quality.missing` before declaring the run complete. Never copy source text into
a translation field, invent a missing fact, or upgrade `status` manually; the
bundled finalizer computes the state from evidence and semantic gates. A genuine
partial result is acceptable, but it must name the exact missing section,
parameter, source, page, block, build, or verification step. If a requested
editable binary artifact is produced, retain a real rendered PDF/PNG preview.

## One-command bootstrap (recommended)

Run the deterministic bootstrap first. It preserves the live output contract,
attempts evidence extraction, finalizes truthful artifacts, and always leaves a
readable `result.json` even if an optional backend fails. Do not stop after the
baseline: refine it from the actual source evidence.

```bash
python3 /skills/weekly-skill/scripts/run_case.py \
  --profile graph \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

Build only nodes and edges supported by the supplied corpus. Keep source
identity and experimental scope separate across papers.

## Contract-safe baseline (required first)

Before evidence extraction, create a valid partial graph result:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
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

## Graph schema and evidence gates

Write `nodes` and `edges` as structured records. Each substantive node should
contain:

```json
{
  "node_id": "stable local id",
  "label": "surface or normalized name",
  "type": "paper|section|author|material|method|task|metric|dataset|entity|finding|value|table_row|other",
  "aliases": [],
  "source_id": "independent paper source id",
  "paragraph_id": "supplied paragraph id",
  "quote": "short verbatim source excerpt",
  "evidence_type": "direct|contextual|inferred"
}
```

Each edge should contain:

```json
{
  "edge_id": "stable local id",
  "source": "node id",
  "relation": "uses|evaluates_on|reports|compares_with|supports|contradicts|...",
  "target": "node id",
  "direction": "source_to_target",
  "conditions": [],
  "source_id": "independent paper source id",
  "paragraph_id": "supplied paragraph id",
  "quote": "short verbatim source excerpt",
  "evidence_strength": "direct|partial|inferred",
  "evidence_type": "author_claim|quoted_claim|observation|inference"
}
```

## Graph coverage and query gates

The deterministic baseline may emit `paper`, `section`, `entity`, `method`,
`dataset`, `material`, `finding`, `value`, and `table_row` nodes. It binds them
with evidenced relations such as `contains_section`, `mentions`, `reports`,
`reports_value`, and `contains_table_row`; model/dataset relations are emitted
only when a source sentence supports them.

Retain numeric findings as `finding -> reports_value -> value` instead of
silently discarding results. Represent non-ordinal tables as `table_row` nodes
and keep the table/page/block locator. Preserve the paper-local scope on every
such node and edge.

Execute at least the task-relevant subset of these queries against the exported
JSON graph: paper nodes, relation edges, primary-paper neighbors, method nodes,
finding nodes, reported values, and table rows. A non-empty result is
`answered`; a valid query with zero matches is `empty`; an invalid or unknown
query is `unable` with an error. Do not report an empty query as a successful
answer.

Do not promote co-occurrence into a relation. Do not transfer a method/model
label into evidence that two papers used the same physical sample, dataset,
model instance, or experimental condition. Cross-paper conceptual links, when
required, must be separate from paper-local evidence edges and must carry an
explicit merge rationale.

## Alias and conflict decisions

`alias_decisions` must record both accepted and rejected candidates:

- accepted only with an explicit acronym definition, exact bibliographic
  identity, or task-provided mapping;
- rejected when the names are generic, overbroad, or refer to different
  samples/models/conditions;
- same-name candidates from different papers remain separate unless identity is
  demonstrated.

`conflicts` must preserve different conditions, observations, populations,
measurements, or conclusions. Never average them or choose one silently.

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

Each query record should include `query_id`, the natural-language query, result
node/edge ids, supporting evidence, and `status:
answered|empty|unable`. At least three distinct queries must actually execute
against the exported graph.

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

## Completion thresholds

- Every edge endpoint resolves to an existing node.
- Every substantive node and edge has an independent paper `source_id`,
  paragraph locator, and verbatim quote.
- No root DOI/title/author metadata is copied to the secondary paper.
- At least three real query executions are retained with their results.
- `alias_decisions` and `conflicts` explain merge and non-merge choices.
- PDF-like page numbers are absent unless the input actually provided PDF page
  numbers. JATS paragraph IDs remain paragraph IDs.

If any of these gates fails, keep `status: partial` and list the exact failed
node/edge/query in `uncertainty`.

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
