#!/usr/bin/env python3
"""Audit atomic nanopublication rows and their evidence before final delivery."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


SPACE_RE = re.compile(r"\s+")
COMPOUND_RE = re.compile(
    r";\s+\S+|\b(?:and|or|whereas|while|because|but)\b\s+"
    r"(?:also\s+)?(?:the|these|this|that|it|they|we|our|results?|"
    r"treatment|samples?|[A-Z][a-z]+)\b",
    re.IGNORECASE,
)
RELATION_RE = re.compile(r"^[a-z][a-z0-9_:-]{2,80}$")

DEFAULT_RELATIONS = {
    "increases",
    "decreases",
    "is_associated_with",
    "causes",
    "does_not_cause",
    "predicts",
    "measured_as",
    "measured_at",
    "observed_in",
    "tested_on",
    "compared_with",
    "higher_than",
    "lower_than",
    "equal_to",
    "supports",
    "contradicts",
    "requires",
    "inhibits",
    "activates",
    "has_limitation",
    "has_condition",
    "reported_in",
    "derived_from",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def normalized(value: str) -> str:
    return SPACE_RE.sub(" ", value).strip().lower()


def text_value(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("label", "name", "value", "text", "curie", "iri"):
            child = value.get(key)
            if isinstance(child, str) and child.strip():
                return child.strip()
        return " ".join(text_value(child) for child in value.values()).strip()
    if isinstance(value, list):
        return " ".join(text_value(child) for child in value).strip()
    return "" if value is None else str(value).strip()


def has_locator(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    has_source = any(
        item.get(key) not in (None, "", [], {})
        for key in ("source_id", "source_ids")
    )
    has_position = any(
        item.get(key) not in (None, "", [], {})
        for key in (
            "page",
            "paragraph_id",
            "block_id",
            "char_start",
            "char_end",
            "locator",
            "bbox",
            "table_id",
        )
    )
    return has_source and has_position


def load_block_corpus(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and isinstance(row.get("text"), str):
            rows.append(row)
    return rows


def block_text(block: dict[str, Any]) -> str:
    return " ".join(str(block.get("text") or "").split())


def block_sha256(block: dict[str, Any]) -> str:
    return hashlib.sha256(block_text(block).encode("utf-8")).hexdigest()


def locator_values_match(block: dict[str, Any], evidence: dict[str, Any]) -> bool:
    source_id = str(evidence.get("source_id") or "").strip()
    block_source = str(block.get("source_id") or "").strip()
    if source_id and block_source and source_id != block_source:
        return False
    for key in ("block_id", "paragraph_id", "page", "table_id"):
        expected = evidence.get(key)
        if expected not in (None, "", [], {}):
            if str(block.get(key) or "").strip() != str(expected).strip():
                return False
    return True


def verify_quote_span(
    evidence: dict[str, Any],
    corpus: list[dict[str, Any]],
) -> tuple[bool, bool, list[str]]:
    """Return (quote_ok, span_ok, errors) for the supplied evidence."""
    quote = str(evidence.get("quote") or "")
    if not corpus:
        return True, False, []
    candidates = [block for block in corpus if locator_values_match(block, evidence)]
    if not candidates:
        return False, False, ["quote_block_not_found"]

    errors: list[str] = []
    quote_ok = False
    span_ok = False
    start = evidence.get("char_start")
    end = evidence.get("char_end")
    has_start = start not in (None, "")
    has_end = end not in (None, "")
    if has_start != has_end:
        errors.append("char_span_requires_both_offsets")
    for block in candidates:
        text = block_text(block)
        expected_hash = str(evidence.get("block_text_sha256") or "").strip()
        if expected_hash and expected_hash != block_sha256(block):
            continue
        if has_start and has_end:
            try:
                start_int = int(start)
                end_int = int(end)
            except (TypeError, ValueError):
                errors.append("char_span_offsets_must_be_integers")
                continue
            if start_int < 0 or end_int <= start_int or end_int > len(text):
                errors.append("char_span_out_of_bounds")
                continue
            span_ok = True
            if text[start_int:end_int] == quote:
                quote_ok = True
                break
        elif quote and quote in text:
            quote_ok = True
            break
    if not quote_ok and "quote_not_exact_at_char_span" not in errors:
        errors.append("quote_not_exact_at_char_span")
    return quote_ok, span_ok, errors


def source_ids(result: dict[str, Any]) -> set[str]:
    return {
        str(source.get("source_id"))
        for source in result.get("sources", [])
        if isinstance(source, dict) and source.get("source_id")
    }


def audit(
    result: dict[str, Any],
    corpus: list[str],
    relations: set[str],
    max_quote_chars: int,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    rows = result.get("nanopublications")
    if not isinstance(rows, list) or not rows:
        errors.append("nanopublications_missing_or_empty")
        rows = []

    known_sources = source_ids(result)
    source_rows = [
        source for source in result.get("sources", []) if isinstance(source, dict)
    ]
    source_id_counts = Counter(
        str(source.get("source_id"))
        for source in source_rows
        if source.get("source_id")
    )
    duplicate_sources = sorted(
        key for key, count in source_id_counts.items() if count > 1
    )
    if duplicate_sources:
        errors.append("duplicate_source_ids:" + ",".join(duplicate_sources))
    hash_complete_sources = 0
    for source in source_rows:
        content_hash = str(source.get("content_sha256") or "").strip()
        extracted_hash = str(source.get("extracted_text_sha256") or "").strip()
        if content_hash and extracted_hash:
            hash_complete_sources += 1
        else:
            warnings.append(
                f"source:{source.get('source_id')}:content_or_extracted_hash_missing"
            )

    signatures: list[tuple[str, str, str]] = []
    ids: list[str] = []
    relation_counts: Counter[str] = Counter()
    evidence_types: Counter[str] = Counter()
    exact_span_rows = 0
    block_hash_rows = 0
    semantic_support_unchecked = 0

    for index, row in enumerate(rows):
        prefix = f"nanopublications[{index}]"
        if not isinstance(row, dict):
            errors.append(f"{prefix}:not_an_object")
            continue

        local_id = str(row.get("local_id") or "").strip()
        if not local_id:
            errors.append(f"{prefix}:local_id_missing")
        else:
            ids.append(local_id)

        assertion = row.get("assertion")
        if not isinstance(assertion, dict):
            errors.append(f"{prefix}:assertion_not_object")
            assertion = {}

        subject = text_value(assertion.get("subject"))
        predicate = text_value(assertion.get("predicate"))
        obj = text_value(assertion.get("object"))
        if not subject or not predicate or not obj:
            errors.append(f"{prefix}:subject_predicate_object_required")

        assertion_text = " ".join((subject, predicate, obj))
        if len(assertion_text) > 350:
            warnings.append(f"{prefix}:assertion_long_review_atomicity")
        if COMPOUND_RE.search(assertion_text):
            warnings.append(f"{prefix}:possible_compound_assertion")

        conditions = assertion.get("conditions")
        if conditions is None:
            warnings.append(f"{prefix}:conditions_field_missing")
        elif not isinstance(conditions, list):
            errors.append(f"{prefix}:conditions_must_be_list")

        predicate_key = normalized(predicate).replace(" ", "_")
        relation_counts[predicate_key] += 1
        if predicate and predicate_key not in relations:
            warnings.append(f"{prefix}:predicate_not_in_controlled_vocabulary:{predicate_key}")

        evidence = row.get("evidence")
        if not has_locator(evidence) and not has_locator(row):
            errors.append(f"{prefix}:evidence_locator_missing")
        if not isinstance(evidence, dict):
            errors.append(f"{prefix}:evidence_not_object")
            evidence = {}

        quote = str(evidence.get("quote") or "").strip()
        if not quote:
            errors.append(f"{prefix}:verbatim_quote_missing")
        elif len(quote) > max_quote_chars:
            errors.append(f"{prefix}:quote_exceeds_minimal_span_limit")
        else:
            quote_ok, span_ok, span_errors = verify_quote_span(evidence, corpus)
            errors.extend(f"{prefix}:{error}" for error in span_errors)
            if corpus and not span_ok:
                errors.append(f"{prefix}:exact_char_span_required")
            if span_ok:
                exact_span_rows += 1
            block_hash = str(evidence.get("block_text_sha256") or "").strip()
            if corpus and not block_hash:
                errors.append(f"{prefix}:block_text_sha256_missing")
            elif block_hash:
                block_hash_rows += 1
            if not quote_ok:
                errors.append(f"{prefix}:quote_not_found_in_blocks")

        semantic_checked = evidence.get("semantic_support_checked")
        if not isinstance(semantic_checked, bool):
            errors.append(f"{prefix}:semantic_support_checked_must_be_boolean")
        elif semantic_checked:
            warnings.append(
                f"{prefix}:semantic_support_claimed_true_but_not_automatically_verified"
            )
        else:
            semantic_support_unchecked += 1

        evidence_type = str(evidence.get("evidence_type") or "").strip().lower()
        if evidence_type not in {"direct", "indirect", "inference", "visual"}:
            errors.append(f"{prefix}:evidence_type_invalid")
        evidence_types[evidence_type or "missing"] += 1

        evidence_source = str(evidence.get("source_id") or "").strip()
        if known_sources and evidence_source and evidence_source not in known_sources:
            errors.append(f"{prefix}:unknown_source_id:{evidence_source}")

        provenance = row.get("provenance")
        if not isinstance(provenance, dict):
            errors.append(f"{prefix}:provenance_missing")
            provenance = {}
        paper = provenance.get("paper")
        if isinstance(paper, dict):
            if not any(paper.get(key) for key in ("title", "doi", "paper_id")):
                errors.append(f"{prefix}:paper_identifier_missing")
        elif not paper:
            errors.append(f"{prefix}:paper_identifier_missing")
        if not provenance.get("authors"):
            warnings.append(f"{prefix}:authors_missing")
        if not provenance.get("version"):
            warnings.append(f"{prefix}:version_not_reported")

        confidence_basis = (
            row.get("confidence_basis")
            or assertion.get("confidence_basis")
            or row.get("quality_flags")
        )
        if not confidence_basis:
            warnings.append(f"{prefix}:confidence_or_quality_basis_missing")

        signatures.append(
            (
                normalized(subject),
                predicate_key,
                normalized(obj),
            )
        )

    duplicate_ids = sorted(key for key, count in Counter(ids).items() if count > 1)
    if duplicate_ids:
        errors.append("duplicate_local_ids:" + ",".join(duplicate_ids))

    duplicate_assertions = [
        hashlib.sha256("\0".join(signature).encode("utf-8")).hexdigest()[:16]
        for signature, count in Counter(signatures).items()
        if count > 1
    ]
    if duplicate_assertions:
        warnings.append(
            "possible_duplicate_assertions:" + ",".join(sorted(duplicate_assertions))
        )

    if corpus:
        warnings.append("semantic_evidence_support_still_requires_source_review")
    else:
        warnings.append("block_corpus_not_supplied_quote_substring_not_checked")

    return {
        "status": "passed" if not errors else "failed",
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "nanopublications": len(rows),
            "unique_local_ids": len(set(ids)),
            "relation_counts": dict(sorted(relation_counts.items())),
            "evidence_types": dict(sorted(evidence_types.items())),
            "quote_substring_checked": bool(corpus),
            "exact_char_span_rows": exact_span_rows,
            "block_hash_rows": block_hash_rows,
            "semantic_support_unchecked": semantic_support_unchecked,
            "sources_with_both_hashes": hash_complete_sources,
            "source_count": len(source_rows),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", default="/app/output/result.json")
    parser.add_argument(
        "--blocks",
        default="/app/work/evidence/blocks.jsonl",
        help="Optional extracted JSONL blocks used to verify verbatim quotes.",
    )
    parser.add_argument("--relations", help="Optional JSON list of approved predicates.")
    parser.add_argument("--max-quote-chars", type=int, default=500)
    parser.add_argument("--out", default="/app/output/nanopublication-audit.json")
    args = parser.parse_args()

    result_path = Path(args.result)
    blocks_path = Path(args.blocks) if args.blocks else None
    result = load_json(result_path)
    if not isinstance(result, dict):
        raise SystemExit("result.json must contain a JSON object")

    relations = set(DEFAULT_RELATIONS)
    if args.relations:
        relation_data = load_json(Path(args.relations))
        if not isinstance(relation_data, list):
            raise SystemExit("relations file must contain a JSON list")
        relations.update(str(value).strip().lower() for value in relation_data)

    report = audit(
        result,
        load_block_corpus(blocks_path),
        relations,
        args.max_quote_chars,
    )
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
