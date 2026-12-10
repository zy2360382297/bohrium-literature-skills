---
name: related-work-writer
description: Use when drafting evidence-grounded academic introductions or related-work sections with grouped comparisons, explicit research gaps, and traceable contributions, including literature positioning, background synthesis, related-work matrices, gap analysis, citation coverage, or contribution statements grounded in supplied papers and results.
---

# Related Work Writer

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
  --profile related \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

Build a research narrative from supplied evidence. Compare papers by problem,
method, data, and evaluation rather than concatenating abstracts.

## Contract-safe baseline (required first)

Create a valid partial output before drafting:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

Preserve every live `output_contract` key. Update its values rather than
replacing them with a custom schema.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, the manuscript materials, reference
   library, and requested citation style. Record audience, length, and all output
   fields.
2. Extract evidence from the actual sources:

   ```bash
   python3 "/skills/weekly-skill/scripts/pdf_evidence.py" \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Create a comparison matrix grouped by research problem or technical route.
   For each work record setting, method, data, evaluation, result, limitation, and
   source locator.
4. Write the background from concrete constraints and unresolved issues. Avoid
   generic "increasing attention" openings unless the supplied sources support
   that historical claim.
5. Derive gaps only from limitations, uncovered settings, or conflicting evidence
   in the source set. Keep facts separate from author judgment.
6. Map each contribution to the method, result, figure/table, or section that
   supports it. Include scope and caveats.
7. Verify citation markers and reference metadata before finalizing.

Emit a pairwise comparison for every work pair in `comparison_matrix`. Record
which dimensions are reported by both works and which are absent; absence is a
gap in evidence, not proof that one work is worse. Each research gap must carry
an `evidence_chain`: use at least two linked source spans when available, or set
`support_status: single_evidence_needs_confirmation`/`not_reported`. Each
contribution must identify its method, result, figure, or table anchor and map
one-to-one into `claim_evidence_map`.

## Four-part manuscript structure

Write four visibly connected parts:

1. **Research background**: concrete problem, operational constraints, and why
   existing capability is insufficient. Avoid generic "increasing attention".
2. **Grouped related work**: group by research problem or technical route, with
   at least two works per route when the literature supports it. Compare method,
   data, evaluation, result, and shared cost. Do not list papers one by one.
3. **Research gap**: derive two or three gaps from cited limitations,
   under-covered settings, or conflicting evidence. Explain why existing routes
   do not close each gap and map it to the corresponding contribution.
4. **Contributions**: three or four bounded contribution statements, each mapped
   to a method/result/figure/table locator. Preserve scope and avoid unsupported
   "first", "fully", or "best" claims.

Suggested body length unless the task overrides it: background 150-260
characters/words in the source language's normal scholarly density, related
work 400-700, gap 150-300, contributions 3-4 items. The task instruction always
wins.

## Outputs

Write `/app/output/result.json` with all original contract fields and:

- `background`
- `related_work`
- `comparison_matrix`
- `pairwise_comparisons`
- `research_gap`
- `contributions`
- `claim_evidence_map`
- `citation_map`
- `sources`
- `uncertainty`
- `change_records`
- `status`

Also write `draft.md` and `related_work_matrix.json` when useful. Every factual
comparison must point to a supplied source span. Write
`pairwise-comparison.json` as the reviewable comparison ledger.

## Quality checks

- Works are grouped and compared, not merely listed one by one.
- Every gap follows from identified evidence.
- Each contribution corresponds to an actual manuscript result.
- Citation coverage and metadata are accurate.
- Split prose into paragraphs by research question or technical route. A long
  paragraph must include citation markers rather than an uncited global claim.
- Prefer pairwise comparison language such as "unlike", "whereas", or
  "compared with"; avoid a "First [1]. Second [2]." paper-by-paper sequence.
- Review `paragraph_audit` for cited works, comparison language, and pairwise
  coverage before declaring the related-work draft complete.
- Strong causal or priority claims are qualified as required by the evidence.
- Finish a traceable comparison matrix before prose. At least two evidence-based
  groups, explicit limitations, derived gaps, and contribution anchors are
  required when the supplied literature supports them.
- Use at most two drafting/repair passes per section; record unresolved evidence
  gaps instead of looping for additional prose polish.
- Every citation marker must resolve to an input bibliography key. If support is
  unavailable, use `[CITATION_NEEDED: claim]` rather than inventing a reference.
- Every number in prose must occur in the supplied material; derived or
  illustrative values are forbidden.

## Exception handling

- Missing cited papers: include the gap in `uncertainty`; do not paraphrase from
  memory.
- Conflicting results: compare conditions and outcomes instead of selecting one.
- Insufficient sources: produce a partial matrix and state what literature is
  needed.

Read [references/evidence-contract.md](references/evidence-contract.md) for
provenance requirements.

## Example (illustrative only)

```json
{"group":"low-resource extraction","work":"Doe et al.","method":"parser M","limitation":"single-column input only","source":"paper-03, p. 5"}
```

This example is not a formal case result.

## Post-processing audit

After writing the introduction, comparison matrix, gap map, and contribution
map, run `case_finalizer.py --profile related --skip-extract
--preserve-status`. This fills only missing fields/artifacts and leaves authored
prose intact. Run `audit_related_work.py` and the validator.
