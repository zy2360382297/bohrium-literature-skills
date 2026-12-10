#!/usr/bin/env python3
"""Build chapter-aligned paper notes whose claims resolve to source blocks."""

from __future__ import annotations

import re
from typing import Any

from audit_notes import apply_audit


SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])")
NUMBER_RE = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?![\w.])")
VERBATIM_LIMIT = 600
RESULT_CUES = (
    "result", "we find", "we show", "we observed", "we observe",
    "our analysis", "measurement", "conclusion", "we conclude",
    "indicates", "suggests", "demonstrates", "significantly",
)
METHOD_CUES = (
    "method", "experiment", "dataset", "corpus", "sample", "participant",
    "model", "algorithm", "protocol", "procedure", "analysis", "condition",
    "trained", "evaluated", "measured", "simulation",
)
QUESTION_CUES = (
    "research question", "objective", "aim", "purpose", "we investigate",
    "we examine", "this study investigates", "this paper investigates",
)
LIMITATION_CUES = (
    "limitation", "limited", "however", "future work", "remain",
    "unresolved", "not evaluated", "not tested",
)
ASSUMPTION_CUES = ("assum", "premise", "presuppos", "given that")
CONTRIBUTION_CUES = (
    "we propose", "we present", "we introduce", "we develop", "we designed",
    "we provide", "our method", "our approach", "contribution",
)
CONCLUSION_CUES = (
    "in conclusion", "we conclude", "conclusion", "overall", "in summary",
)


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def sentences(text: str) -> list[str]:
    return [norm(item) for item in SENTENCE_RE.split(norm(text)) if norm(item)]


def locator(block: dict[str, Any]) -> dict[str, Any]:
    row = {
        "source_id": block.get("source_id"),
        "page": block.get("page"),
        "paragraph_id": block.get("paragraph_id"),
        "block_id": block.get("block_id"),
    }
    if not any(row[key] for key in ("page", "paragraph_id", "block_id")):
        row["locator"] = block.get("locator") or "source"
    return {key: value for key, value in row.items() if value not in (None, "")}


def quote_text(text: str, limit: int = VERBATIM_LIMIT) -> str:
    compact = norm(text)
    if len(compact) <= limit:
        return compact
    cut = compact[:limit]
    boundary = max(cut.rfind(". "), cut.rfind("; "), cut.rfind("? "))
    return cut[: boundary + 1] if boundary > limit // 2 else cut.rstrip()


def evidence(block: dict[str, Any], text: str | None = None) -> dict[str, Any]:
    return {**locator(block), "quote": quote_text(text or str(block.get("text") or ""))}


def reported(text: str, rows: list[dict[str, Any]], status: str = "reported") -> dict[str, Any]:
    return {
        "status": status,
        "summary": norm(text),
        "quote": rows[0]["quote"] if rows else "",
        "evidence": rows,
    }


def unavailable(status: str = "not_reported", detail: str = "Not reported in the supplied source blocks.") -> dict[str, Any]:
    return {"status": status, "summary": detail, "quote": "", "evidence": []}


def content_blocks(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        block for block in blocks
        if block.get("kind") in {"paragraph", "abstract", "caption", "conclusion", "result"}
        and len(norm(str(block.get("text") or ""))) >= 20
    ]


def matching_sentence(rows: list[tuple[dict[str, Any], str]], cues: tuple[str, ...]) -> tuple[dict[str, Any], str] | None:
    for block, sentence in rows:
        if any(cue in sentence.lower() for cue in cues):
            return block, sentence
    return None


def first_under_titles(rows: list[tuple[dict[str, Any], str]], titles: tuple[str, ...]) -> tuple[dict[str, Any], str] | None:
    for block, sentence in rows:
        title = norm(str(block.get("section_title") or "")).lower()
        if any(name in title for name in titles):
            return block, sentence
    return None


def card_field(rows: list[tuple[dict[str, Any], str]], cues: tuple[str, ...], titles: tuple[str, ...] = (), *, extra_predicate: Any = None) -> dict[str, Any]:
    candidates = [
        (block, sentence) for block, sentence in rows
        if (not cues or any(cue in sentence.lower() for cue in cues))
        and (extra_predicate is None or extra_predicate(sentence))
    ]
    if not candidates:
        titled = first_under_titles(rows, titles)
        candidates = [titled] if titled else []
    if not candidates:
        return unavailable()
    block, sentence = candidates[0]
    return reported(sentence, [evidence(block, sentence)])


def section_groups(blocks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    groups: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for block in blocks:
        if block.get("kind") == "heading" and norm(str(block.get("text") or "")):
            current = {"heading": block, "title": norm(str(block.get("text") or "")), "blocks": []}
            groups.append(current)
        elif current is not None:
            current["blocks"].append(block)
        elif content_blocks([block]):
            if not groups or groups[0].get("derived") is not True:
                groups.insert(0, {"heading": None, "title": "Front matter", "blocks": [], "derived": True})
            groups[0]["blocks"].append(block)
    if not groups:
        pages: dict[str, list[dict[str, Any]]] = {}
        for block in content_blocks(blocks):
            key = str(block.get("page") or block.get("source_id") or "source")
            pages.setdefault(key, []).append(block)
        groups = [
            {"heading": rows[0], "title": f"Source section on page {key}", "blocks": rows, "derived": True}
            for key, rows in pages.items()
        ]
    outline = [
        {"section_id": f"S{index:02d}", "section_index": index, "title": group["title"], **locator(group["heading"] or {})}
        for index, group in enumerate(groups, start=1) if not group.get("derived")
    ]
    return groups, outline


def section_anchor(group: dict[str, Any]) -> dict[str, Any]:
    heading = group.get("heading") or {}
    return evidence(heading, group["title"]) if heading else {}


def section_note(group: dict[str, Any], index: int, total: int) -> dict[str, Any]:
    heading = group.get("heading") or {}
    rows = [(block, sentence) for block in group["blocks"] for sentence in sentences(str(block.get("text") or ""))]
    anchor = section_anchor(group)
    anchors = [anchor] if anchor else []
    link_text = f"Section {index} of {total} in source order."
    if index > 1:
        link_text += " It follows the preceding section."
    if index < total:
        link_text += " It precedes the next section."
    link_evidence = [anchor] if anchor else []

    def field_value(cues: tuple[str, ...], fallback_status: str = "extractive") -> dict[str, Any]:
        match = matching_sentence(rows, cues)
        if match:
            block, sentence = match
            return reported(sentence, [evidence(block, sentence)])
        if rows:
            block, sentence = rows[0]
            return reported(f"Extractive section note: {sentence}", [evidence(block, sentence)], fallback_status)
        if anchor:
            return reported(f"Supplied heading: {group['title']}. No body text was available.", link_evidence, "extractive")
        return unavailable("cannot_determine")

    purpose = field_value(("purpose", "aim", "objective", "this section", "we investigate", "we examine"))
    method = field_value(METHOD_CUES + ("argument", "because", "therefore", "evidence"))
    all_text = norm(" ".join(sentence for _, sentence in rows)).lower()
    results = field_value(RESULT_CUES) if any(cue in all_text for cue in RESULT_CUES) else unavailable("not_reported", "No section-level result was explicitly reported.")
    conclusion = field_value(CONCLUSION_CUES) if any(cue in all_text for cue in CONCLUSION_CUES) else unavailable("not_reported", "No section-level author conclusion was explicitly reported.")
    return {
        "section_id": f"S{index:02d}", "section_index": index, "section_title": group["title"],
        "source_id": heading.get("source_id"), "page": heading.get("page"), "block_id": heading.get("block_id"),
        "purpose": purpose, "method_or_argument": method, "results": results, "conclusion": conclusion,
        "link": reported(link_text, link_evidence, "summary") if link_evidence else unavailable("not_applicable", "No heading locator was available for this derived section."),
        "anchors": {"status": "reported", "evidence": anchors} if anchors else unavailable("not_reported", "No section heading locator was available."),
        "evidence": anchors,
    }


def knowledge_rows(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    selected = []
    for block in content_blocks(blocks):
        for sentence in sentences(str(block.get("text") or "")):
            score = sum(cue in sentence.lower() for cue in RESULT_CUES)
            score += bool(NUMBER_RE.search(sentence))
            selected.append((score, block, sentence))
    selected.sort(key=lambda item: item[0], reverse=True)
    for score, block, sentence in selected:
        signature = sentence.lower()
        if score <= 0 or signature in seen:
            continue
        seen.add(signature)
        rows.append({
            "note_id": f"KN-{len(rows) + 1:03d}", "type": "finding" if NUMBER_RE.search(sentence) else "claim",
            "text": sentence, "quote": sentence, **locator(block), "confidence": "high" if score >= 2 else "medium",
        })
        if len(rows) >= 40:
            break
    return rows


def notes_markdown(card: dict[str, Any], notes: list[dict[str, Any]]) -> str:
    lines = ["# Structured paper notes", "", "## Paper card", ""]
    for field, value in card.items():
        if isinstance(value, dict) and "status" in value:
            lines.append(f"- **{field}** ({value['status']}): {value.get('summary') or ''}")
            for row in value.get("evidence", []):
                lines.append(f"  - Evidence: {row.get('quote', '')} ({row.get('source_id', '')} p.{row.get('page', '')} {row.get('block_id', '')})")
    lines.extend(["", "## Section notes", ""])
    for note in notes:
        lines.append(f"### {note['section_id']} {note['section_title']}")
        for field in ("purpose", "method_or_argument", "results", "conclusion", "link"):
            value = note.get(field, {})
            lines.append(f"- {field} ({value.get('status', 'missing')}): {value.get('summary') or ''}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_notes_profile(document: dict[str, Any], blocks: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    groups, outline = section_groups(blocks)
    rows = [(block, sentence) for block in content_blocks(blocks) for sentence in sentences(str(block.get("text") or ""))]
    paper_card = {
        "research_question": card_field(rows, QUESTION_CUES, ("abstract", "introduction")),
        "data_material": card_field(rows, ("dataset", "corpus", "sample", "participant", "material", "source data"), ("data", "method", "materials")),
        "methods_and_conditions": card_field(rows, METHOD_CUES, ("method", "experiment", "materials")),
        "main_findings": card_field(rows, RESULT_CUES, ("result", "finding", "discussion")),
        "conclusions": card_field(rows, CONCLUSION_CUES, ("conclusion", "discussion")),
        "limitations": card_field(rows, LIMITATION_CUES, ("limitation", "discussion")),
        "assumptions": card_field(rows, ASSUMPTION_CUES, ("method", "theory")),
        "terms": card_field(rows, (" is defined as ", " refers to ", " definition "), ("definition", "methods", "introduction")),
        "contributions": card_field(rows, CONTRIBUTION_CUES, ("abstract", "introduction")),
        "reported_metrics": card_field(rows, RESULT_CUES, ("result", "experiment", "evaluation"), extra_predicate=lambda text: bool(NUMBER_RE.search(text))),
    }
    notes = [section_note(group, index, len(groups)) for index, group in enumerate(groups, start=1)]
    knowledge = knowledge_rows(blocks)
    evidence_map = [
        {
            "claim_id": f"EM-{index:03d}", "note_id": note["note_id"], "text": note["text"], "quote": note["quote"],
            **{key: note[key] for key in ("source_id", "page", "paragraph_id", "block_id", "locator") if note.get(key) not in (None, "")},
        }
        for index, note in enumerate(knowledge, start=1)
    ]
    fields = {
        "paper_card": paper_card, "section_notes": notes, "knowledge_notes": knowledge,
        "evidence_map": evidence_map, "source_outline": outline,
        "outline_quality": "source_headings" if outline else "low_no_headings",
    }
    audit_result = {"paper_card": paper_card, "section_notes": notes, "knowledge_notes": knowledge, "source_outline": outline}
    report = apply_audit(audit_result, blocks)
    fields["notes_audit"] = report
    artifacts = {
        "paper-card.json": paper_card, "section-notes.json": notes, "notes.jsonl": knowledge,
        "evidence-map.jsonl": evidence_map, "notes-audit.json": report, "notes.md": notes_markdown(paper_card, notes),
    }
    return fields, artifacts
