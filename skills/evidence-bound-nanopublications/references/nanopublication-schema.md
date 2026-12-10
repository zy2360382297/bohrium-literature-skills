# Nanopublication field and atomicity contract

This is a local interchange contract, not an official nanopublication hash or
trusted identifier scheme.

## Assertion

- `subject`: one entity or one jointly measured group; do not merge unrelated
  groups.
- `predicate`: a stable lowercase snake-case relation from the approved set.
- `object`: one value, class, entity, or outcome with its direction.
- `conditions`: a list containing every material delimiter, such as population,
  time point, dose, temperature, comparison group, and evaluation split.
- `claim_text`: a generated display sentence only when the live contract asks for
  it. It does not replace the structured fields.

Split a source sentence when it contains comparably independent facts.
Preserve scope words such as `in the tested cohort`, `at 353 K`, `for 2 h`,
`relative to control`, and `under simulated conditions`.

## Evidence

- `source_id`, plus one of `block_id`, `paragraph_id`, `page`, `locator`,
  `table_id`, or `bbox`.
- A short verbatim `quote`, `char_start`, and `char_end`. Offsets index the
  block text after `collapse_whitespace_v1`; the slice must equal the quote
  exactly. Prefer the smallest span that contains the subject, relation,
  outcome, direction, and reported condition.
- `block_text_sha256`: SHA-256 of that normalized block text. Use it to detect
  stale or mismatched evidence offsets.
- `semantic_support_checked: false` until a reviewer confirms that the quoted
  passage entails the assertion. A substring match proves location, not entailment.
- `evidence_type`: `direct`, `indirect`, `inference`, or `visual`.
- `supports`: `yes`, `partial`, or `contradicts`.
- For tables and figures, add the table/figure id and row, column, panel, or
  region locator.

## Provenance and confidence

- `provenance`: paper identifier and title or DOI, authors, year, and version.
- `pubinfo`: requested publication or assertion-generation metadata.
- `confidence_basis`: the observable reason for the confidence, such as a
  directly stated result, an effect with uncertainty, or an explicit inference.
- `quality_flags`: machine-readable limitations such as
  `scope_inferred_from_context`, `ocr_confirmation_required`, or
  `contradictory_source`.

Local IDs are deterministic digests of the assertion and evidence locator. Never
call them canonical nanopublication hashes.

Every source row must retain `content_sha256` for the original file and
`extracted_text_sha256` for the evidence text derived from that source. Treat a
missing hash as incomplete provenance.

## Controlled predicates

Use the closest general relation unless the supplied task provides a stricter
vocabulary:

`increases`, `decreases`, `is_associated_with`, `causes`, `does_not_cause`,
`predicts`, `measured_as`, `measured_at`, `observed_in`, `tested_on`,
`compared_with`, `higher_than`, `lower_than`, `equal_to`, `supports`,
`contradicts`, `requires`, `inhibits`, `activates`, `has_limitation`,
`has_condition`, `reported_in`, `derived_from`.

## Illustrative atomicity patterns

These are interface examples only and are not formal case answers:

1. `Treatment A | increases | endpoint Y | dose 10 mg`
2. `Treatment A | does_not_increase | endpoint Y | dose 1 mg`
3. `Dataset D | measured_at | 298 K | equilibrium condition`
4. `Model M | higher_than | baseline B | macro-F1 on split S`
5. `Cohort C | observed_in | region R | prospective sampling`
6. `Compound X | inhibits | enzyme E | in vitro assay`
7. `Compound X | activates | pathway P | at concentration 5 uM`
8. `Result R | is_associated_with | factor F | adjusted analysis`
9. `No causal relation was established | reported_in | study S`
10. `Method M | requires | calibration step C`
11. `Predictor P | predicts | outcome O | held-out cohort`
12. `Group G | lower_than | control C | median value`
13. `Group G | equal_to | control C | pre-treatment baseline`
14. `Finding F | contradicts | prior finding P | different population`
15. `Instrument I | measured_as | quantity Q | manufacturer protocol`
16. `Assumption A | has_condition | condition C | sensitivity analysis`
17. `Metric M | tested_on | benchmark B | three repetitions`
18. `Conclusion C | derived_from | table T row 4 | direct calculation`
19. `Model M | has_limitation | unseen condition U`
20. `Evidence E | supports | claim C | partial support`
