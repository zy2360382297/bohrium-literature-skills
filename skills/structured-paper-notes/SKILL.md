---
name: structured-paper-notes
description: Use when real papers must become chapter-aligned scientific paper cards and reusable notes with evidence at every key claim, including structured summaries, section notes, research-question or method or finding extraction, paper comparisons, searchable knowledge notes, or evidence-linked reading reports.
---

# Structured Paper Notes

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
  --profile notes \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

Follow the paper's own argument instead of applying a generic abstract template.
Record provenance before summarizing.

## Contract-safe baseline (required first)

Create a valid partial result before reading the whole paper:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
```

Preserve every live `output_contract` key from this file. A later extraction
failure must leave the partial result useful, with exact missing sections and
page ranges.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, and the resources declaration.
   Extract the exact output fields, audiences, and requested note granularity.
2. Run:

   ```bash
   python3 "/skills/weekly-skill/scripts/pdf_evidence.py" \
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

## Section-note protocol

For every paper section, record:

| Field | Required content |
|---|---|
| `purpose` | what this section is trying to establish |
| `method_or_argument` | data/model/conditions or the argument used |
| `results` | findings, numbers, comparison direction, and baseline |
| `conclusion` | only the authors' conclusion, not model inference |
| `link` | how it follows from the prior section and leads to the next |
| `anchors` | section/page/block/table/figure/equation locators |

Use the paper's own section order. If a heading cannot be recognized, fall back
to page/block order and record `outline_quality: low` instead of inventing a
section tree.

## Paper-card completeness

When supported by the task, include:

`research_question`, `data_material`, `methods_and_conditions`,
`main_findings`, `conclusions`, `limitations`, `assumptions`, `terms`,
`contributions`, and `reported_metrics`.

Each substantive field needs a short verbatim quote and a locator. Keep sample
size, split, parameter, comparison, direction, uncertainty, and validity
conditions. Use `not_reported` or `cannot_determine` explicitly; do not omit a
field silently.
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

## Quality checks

- The note sequence matches the paper's sections.
- Findings include direction, comparison, conditions, and uncertainty.
- Limitations are concrete and tied to the study design or reported scope.
- Every key note returns to a source span.
- No numerical result is copied from a neighboring paper or inferred from a
  picture thumbnail.
- Cover every requested section and requested note type before adding optional
  polish. Stop after two unsuccessful improvement passes and finalize with
  explicit gaps.
- Before `status: success`, verify that the paper card is substantively
  populated, every requested section appears in source order, every finding has
  a mechanism/condition or an uncertainty note, and all locators resolve to
  extracted blocks or supplied paragraph ids.
- Verify section coverage, paragraph coverage, and evidence-link coverage.
  Any unresolved anchor blocks success and must be rewritten or named in
  `uncertainty`. The same quote must not be used to support unrelated claims.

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

## Post-processing audit

After drafting the paper card, section notes, and evidence map, run
`case_finalizer.py --profile notes --skip-extract --preserve-status`. This
additive pass fills only missing locator-bearing fields and artifacts, then run
the notes validator.

Use the deterministic gates from the Skill directory:

```bash
python3 scripts/case_finalizer.py --profile notes --case /input/case.json --task /input/task.md --work /app/work --out /app/output --skip-extract --preserve-status
python3 scripts/audit_notes.py --result /app/output/result.json --blocks /app/work/evidence/blocks.jsonl --report /app/output/notes-audit.json --write-result
python3 scripts/validate_result.py --case /input/case.json --result /app/output/result.json --skill-root . --profile notes --report /app/output/validation.json
```

Treat an unresolved quote, page/block mismatch, section-order violation,
missing card field, or evidence-link ratio below 0.90 as a blocking error.
Keep `not_reported` and `cannot_determine` explicit instead of inventing text.
