#!/usr/bin/env python3
"""Audit section-aligned notes, fixed paper-card fields, and evidence anchors."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


CARD_FIELDS = (
    "research_question", "data_material", "methods_and_conditions",
    "main_findings", "conclusions", "limitations", "assumptions",
    "terms", "contributions", "reported_metrics",
)
SECTION_FIELDS = ("purpose", "method_or_argument", "results", "conclusion", "link", "anchors")
RESOLVED_STATUSES = {"reported", "summary", "extractive", "not_reported", "cannot_determine", "not_applicable"}
LOCATOR_KEYS = ("source_id", "page", "paragraph_id", "block_id", "bbox", "locator")
STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "were", "was", "are", "has", "have", "into", "about", "using", "used", "their", "our", "study", "paper"}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def has_locator(item: dict[str, Any]) -> bool:
    return any(item.get(key) not in (None, "", [], {}) for key in LOCATOR_KEYS)


def value_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return " ".join(value_text(item) for item in value).strip()
    if isinstance(value, dict):
        for key in ("summary", "text", "value", "content", "claim", "description"):
            if value.get(key) not in (None, "", [], {}):
                return value_text(value[key])
        return ""
    return ""


def value_status(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("status") or value.get("state") or "").lower()
    text = value_text(value).lower()
    if text in {"not_reported", "cannot_determine", "not_applicable"}:
        return text
    return "reported" if text else "missing"


def evidence_rows(value: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if value.get("evidence") not in (None, "", [], {}):
            rows.extend(evidence_rows(value["evidence"]))
        if value.get("anchors") not in (None, "", [], {}) and value.get("evidence") in (None, "", [], {}):
            rows.extend(evidence_rows(value["anchors"]))
        if has_locator(value) and (value.get("quote") or value.get("source_excerpt")):
            rows.append(value)
    elif isinstance(value, list):
        for item in value:
            rows.extend(evidence_rows(item))
    return rows


def block_index(blocks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(block.get("block_id")): block for block in blocks if block.get("block_id")}


def row_anchor_valid(item: dict[str, Any], blocks_by_id: dict[str, dict[str, Any]]) -> tuple[bool, str]:
    if not has_locator(item):
        return False, "missing_locator"
    quote = norm(str(item.get("quote") or item.get("source_excerpt") or ""))
    if not quote:
        return False, "missing_verbatim_quote"
    block_id = str(item.get("block_id") or "")
    block = blocks_by_id.get(block_id)
    if block is not None:
        source = norm(str(block.get("text") or ""))
        if quote not in source:
            return False, "quote_not_found_in_block"
        page = item.get("page")
        if page not in (None, "") and block.get("page") not in (None, "") and str(page) != str(block.get("page")):
            return False, "page_block_mismatch"
    return True, "exact"


def outline_from_blocks(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    outline: list[dict[str, Any]] = []
    for block in blocks:
        if block.get("kind") != "heading":
            continue
        title = norm(str(block.get("text") or ""))
        if not title:
            continue
        outline.append({
            "section_id": f"S{len(outline) + 1:02d}",
            "section_index": len(outline) + 1,
            "title": title,
            "source_id": block.get("source_id"),
            "page": block.get("page"),
            "block_id": block.get("block_id"),
        })
    return outline


def audit_notes_result(result: dict[str, Any], blocks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    blocks = blocks or []
    blocks_by_id = block_index(blocks)
    section_notes = result.get("section_notes")
    if not isinstance(section_notes, list):
        section_notes = result.get("sections") if isinstance(result.get("sections"), list) else []
    section_notes = [row for row in section_notes if isinstance(row, dict)]
    paper_card = result.get("paper_card") if isinstance(result.get("paper_card"), dict) else {}
    source_outline = outline_from_blocks(blocks)
    if not source_outline and isinstance(result.get("source_outline"), list):
        source_outline = [row for row in result["source_outline"] if isinstance(row, dict)]
    issues: list[dict[str, Any]] = []
    referenced_blocks: set[str] = set()
    valid_quotes = 0
    unresolved = 0

    card_rows: dict[str, dict[str, Any]] = {}
    for field in CARD_FIELDS:
        value = paper_card.get(field)
        status = value_status(value)
        evidence = evidence_rows(value)
        if not evidence and isinstance(paper_card.get("evidence"), dict):
            evidence = evidence_rows(paper_card["evidence"].get(field))
        evidence_valid = any(row_anchor_valid(item, blocks_by_id)[0] for item in evidence)
        for item in evidence:
            block_id = str(item.get("block_id") or "")
            if block_id:
                referenced_blocks.add(block_id)
            ok, reason = row_anchor_valid(item, blocks_by_id)
            if ok:
                valid_quotes += 1
            else:
                unresolved += 1
                issues.append({"kind": "unresolved_card_anchor", "field": field, "reason": reason})
        if status == "missing":
            issues.append({"kind": "card_field_missing", "field": field})
        elif status not in RESOLVED_STATUSES:
            issues.append({"kind": "card_field_status_unclassified", "field": field, "status": status})
        elif status == "reported" and not evidence_valid:
            issues.append({"kind": "card_field_without_evidence", "field": field})
        card_rows[field] = {"status": status, "text": value_text(value), "evidence_valid": evidence_valid, "evidence_count": len(evidence)}

    section_ids: list[str] = []
    section_order: list[int] = []
    section_field_coverage = 0
    expected_fields = len(section_notes) * len(SECTION_FIELDS)
    anchored_fields = 0
    substantive_fields = 0
    note_titles: list[str] = []
    for index, note in enumerate(section_notes, start=1):
        section_id = str(note.get("section_id") or note.get("id") or f"S{index:02d}")
        section_ids.append(section_id)
        title = norm(str(note.get("section_title") or note.get("title") or ""))
        note_titles.append(title)
        order = note.get("section_index", note.get("order", index))
        try:
            section_order.append(int(order))
        except (TypeError, ValueError):
            section_order.append(index)
        note_evidence = evidence_rows(note.get("evidence")) or evidence_rows(note.get("anchors"))
        note_evidence_valid = False
        for item in note_evidence:
            block_id = str(item.get("block_id") or "")
            if block_id:
                referenced_blocks.add(block_id)
            ok, reason = row_anchor_valid(item, blocks_by_id)
            if ok:
                note_evidence_valid = True
                valid_quotes += 1
            else:
                unresolved += 1
                issues.append({"kind": "unresolved_section_anchor", "section_id": section_id, "reason": reason})
        for field in SECTION_FIELDS:
            value = note.get(field)
            status = value_status(value)
            if status == "missing":
                issues.append({"kind": "section_field_missing", "section_id": section_id, "field": field})
                continue
            section_field_coverage += 1
            field_evidence = evidence_rows(value)
            field_valid = any(row_anchor_valid(item, blocks_by_id)[0] for item in field_evidence)
            for item in field_evidence:
                block_id = str(item.get("block_id") or "")
                if block_id:
                    referenced_blocks.add(block_id)
            if field != "anchors" and status in {"reported", "summary", "extractive"}:
                substantive_fields += 1
                if field_valid or note_evidence_valid:
                    anchored_fields += 1
                else:
                    issues.append({"kind": "section_field_without_evidence", "section_id": section_id, "field": field})
    if len(section_ids) != len(set(section_ids)):
        issues.append({"kind": "duplicate_section_ids"})
    order_ok = section_order == sorted(section_order)
    if not order_ok:
        issues.append({"kind": "section_notes_out_of_order", "order": section_order})

    expected_by_title = [norm(str(row.get("title") or "")) for row in source_outline]
    outline_coverage = 1.0 if not expected_by_title else sum(1 for title in expected_by_title if title in note_titles) / len(expected_by_title)
    paragraph_blocks = [block for block in blocks if block.get("kind") in {"paragraph", "abstract", "caption"}]
    paragraph_coverage = len(referenced_blocks & {str(block.get("block_id")) for block in paragraph_blocks if block.get("block_id")}) / max(1, len(paragraph_blocks))
    note_evidence_coverage = anchored_fields / max(1, substantive_fields)

    knowledge_notes = result.get("knowledge_notes") if isinstance(result.get("knowledge_notes"), list) else []
    knowledge_seen: set[str] = set()
    for index, note in enumerate(knowledge_notes, start=1):
        if not isinstance(note, dict):
            issues.append({"kind": "knowledge_note_not_object", "index": index})
            continue
        identifier = str(note.get("note_id") or note.get("knowledge_id") or note.get("id") or "")
        signature = norm(value_text(note)).lower()
        if not identifier or signature in knowledge_seen:
            issues.append({"kind": "knowledge_note_duplicate_or_id_missing", "index": index})
        knowledge_seen.add(signature)
        if not evidence_rows(note) and not evidence_rows(note.get("anchors")):
            issues.append({"kind": "knowledge_note_without_evidence", "index": index})

    summary = {
        "paper_card_fields_present": sum(1 for row in card_rows.values() if row["status"] != "missing"),
        "paper_card_fields_total": len(CARD_FIELDS),
        "card_fields_with_evidence": sum(1 for row in card_rows.values() if row["status"] != "reported" or row["evidence_valid"]),
        "section_notes": len(section_notes),
        "section_fields_present": section_field_coverage,
        "section_fields_total": expected_fields,
        "outline_coverage": round(outline_coverage, 4),
        "paragraph_coverage": round(paragraph_coverage, 4),
        "evidence_link_coverage": round(note_evidence_coverage, 4),
        "valid_quotes": valid_quotes,
        "unresolved_anchors": unresolved,
        "knowledge_notes": len(knowledge_notes),
        "issue_count": len(issues),
    }
    requirements = {
        "paper_card_fields_complete": all(row["status"] != "missing" for row in card_rows.values()),
        "reported_card_fields_have_evidence": all(row["status"] != "reported" or row["evidence_valid"] for row in card_rows.values()),
        "section_notes_present": bool(section_notes),
        "section_fields_complete": section_field_coverage == expected_fields and expected_fields > 0,
        "section_order_matches_outline": order_ok,
        "outline_coverage_complete": outline_coverage >= 0.90,
        "strong_evidence_link_coverage": note_evidence_coverage >= 0.90,
        "no_unresolved_anchors": unresolved == 0,
        "knowledge_notes_searchable": bool(knowledge_notes) and not any(issue["kind"].startswith("knowledge_note") for issue in issues),
    }
    missing = [name for name, passed in requirements.items() if not passed]
    if not blocks and not section_notes:
        state = "unable"
    else:
        state = "partial" if missing else "success"
    return {"state": state, "requirements": requirements, "missing": missing, "summary": summary, "issues": issues[:500], "card_fields": card_rows, "source_outline": source_outline}


def apply_audit(result: dict[str, Any], blocks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    report = audit_notes_result(result, blocks)
    result["notes_audit"] = report
    result["quality_checks"] = [report["summary"]]
    if report["summary"]["unresolved_anchors"]:
        result.setdefault("uncertainty", []).append({"kind": "unresolved_note_anchors", "count": report["summary"]["unresolved_anchors"], "detail": "Repair or explicitly remove unsupported notes before claiming success."})
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--blocks", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--write-result", action="store_true")
    args = parser.parse_args()
    result = json.loads(args.result.read_text(encoding="utf-8-sig"))
    blocks: list[dict[str, Any]] = []
    if args.blocks and args.blocks.exists():
        for line in args.blocks.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                value = json.loads(line)
                if isinstance(value, dict):
                    blocks.append(value)
    report = apply_audit(result, blocks)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.write_result:
        args.result.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"state": report["state"], "missing": report["missing"], **report["summary"]}, ensure_ascii=False, indent=2))
    return 0 if report["state"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
