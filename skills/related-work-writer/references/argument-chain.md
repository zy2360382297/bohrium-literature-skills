# Related-work argument chain

Use a single traceable chain from literature to this manuscript:

```text
research problem
  -> work group / technical route
  -> comparable findings and limitations
  -> evidence-backed unresolved gap
  -> contribution that addresses that gap
  -> method, figure, table, or result anchor in this manuscript
```

## Comparison matrix

Each row represents one supplied work and should contain:

- `work_id`, `group`, `source_id`, and a page/paragraph locator.
- At least `problem`, `method`, `data`, `evaluation`, and `limitation`.
- A result with its comparison direction and relevant setting.
- A short quote or evidence id when the source wording is contested.

Compare rows within the same dimension. Do not alternate between unrelated
dimensions merely to make adjacent sentences sound connected.

## Research gap

A defensible gap is one of:

- a consistent limitation across the closest work;
- a setting, population, or modality that the supplied work does not evaluate;
- conflicting outcomes whose conditions reveal unresolved uncertainty;
- a missing validation or replication step established by the supplied sources.

Every gap item needs `derived_from` work or claim ids and a source locator.
`No study has...` requires a documented search boundary; otherwise say that the
supplied source set does not establish coverage.

## Contribution mapping

Each contribution needs:

- a precise claim with scope and no stronger causal language than the result;
- a `contribution_id`;
- a link to the gap it addresses;
- a concrete manuscript anchor such as `section`, `method_anchor`, `figure`,
  `table`, or `result`.

If an anchor does not exist, keep the contribution as a planning item and mark it
in `uncertainty`; do not present it as a completed result.
