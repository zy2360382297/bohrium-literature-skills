---
name: citation-reference-manager
description: Use when academic citations must be inserted, reordered, deduplicated, normalized, or verified while manuscript markers and reference lists stay synchronized, including BibTeX or RIS cleanup, DOI checks, citation-claim alignment, GB/T 7714 or APA conversion, and detection of missing, duplicate, or fabricated references.
---

# Citation Reference Manager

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
  --profile citation \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

Make every in-text citation point to a real, correctly described reference and
the sentence it supports.

## Contract-safe baseline (required first)

Before manipulating citations, create a contract-complete partial result:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

Preserve the live keys and update them in place. Never let the process end
without `/app/output/result.json`, even when the bibliography is malformed.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, manuscript, bibliography, and any
   supporting literature. Record the requested citation style and exact output
   fields.
2. Extract available sources:

   ```bash
   python3 "/skills/weekly-skill/scripts/pdf_evidence.py" \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Parse bibliography entries without discarding unknown fields. Use DOI or
   another exact identifier as the strongest deduplication key; otherwise require
   compatible title, authors, year, and venue evidence.
4. Map each assertion/citation sentence to the source span in the cited paper or
   supplied evidence. If the cited work itself is unavailable, distinguish
   metadata verification from claim support.
5. Rebuild numbering deterministically after insertion, deletion, or
   reordering. Update all markers and maintain consistent punctuation/style.
6. Validate identifiers and metadata with declared local tools or network when
   available. Record "not externally verified" rather than inventing success.

## Operation order

Keep four states distinct:

1. **Inventory** every in-text marker, bibliography key, context sentence, and
   initial number.
2. **Deduplicate** using exact DOI first; otherwise require compatible title,
   first author, year, and venue. Keep a merge log with matching and conflicting
   fields.
3. **Renumber/replace** only after deduplication. For numeric styles, propagate
   first-appearance order through body text, captions, footnotes, tables, and
   appendices. For author-year styles, do not apply numeric renumbering.
4. **Audit the final editable artifact** and bibliography together. Re-run the
   audit after any subsequent edit.

Run the audit in both directions. Emit `uncited-references.json` for every
bibliography key with no final-manuscript marker and `dangling-citations.json`
for every marker with no local record. For each entry include key, claim or
bibliography quote, source/page/block or line locator, and the required
author decision. Also emit `decision-ledger.json`; every merge/alias and
renumber decision must have an `anchor_id`, a human-readable locator, and a
quote or an explicit `not_reported` basis.

Never use title similarity alone as proof that two records are the same work.
Never use DOI syntax validity as proof that metadata or claim support is
correct.

## Claim support

For each cited assertion, record:

- `marker` and manuscript location;
- reference key and metadata verification status;
- evidence source location;
- support status `direct|partial|background|not_supporting|unverified`;
- a short supporting quote or the exact reason evidence is unavailable.

Use `unverified` whenever only the marker-to-bibliography mapping was checked.
A matching title, year, or DOI is metadata evidence, not evidence that the
cited work supports the sentence. Keep `metadata_status`, `evidence_scope`, and
the claim quote separate so reviewers can see exactly what remains unchecked.

The manuscript and reference list must agree after every insertion, deletion,
reordering, conversion, or deduplication.

## Outputs

Write `/app/output/result.json` with all live-contract fields and:

- `revised_manuscript`
- `references`
- `citation_map`
- `duplicates`
- `metadata_checks`
- `claim_support_checks`
- `bidirectional_audit`
- `decision_ledger`
- `unresolved`
- `sources`
- `uncertainty`
- `change_records`
- `status`

Also emit `manuscript.md`, `references.bib`, and
`assertion_citation_map.json` unless the contract names other files.

## Rules

- Never invent DOI, authors, year, volume, pages, or title.
- Do not merge similar titles or same-author works without evidence.
- Do not claim a citation supports a sentence from topical similarity alone.
- Preserve nonstandard but real entries and note missing fields.
- Use actual source locators for manuscript claims and citation decisions.
- Complete every requested operation before cosmetic normalization: marker
  reconciliation, numbering propagation, deduplication, metadata status, and
  citation-claim support must each have an explicit per-item result.
- Cap duplicate-review and metadata lookup loops. A network/tool failure becomes
  `not_externally_verified`, not an unbounded retry.

## Completion thresholds

- No missing or dangling citation keys/markers.
- Number sequence is monotonic by first appearance when numeric style applies.
- Duplicate decisions and metadata conflicts are logged.
- Final manuscript and final bibliography are audited together.
- External metadata not checked is marked unverified.
- Rewritten citation support is not claimed without a cited source span.

Read [references/evidence-contract.md](references/evidence-contract.md) for
locators and partial statuses.

## Exception handling

- Network unavailable: perform structural and internal consistency checks, then
  mark external verification unavailable.
- Malformed bibliography: retain the original entry and report the parse error.
- Ambiguous duplicate: keep entries separate and include a candidate-merge record.
- Missing citation section: generate one only if the task explicitly requires it.

## Example (illustrative only)

Illustrative mapping:

```json
{"sentence_id":"s17","citation_key":"Doe2025","support":"direct","source_quote":"...","manuscript_paragraph":"p-0042","reference_status":"metadata_input_only"}
```

This example is not a formal case answer.

## Post-processing audit

After finalizing the manuscript and bibliography, run `case_finalizer.py
--profile citation --skip-extract --preserve-status`. This fills only missing
contract fields/artifacts. Run `audit_citations.py` and the validator.
