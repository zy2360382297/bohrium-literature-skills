---
name: related-work-writer
description: Use when drafting evidence-grounded academic introductions or related-work sections with grouped comparisons, explicit research gaps, and traceable contributions, including literature positioning, background synthesis, related-work matrices, gap analysis, citation coverage, or contribution statements grounded in supplied papers and results.
---

# Related Work Writer

Build a research narrative from supplied evidence. Compare papers by problem,
method, data, and evaluation rather than concatenating abstracts.

## Contract-safe baseline (required first)

Create a valid partial output before drafting:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile related --skip-extract --preserve-status \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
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
- Finish a traceable comparison matrix before prose. At least two evidence-based
  groups, explicit limitations, derived gaps, and contribution anchors are
  required when the supplied literature supports them.
- Use at most two drafting/repair passes per section; record unresolved evidence
  gaps instead of looping for additional prose polish.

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
