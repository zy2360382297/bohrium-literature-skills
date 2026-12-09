# Reading 01 Submission

## 好任务

Scientific PDFs often lose column order, table structure, formulas, captions,
page anchors, or readable text in scanned pages. A parser needs to preserve both
content and the evidence needed to verify it.

## 好作品

Use `scripts/pdf_evidence.py` to extract pages, ordered blocks, sections, tables,
figures, formulas, references, footnotes, and optional OCR provenance. Then run
`scripts/case_finalizer.py --profile parsing` and `scripts/validate_result.py`.
The package writes `result.json`, `document-structure.json`, `reading_ir.json`,
provider metadata, warnings, and page/block locators.

## 好效果

Local tests cover multi-column order, cross-page continuation, encrypted PDFs,
references, JATS paragraph IDs, nested JSON, and contract-complete fallback.
Formal hidden-case comparison is performed by the platform; this package does
not claim a formal case score or include prepared answers.
