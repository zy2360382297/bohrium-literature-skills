---
name: evidence-bound-nanopublications
description: Use when converting scientific conclusions into atomic assertions, nanopublications, fact tuples, or machine-readable claims, especially when each assertion needs minimal evidence, provenance, validity conditions, uncertainty, and a verifiable source locator.
---

# Evidence-Bound Nanopublications

Make each assertion independently assessable. Keep evidence minimal and exact.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, and the resource declaration.
   Identify requested assertion types, identifiers, source metadata, and output
   serialization.
2. Extract source evidence:

   ```bash
   python3 /skills/weekly-skill/scripts/pdf_evidence.py \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Select candidate claims only after reading the source conclusion, the methods
   that constrain it, and any limitations that narrow its scope.
4. Split compound sentences into single claims. Preserve subject, predicate,
   object, comparison direction, qualifiers, and validity conditions.
5. Bind each assertion to a minimal evidence quote plus source id and locator.
   Mark whether the relation is direct evidence or an inference; omit unsupported
   inference unless the requested output explicitly asks for hypotheses.
6. Create stable local identifiers with deterministic hashes. Do not claim they
   are canonical nanopublication hashes or trusted URIs.
7. Check each assertion for overgeneralization, subject confusion, wrong causal
   direction, missing scope, and evidence that only mentions a concept without
   supporting the relation.

## Outputs

Write `/app/output/result.json` with all live-contract fields and a
`nanopublications` array. Each item should contain:

```json
{
  "local_id": "local hash-derived id",
  "assertion": {
    "subject": {},
    "predicate": {},
    "object": {},
    "conditions": []
  },
  "evidence": {
    "source_id": "src-01",
    "page": 3,
    "block_id": "p0003-b0005",
    "quote": "verbatim minimal evidence",
    "evidence_type": "direct"
  },
  "provenance": {
    "paper": {},
    "authors": [],
    "version": null
  },
  "pubinfo": {},
  "quality_flags": []
}
```

Also emit `nanopublications.json` and, when the task requests RDF, a lossless
JSON-LD representation. Only emit TriG/RDF if an RDF library is available and
the mapping has been validated.

Read [references/evidence-contract.md](references/evidence-contract.md) for
source locators and honest partial statuses.

## Completion contract

- Start `/app/output/result.json` from the extractor's
  `result-skeleton.json` and preserve every live-contract field.
- Respect the 64-request, 900-second, 16K-response budget. Batch atomic
  assertions, persist each verified batch, and stop rather than copying an
  oversized evidence corpus into one response.
- Include every requested atomic assertion that the supplied evidence supports.
- Run the validator with the live case and result paths, then resolve every
  reported error:

  ```bash
  python3 /skills/weekly-skill/scripts/validate_result.py \
    --case /input/case.json \
    --result /app/output/result.json \
    --skill-root /skills/weekly-skill \
    --profile nanopublication \
    --report /app/output/validation.json
  ```

## Exception handling

- Source metadata missing: use `null` and an uncertainty entry; do not infer DOI
  or authorship.
- Evidence spans multiple blocks: cite all required blocks and keep the shortest
  contiguous set.
- Image-only evidence: cite the page/image region and mark that visual
  interpretation may need human confirmation.
- Contradictory evidence: create separate assertions and a conflict record.

## Example (illustrative only)

```json
{"assertion":{"subject":"sample","predicate":"was heated to","object":"353 K","conditions":["2 h"]},"evidence":{"page":3,"block_id":"p0003-b0012","quote":"heated at 353 K for 2 h"},"status":"candidate"}
```

This example tests structure only and is not a formal case answer.
