#!/usr/bin/env python3
"""Audit a related-work deliverable for grouping, traceability, and coverage."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


CITE_RE = re.compile(
    r"\[[0-9][0-9,;\-\s]*\]|\\cite[a-zA-Z]*\{[^}]+\}|"
    r"\([A-Z][A-Za-z'’-]+(?:\s+et\s+al\.)?,?\s+\d{4}[a-z]?\)"
)
GENERIC_OPENERS = (
    "has attracted increasing attention",
    "has received increasing attention",
    "in recent years",
    "recently, there has been",
    "plays an important role",
)
COMPARISON_CUES = (
    "compared with",
    "in contrast",
    "unlike",
    "whereas",
    "while",
    "conversely",
    "similarly",
    "both",
    "extends",
    "differs",
    "outperforms",
    "underperforms",
    "limited to",
    "fails to",
    "addresses",
)
ENUMERATION_RE = re.compile(
    r"(?:\bfirst\b[^.]*[.!]\s*|\b(?:second|third|next|finally)\b[^.]*[.!]\s*)",
    re.IGNORECASE,
)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def has_locator(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    source = any(
        item.get(key) not in (None, "", [], {})
        for key in ("source_id", "source_ids", "cite_key", "citation_key")
    )
    position = any(
        item.get(key) not in (None, "", [], {})
        for key in ("page", "paragraph_id", "locator", "quote", "evidence")
    )
    if source and position:
        return True
    for key in ("evidence", "source", "locator"):
        child = item.get(key)
        if isinstance(child, dict) and has_locator(child):
            return True
        if isinstance(child, list) and any(has_locator(entry) for entry in child):
            return True
    return False


def item_id(item: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = item.get(key)
        if isinstance(value, (str, int)) and str(value).strip():
            return str(value).strip()
    return None


def matrix_dimensions(row: dict[str, Any]) -> set[str]:
    dimensions: set[str] = set()
    nested = row.get("dimensions")
    if isinstance(nested, dict):
        dimensions.update(
            str(key)
            for key, value in nested.items()
            if value not in (None, "", [], {})
        )
    for key in ("problem", "method", "data", "evaluation", "result", "limitation"):
        if row.get(key) not in (None, "", [], {}):
            dimensions.add(key)
    return dimensions


def citation_markers(text: str) -> list[str]:
    return [match.group(0) for match in CITE_RE.finditer(text)]


def citation_keys(markers: list[str]) -> set[str]:
    keys: set[str] = set()
    for marker in markers:
        if marker.startswith("["):
            keys.update(
                part.strip()
                for part in re.split(r"[,;]", marker.strip("[]"))
                if part.strip()
            )
        elif marker.startswith("\\cite"):
            inner = marker.split("{", 1)[-1].rstrip("}")
            keys.update(part.strip() for part in inner.split(",") if part.strip())
        else:
            keys.add(marker)
    return keys


def prose_paragraphs(text: str) -> list[str]:
    return [
        re.sub(r"\s+", " ", paragraph).strip()
        for paragraph in re.split(r"\n\s*\n", text)
        if paragraph.strip()
    ]


def audit(result: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    required = (
        "background",
        "related_work",
        "comparison_matrix",
        "research_gap",
        "contributions",
        "claim_evidence_map",
        "citation_map",
        "sources",
        "uncertainty",
        "change_records",
    )
    for field in required:
        if field not in result:
            errors.append(f"required_field_missing:{field}")

    background = result.get("background")
    related = result.get("related_work")
    if not nonempty_text(background):
        errors.append("background_prose_missing")
    if not nonempty_text(related):
        errors.append("related_work_prose_missing")
    prose = " ".join(
        str(value) for value in (background, related) if isinstance(value, str)
    ).lower()
    for opener in GENERIC_OPENERS:
        if opener in prose:
            warnings.append(f"generic_background_opener:{opener.replace(' ', '_')}")

    paragraph_audit = []
    for index, paragraph in enumerate(prose_paragraphs(str(related or "")), start=1):
        markers = citation_markers(paragraph)
        keys = citation_keys(markers)
        words = len(re.findall(r"\b\w+\b", paragraph))
        has_comparison = any(cue in paragraph.casefold() for cue in COMPARISON_CUES)
        paragraph_audit.append(
            {
                "paragraph": index,
                "word_count": words,
                "citation_markers": markers,
                "cited_works": sorted(keys),
                "comparison_language": has_comparison,
                "pairwise_comparison": len(keys) >= 2 and has_comparison,
            }
        )
        if words >= 35 and not markers:
            errors.append(
                f"related_work_paragraph_{index}:uncited_substantive_paragraph"
            )
        elif words >= 60 and len(keys) < 2:
            warnings.append(
                f"related_work_paragraph_{index}:fewer_than_two_cited_works"
            )
        if words >= 35 and not has_comparison:
            warnings.append(
                f"related_work_paragraph_{index}:comparison_language_missing"
            )
    if related and ENUMERATION_RE.search(str(related)):
        warnings.append("related_work:possible_sequential_paper_summary")

    matrix = result.get("comparison_matrix")
    if not isinstance(matrix, list) or not matrix:
        errors.append("comparison_matrix_missing_or_empty")
        matrix = []
    work_ids: list[str] = []
    groups: list[str] = []
    dimension_counts: Counter[str] = Counter()
    for index, row in enumerate(matrix):
        prefix = f"comparison_matrix[{index}]"
        if not isinstance(row, dict):
            errors.append(f"{prefix}:not_an_object")
            continue
        work = item_id(row, ("work_id", "paper_id", "source_id", "citation_key"))
        if work:
            work_ids.append(work)
        else:
            errors.append(f"{prefix}:work_id_missing")
        if not has_locator(row):
            errors.append(f"{prefix}:source_locator_missing")
        group = item_id(row, ("group", "cluster", "theme", "route"))
        if group:
            groups.append(group)
        else:
            warnings.append(f"{prefix}:comparison_group_missing")
        dimensions = matrix_dimensions(row)
        dimension_counts.update(dimensions)
        for key in ("method", "evaluation", "limitation"):
            if key not in dimensions:
                warnings.append(f"{prefix}:comparison_dimension_missing:{key}")

    if len(matrix) >= 3 and len(set(groups)) < 2:
        errors.append("comparison_matrix_not_grouped")
    duplicate_works = sorted(
        key for key, count in Counter(work_ids).items() if count > 1
    )
    if duplicate_works:
        warnings.append("duplicate_work_rows:" + ",".join(duplicate_works))

    gaps = result.get("research_gap")
    if not isinstance(gaps, list) or not gaps:
        errors.append("research_gap_missing_or_empty")
        gaps = []
    for index, gap in enumerate(gaps):
        prefix = f"research_gap[{index}]"
        if not isinstance(gap, dict):
            errors.append(f"{prefix}:must_be_object_with_basis")
            continue
        if not any(nonempty_text(gap.get(key)) for key in ("gap", "text", "claim")):
            errors.append(f"{prefix}:gap_text_missing")
        if not has_locator(gap):
            errors.append(f"{prefix}:gap_basis_source_locator_missing")
        if not gap.get("derived_from") and not gap.get("basis") and not gap.get("evidence"):
            errors.append(f"{prefix}:derivation_links_missing")

    contributions = result.get("contributions")
    if not isinstance(contributions, list) or not contributions:
        errors.append("contributions_missing_or_empty")
        contributions = []
    contribution_ids: set[str] = set()
    for index, contribution in enumerate(contributions):
        prefix = f"contributions[{index}]"
        if not isinstance(contribution, dict):
            errors.append(f"{prefix}:must_be_object_with_evidence")
            continue
        cid = item_id(contribution, ("contribution_id", "id"))
        if cid:
            contribution_ids.add(cid)
        if not any(
            nonempty_text(contribution.get(key))
            for key in ("claim", "text", "contribution")
        ):
            errors.append(f"{prefix}:claim_text_missing")
        if not has_locator(contribution):
            errors.append(f"{prefix}:source_locator_missing")
        if not any(
            contribution.get(key)
            for key in ("method_anchor", "section", "figure", "table", "result")
        ):
            warnings.append(f"{prefix}:manuscript_result_anchor_missing")

    claim_map = result.get("claim_evidence_map")
    if not isinstance(claim_map, list) or not claim_map:
        errors.append("claim_evidence_map_missing_or_empty")
        claim_map = []
    for index, row in enumerate(claim_map):
        prefix = f"claim_evidence_map[{index}]"
        if not isinstance(row, dict):
            errors.append(f"{prefix}:not_an_object")
            continue
        if not has_locator(row):
            errors.append(f"{prefix}:source_locator_missing")
        support = str(row.get("support") or row.get("relation") or "").lower()
        if support not in {"supports", "partial", "contradicts", "context"}:
            warnings.append(f"{prefix}:support_classification_missing")
        cid = item_id(row, ("contribution_id", "claim_id"))
        if cid and contribution_ids and cid not in contribution_ids:
            warnings.append(f"{prefix}:contribution_id_not_in_contributions:{cid}")

    citation_map = result.get("citation_map")
    if not isinstance(citation_map, list) or not citation_map:
        errors.append("citation_map_missing_or_empty")
        citation_map = []
    mapped_markers = {
        str(row.get(key))
        for row in citation_map
        if isinstance(row, dict)
        for key in ("marker", "citation", "cite_key", "citation_key")
        if row.get(key)
    }
    manuscript_markers = citation_markers(
        " ".join((str(background or ""), str(related or "")))
    )
    if manuscript_markers and not mapped_markers:
        errors.append("citation_markers_not_mapped")

    sources = result.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("sources_missing_or_empty")
        sources = []
    source_ids = set()
    for index, source in enumerate(sources):
        prefix = f"sources[{index}]"
        if not isinstance(source, dict):
            errors.append(f"{prefix}:not_an_object")
            continue
        sid = source.get("source_id")
        if not sid:
            errors.append(f"{prefix}:source_id_missing")
        else:
            source_ids.add(str(sid))
        if not source.get("title"):
            warnings.append(f"{prefix}:title_missing")
        if not source.get("year"):
            warnings.append(f"{prefix}:year_missing")

    return {
        "status": "passed" if not errors else "failed",
        "errors": errors,
        "warnings": warnings,
        "paragraph_audit": paragraph_audit,
        "summary": {
            "matrix_rows": len(matrix),
            "works": len(set(work_ids)),
            "groups": len(set(groups)),
            "gap_rows": len(gaps),
            "contributions": len(contributions),
            "claim_evidence_rows": len(claim_map),
            "citation_markers_in_prose": len(manuscript_markers),
            "mapped_citation_markers": len(mapped_markers),
            "sources": len(source_ids or sources),
            "related_work_paragraphs": len(paragraph_audit),
            "paragraphs_with_citations": sum(
                bool(row["citation_markers"]) for row in paragraph_audit
            ),
            "paragraphs_with_comparison_language": sum(
                bool(row["comparison_language"]) for row in paragraph_audit
            ),
            "pairwise_comparison_paragraphs": sum(
                bool(row["pairwise_comparison"]) for row in paragraph_audit
            ),
            "dimension_coverage": dict(sorted(dimension_counts.items())),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", default="/app/output/result.json")
    parser.add_argument("--out", default="/app/output/related-work-audit.json")
    args = parser.parse_args()

    result = load_json(Path(args.result))
    if not isinstance(result, dict):
        raise SystemExit("result.json must contain a JSON object")
    report = audit(result)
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
