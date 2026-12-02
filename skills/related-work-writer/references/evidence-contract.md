# Evidence and result contract

## Runtime discovery

1. Read `/input/case.json` and `/input/task.md` before acting.
2. Read `/input/environment/resources.yaml` when present and use the declared
   paths; do not infer the material from a topic label.
3. Run `scripts/pdf_evidence.py` against the actual input. This creates
   page-level text, block coordinates, reading order, tables, figures,
   formulas, sections, and a result skeleton.
4. Check `document.json`, `blocks.jsonl`, `pages.jsonl`, and task-specific
   tables before producing semantic output.

The evaluation budget is 64 model requests, 900 seconds, and 16K tokens per
response. Save a valid partial result before attempting broad coverage. Use
sidecar JSONL/CSV files for bulk records and keep `result.json` compact unless
the live contract explicitly requires the full text there.
5. Treat `resources.yaml`, `corpus-manifest.json`, and an index-only
   `material.json` as control metadata, not as another paper. When
   `primary-material.json` and `secondary-material.json` are present, use those
   as two independent sources and keep the root bibliographic metadata attached
   only to the primary paper.

## Dependencies and fallback

- Required: Python 3.10 or newer.
- Preferred PDF reader: PyMuPDF 1.23 or newer. The script accepts either the
  `pymupdf` or legacy `fitz` import.
- Text-only fallback: pypdf 3 or newer. This fallback loses coordinates and
  column-order guarantees, so mark the result `partial`.
- OCR fallback: Tesseract with `eng` and, for Chinese material, `chi_sim`, exposed
  through `pytesseract` or the `tesseract` executable. OCR is never assumed to be
  available.
- No dependency installation is attempted by the Skill. Use the versions
  declared by the evaluation image. Record the actual reader/OCR version in
  `sources` or `uncertainty` when it affects verification.

## Required provenance

Every substantive answer item must carry one of these locators:

- PDF source: `source_id`, 1-based physical `page`, and `block_id` or `bbox`.
- XML/JATS/JSON source: `source_id`, `paragraph_id`, and a short verbatim quote.
- Table: `source_id`, page or paragraph id, table id, row and column.
- Figure or formula: source id, page/block, caption or equation identifier.

Use short verbatim quotes for verification. Do not call a generated page number
an original PDF page. Never invent missing data, page numbers, references, or
measurements.

## Result shape

Write `/app/output/result.json`. Start from
`evidence/result-skeleton.json` and preserve every original
`output_contract` field. At minimum include:

```json
{
  "case_id": "actual input id",
  "status": "success | partial | unable | failed",
  "sources": [
    {
      "source_id": "src-01",
      "path": "actual input path",
      "sha256": "input digest",
      "locator": "page 3, block p0003-b0012"
    }
  ],
  "uncertainty": [],
  "change_records": []
}
```

Use `partial` when some requested elements were produced but a readable input,
tool, or evidence span is missing. Use `unable` when the source cannot support a
defensible answer. Use `failed` only when no useful artifact can be produced.
State the exact missing input or tool; do not silently fill it.

`pdf_evidence.py` writes `result-skeleton.json` even when the input cannot be
read. Start from that file whenever it exists:

```bash
mkdir -p /app/output
cp /app/work/evidence/result-skeleton.json /app/output/result.json
```

Replace `null` placeholders with verified content. Keep `status: partial`,
`unable`, or `failed` when the evidence does not support a complete answer.

## Final checks

Run:

```bash
python3 /skills/weekly-skill/scripts/validate_result.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --skill-root /skills/weekly-skill \
  --profile PROFILE \
  --report /app/output/validation.json
```

Use the profile matching the loaded Skill:

| Skill | `--profile` |
|---|---|
| `pdf-evidence-parser` | `parsing` |
| `evidence-preserving-translator` | `translation` |
| `structured-paper-notes` | `notes` |
| `evidence-bound-nanopublications` | `nanopublication` |
| `literature-knowledge-graph` | `graph` |
| `academic-language-polisher` | `polish` |
| `citation-reference-manager` | `citation` |
| `related-work-writer` | `related` |
| `methods-reproducibility-writer` | `methods` |
| `latex-paper-builder` | `latex` |

Fix every `ERROR`. Inspect `WARN` entries and either resolve them or record the
limitation in `uncertainty`. Confirm that no credential, bearer token, signed
URL, or private path appears in final artifacts.

If `pdf_evidence.py` reports an unreadable source, it still writes a
contract-complete skeleton and exits successfully by default. Continue from
that skeleton and record the limitation; do not stop at the extractor error.
Use `--fail-on-unreadable` only for a separate preflight, not as the normal
case-processing mode.

Evidence-bearing arrays are checked mechanically. A substantive item without
`source_id` plus `page`, `paragraph_id`, `locator`, or nested `evidence` fails.
Translation rows also compare numeric, unit-adjacent, and citation tokens
between source and target. Graph results require at least three executed query
records and non-dangling edge endpoints.
