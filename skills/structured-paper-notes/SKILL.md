---
name: structured-paper-notes
description: Use when turning scientific papers into summaries, paper cards, section notes, comparison records, or searchable knowledge notes, especially when claims, findings, limitations, and terminology must remain aligned with the paper's own chapters and source locations.
---

# Structured Paper Notes

## Deterministic baseline (run first)

Run `scripts/case_finalizer.py --profile notes` with the live case paths. It
writes a locator-bearing paper card, section notes, and evidence map before any
higher-level synthesis. See
[references/finalizer-workflow.md](references/finalizer-workflow.md).

Follow the paper's own argument instead of applying a generic abstract template.
Record provenance before summarizing.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, and the resources declaration.
   Extract the exact output fields, audiences, and requested note granularity.
2. Run:

   ```bash
   python3 /skills/weekly-skill/scripts/pdf_evidence.py \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Read the title, abstract, section sequence, captions, tables, and limitations
   from the evidence package. Do not infer a result from a topic label.
4. Build a paper card with these fields when the live contract permits:
   research question, context, data/material, methods and conditions, principal
   findings, constraints/limitations, contribution, and open questions.
5. Create section notes in source order. Each note should state what the section
   does, its key evidence, and how it connects to the next section.
6. Create atomic searchable notes for concepts, variables, methods, findings,
   limitations, and unresolved questions. Give every note a stable id, source
   locator, concise quote, and confidence.
7. Separate author claims from reviewer interpretation. Mark items not reported
   in the material.

## Outputs

Write `/app/output/result.json` with all `output_contract` fields, plus:

- `paper_card`
- `section_notes`
- `knowledge_notes`
- `evidence_map`
- `sources`
- `uncertainty`
- `change_records`
- `status`

Create `notes.md` for readers and optionally `notes.jsonl` for retrieval. Use
`page` and `block_id` for PDFs; use `paragraph_id` for XML/JATS/JSON inputs.
Never relabel a reconstructed page as an original PDF page.

Read [references/evidence-contract.md](references/evidence-contract.md) before
finalizing locators.

## Completion contract

- Start `/app/output/result.json` from the extractor's
  `result-skeleton.json` and preserve every live-contract field.
- Respect the 64-request, 900-second, 16K-response budget. Save a compact
  partial note set early and expand in source order without repeating evidence.
- Cover the requested paper scope with real notes, not a generic template.
- Run the validator with the live case and result paths, then resolve every
  reported error:

  ```bash
  python3 /skills/weekly-skill/scripts/validate_result.py \
    --case /input/case.json \
    --result /app/output/result.json \
    --skill-root /skills/weekly-skill \
    --profile notes \
    --report /app/output/validation.json
  ```

## Quality checks

- The note sequence matches the paper's sections.
- Findings include direction, comparison, conditions, and uncertainty.
- Limitations are concrete and tied to the study design or reported scope.
- Every key note returns to a source span.
- No numerical result is copied from a neighboring paper or inferred from a
  picture thumbnail.

## Exception handling

- Partial or unreadable pages: produce notes for verified sections and list the
  missing page ranges.
- Multiple papers: maintain separate source ids and do not transfer title,
  DOI, sample, or conditions between them.
- Contradictory sources: preserve the conflict as a comparison note instead of
  resolving it without evidence.

## Example (illustrative only)

An illustrative note is:

```json
{"note_id":"finding-01","type":"finding","text":"The treatment group improved by 12%.","source_id":"src-01","page":4,"block_id":"p0004-b0007","quote":"The treatment group improved by 12%.","confidence":"high"}
```

This example is not a formal case result.
