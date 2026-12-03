---
name: related-work-writer
description: Use when drafting an introduction or related-work section from supplied literature, especially when papers must be grouped and compared, research gaps derived from evidence, contributions mapped to results, and all factual claims tied to citations or source locations.
---

# Related Work Writer

## Deterministic baseline (run first)

Run `scripts/case_finalizer.py --profile related` with the live case paths. It
writes `intro.md`, a grouped evidence matrix, a gap-contribution map, and a
citation checkpoint. Then replace generic extracted prose with a coherent,
source-backed argument. See
[references/finalizer-workflow.md](references/finalizer-workflow.md).

Build a research narrative from supplied evidence. Compare papers by problem,
method, data, and evaluation rather than concatenating abstracts.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, the manuscript materials, reference
   library, and requested citation style. Record audience, length, and all output
   fields.
2. Extract evidence from the actual sources:

   ```bash
   python3 /skills/weekly-skill/scripts/pdf_evidence.py \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Create a comparison matrix grouped by research problem or technical route.
   For each work record setting, method, data, evaluation, result, limitation, and
   source locator. Apply the required dimensions and argument chain in
   [references/argument-chain.md](references/argument-chain.md).
4. Write the background from concrete constraints and unresolved issues. Avoid
   generic "increasing attention" openings unless the supplied sources support
   that historical claim.
5. Derive gaps only from limitations, uncovered settings, or conflicting evidence
   in the source set. Every gap item must cite the work or claim ids and source
   locator from which it was derived. Keep facts separate from author judgment.
6. Map each contribution to the method, result, figure/table, or section that
   supports it. Include scope and caveats.
7. Verify citation markers and reference metadata before finalizing.

## Outputs

Write `/app/output/result.json` with all original contract fields and:

- `background`
- `related_work`
- `comparison_matrix`
- `research_gap`
- `contributions`
- `claim_evidence_map`
- `citation_map`
- `sources`
- `uncertainty`
- `change_records`
- `status`

Also write `draft.md` and `related_work_matrix.json` when useful. Every factual
comparison must point to a supplied source span.

## Quality checks

- Works are grouped and compared, not merely listed one by one.
- Every gap follows from identified evidence.
- Each contribution corresponds to an actual manuscript result.
- Citation coverage and metadata are accurate.
- Strong causal or priority claims are qualified as required by the evidence.

## Traceability audit

After drafting, run:

```bash
python3 /skills/weekly-skill/scripts/audit_related_work.py \
  --result /app/output/result.json \
  --out /app/output/related-work-audit.json
```

Resolve every error before running the general validator. Treat each warning as
either a concrete repair or an explicit limitation in `uncertainty`. In
particular:

- a matrix with three or more works must contain at least two defensible groups;
- every research-gap row must contain its derivation links;
- every contribution must point to a method, section, figure, table, or result;
- citation markers in prose must appear in `citation_map`.

## Exception handling

- Missing cited papers: include the gap in `uncertainty`; do not paraphrase from
  memory.
- Conflicting results: compare conditions and outcomes instead of selecting one.
- Insufficient sources: produce a partial matrix and state what literature is
  needed.
- No manuscript result anchor for a claimed contribution: downgrade it to a
  planning item and record the missing anchor; do not invent a figure or result.

Read [references/evidence-contract.md](references/evidence-contract.md) for
provenance requirements.

## Completion contract

- Start `/app/output/result.json` from the extractor's
  `result-skeleton.json` and preserve every live-contract field.
- Respect the 64-request, 900-second, 16K-response budget. Draft in bounded
  sections while reusing the persisted comparison matrix.
- Deliver the requested introduction/related-work prose, not a list of
  suggestions or an abstract-only outline.
- Run the validator with the live case and result paths, then resolve every
  reported error:

  ```bash
  python3 /skills/weekly-skill/scripts/validate_result.py \
    --case /input/case.json \
    --result /app/output/result.json \
    --skill-root /skills/weekly-skill \
    --profile related \
    --report /app/output/validation.json
  ```

## Example (illustrative only)

```json
{"group":"low-resource extraction","work":"Doe et al.","method":"parser M","limitation":"single-column input only","source":"paper-03, p. 5"}
```

This example is not a formal case result.
