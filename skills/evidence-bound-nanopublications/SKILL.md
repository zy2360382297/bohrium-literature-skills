---
name: evidence-bound-nanopublications
description: Use when scientific claims must become atomic, machine-readable assertions with minimal evidence, provenance, and validity conditions, including nanopublication generation, claim validation, evidence binding, scientific fact tuples, traceable JSON or JSON-LD export, or quality checks on unsupported assertions.
---

# Evidence-Bound Nanopublications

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
  --profile nanopublication \
  --case /input/case.json --task /input/task.md \
  --work /app/work --out /app/output
```

Inspect `/app/output/run-command-log.json`, then inspect the source evidence and
`quality.missing` before treating the result as final.

Make each assertion independently assessable. Keep evidence minimal and exact.

## Contract-safe baseline (required first)

Initialize the live output contract before claim extraction:

```bash
mkdir -p /app/output /app/work
python3 /skills/weekly-skill/scripts/init_result.py \
  --case /input/case.json --task /input/task.md --out /app/output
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
5. Bind each assertion to a minimal evidence quote plus source id, block id,
   normalized-text `char_start`/`char_end`, and `block_text_sha256`.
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
8. Run `scripts/audit_nanopublications.py --result ... --blocks ...` and require
   exact quote/offset/hash verification. Keep `semantic_support_checked: false`
   until a reviewer confirms entailment; substring presence is not entailment.
9. Retain `content_sha256` and `extracted_text_sha256` for every source. Treat
   generated TriG/N-Quads as deterministic syntax-valid transport, not as proof
   of claim entailment, authority, or a canonical nanopublication hash.

## Atomic assertion rules

One nanopublication should express one independently verifiable assertion.
Preserve:

- subject, relation/predicate, and object exactly as supported;
- comparison direction and magnitude;
- population, sample, material, model, dataset, dose, temperature, time, and
  other validity conditions;
- whether the statement is the authors' claim, a quoted claim, an observation,
  or an inference;
- source identity and the shortest contiguous evidence span.

Do not split a relation from the conditions needed to interpret it. Do not merge
two papers' conditions or numeric results. Generic co-occurrence is not evidence
for a causal or comparative assertion.

Use this evidence decision tree:

1. Explicit source statement -> `evidence_type: direct`.
2. Necessary conclusion from two or more quoted premises -> `inference`, listing
   every premise.
3. Merely plausible from background knowledge -> do not emit the assertion;
   record the candidate in `uncertainty`.

Every assertion receives `quality_flags` for concerns such as
`small_sample`, `observational`, `in_vitro`, `model_only`, `scope_limited`,
`conflicting_evidence`, or `needs_human_review`. These flags are evidence about
the source, not cosmetic labels.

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

Emit `nanopublications.json`, a lossless `nanopublications.jsonld` copy, valid
TriG in `nanopublications.trig`, and N-Quads in `nanopublications.nq`. The
bundled standard-library serializer expands every prefixed term for N-Quads
and reifies assertion, provenance, and pubinfo parts in a named graph. Record
`jsonld_generated=true`, `jsonld_lossless_copy=true`, and
`rdf_serialized=true`, but never describe these local identifiers as canonical
nanopublication hashes or treat RDF syntax validity as scientific entailment.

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

## Completion thresholds

Before `status: success`, verify:

- every assertion is atomic and has a stable local ID;
- every assertion has a source ID, exact locator, and short verbatim quote;
- every numeric value appears in the cited evidence span;
- conditions and limitations are not separated from the assertion they qualify;
- provenance fields are present and not inferred from a title alone;
- local hashes are not described as canonical nanopublication identifiers;
- the audit script reports no blocking unsupported assertion.

## Example (illustrative only)

```json
{"assertion":{"subject":"sample","predicate":"was heated to","object":"353 K","conditions":["2 h"]},"evidence":{"page":3,"block_id":"p0003-b0012","quote":"heated at 353 K for 2 h"},"status":"candidate"}
```

This example tests structure only and is not a formal case answer.

## Post-processing audit

After reviewing assertions and evidence, run `case_finalizer.py --profile
nanopublication --skip-extract --preserve-status`. This fills only missing
contract fields/artifacts. Run `audit_nanopublications.py` and the validator.
