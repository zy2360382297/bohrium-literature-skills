---
name: evidence-bound-nanopublications
description: Use when scientific claims must become atomic, machine-readable assertions with minimal evidence, provenance, and validity conditions, including nanopublication generation, claim validation, evidence binding, scientific fact tuples, traceable JSON or JSON-LD export, or quality checks on unsupported assertions.
---

# Evidence-Bound Nanopublications

Make each assertion independently assessable. Keep evidence minimal and exact.

## Contract-safe baseline (required first)

Initialize the live output contract before claim extraction:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/case_finalizer.py \
  --profile nanopublication --skip-extract --preserve-status \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Keep the resulting contract keys and partial status as the safety net. Add
assertions to the live fields instead of creating a different top-level schema.

## Workflow

1. Read `/input/case.json`, `/input/task.md`, and the resource declaration.
   Identify requested assertion types, identifiers, source metadata, and output
   serialization.
2. Extract source evidence:

   ```bash
   python3 "/skills/weekly-skill/scripts/pdf_evidence.py" \
     --case /input/case.json --task /input/task.md --out /app/work/evidence
   ```

3. Select candidate claims only after reading the source conclusion, the methods
   that constrain it, and any limitations that narrow its scope.
4. Split compound sentences into single claims. Preserve subject, predicate,
   object, comparison direction, qualifiers, and validity conditions.
5. Bind each assertion to a minimal evidence quote plus source id and locator.
   Mark whether the relation is direct evidence or an inference; omit unsupported
   inference unless the requested output explicitly asks for hypotheses.
   Use this decision order: direct explicit statement -> `evidence_type:
   direct`; necessary conclusion from at least two quoted premises -> `inference`
   with every premise; merely plausible from background knowledge -> do not emit
   the assertion and record the candidate in `uncertainty`.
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

## Exception handling

- Source metadata missing: use `null` and an uncertainty entry; do not infer DOI
  or authorship.
- Evidence spans multiple blocks: cite all required blocks and keep the shortest
  contiguous set.
- Image-only evidence: cite the page/image region and mark that visual
  interpretation may need human confirmation.
- Contradictory evidence: create separate assertions and a conflict record.
- Prioritize one complete, evidence-bound assertion set over an unbounded
  extraction loop. Start with conclusion, then result, then limitation-bound
  claims. Use at most two refinement passes and finalize with explicit
  uncertainty when the budget is reached.

## Example (illustrative only)

```json
{"assertion":{"subject":"sample","predicate":"was heated to","object":"353 K","conditions":["2 h"]},"evidence":{"page":3,"block_id":"p0003-b0012","quote":"heated at 353 K for 2 h"},"status":"candidate"}
```

This example tests structure only and is not a formal case answer.

## Post-processing audit

After reviewing assertions and evidence, run `case_finalizer.py --profile
nanopublication --skip-extract --preserve-status`. This fills only missing
contract fields/artifacts. Run `audit_nanopublications.py` and the validator.
