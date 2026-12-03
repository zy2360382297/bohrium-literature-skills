---
name: citation-reference-manager
description: Use when citations or reference lists must be inserted, reordered, deduplicated, converted, audited, or synchronized, especially for BibTeX/RIS cleanup, DOI checks, GB/T 7714 or APA formatting, missing references, duplicate records, or claim-support verification.
---

# Citation Reference Manager

## Deterministic baseline (run first)

Run `scripts/case_finalizer.py --profile citation` with the live case paths. It
audits local manuscripts against bibliography files and writes `citations.json`,
renumber records, duplicate candidates, and claim-context mappings. See
[references/finalizer-workflow.md](references/finalizer-workflow.md).

Make every in-text citation point to a real, correctly described reference and
the sentence it supports.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, manuscript, bibliography, and any
   supporting literature. Record the requested citation style and exact output
   fields.
2. Extract available sources:

   ```bash
   python3 /skills/weekly-skill/scripts/pdf_evidence.py \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Parse bibliography entries without discarding unknown fields. Use DOI or
   another exact identifier as the strongest deduplication key; otherwise require
   compatible title, authors, year, and venue evidence. The bundled auditor
   accepts BibTeX, RIS, and CSL-JSON while clearly labeling local-only metadata.
4. Run the bundled local auditor against every manuscript and bibliography file
   identified by the case:

   ```bash
   python3 /skills/weekly-skill/scripts/audit_citations.py \
     --manuscript /app/work/manuscript.md \
     --bib /app/work/references.bib \
     --out /app/work/citation-audit.json
   ```

   Treat missing keys, duplicate candidates, and citation contexts as review
   inputs. The local auditor does not claim external metadata verification.
5. Map each assertion/citation sentence to the source span in the cited paper or
   supplied evidence. If the cited work itself is unavailable, distinguish
   metadata verification from claim support.
6. Rebuild numbering deterministically after insertion, deletion, or
   reordering. Update all markers and maintain consistent punctuation/style.
7. Validate identifiers and metadata with declared local tools or network when
   available. Record "not externally verified" rather than inventing success.

## Outputs

Write `/app/output/result.json` with all live-contract fields and:

- `revised_manuscript`
- `references`
- `citation_map`
- `duplicates`
- `metadata_checks`
- `claim_support_checks`
- `citation_audit` from `citation-audit.json`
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

Read [references/evidence-contract.md](references/evidence-contract.md) for
locators and partial statuses.

## Completion contract

- Start `/app/output/result.json` from the extractor's
  `result-skeleton.json` and preserve every live-contract field.
- Respect the 64-request, 900-second, 16K-response budget. Persist the audit and
  bibliography incrementally; never paste an unbounded reference corpus into a
  single response.
- Deliver the complete revised manuscript and synchronized bibliography, not
  only audit advice.
- Run the validator with the live case and result paths, then resolve every
  reported error:

  ```bash
  python3 /skills/weekly-skill/scripts/validate_result.py \
    --case /input/case.json \
    --result /app/output/result.json \
    --skill-root /skills/weekly-skill \
    --profile citation \
    --report /app/output/validation.json
  ```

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
