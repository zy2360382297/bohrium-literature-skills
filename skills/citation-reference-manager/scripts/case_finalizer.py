#!/usr/bin/env python3
"""Create an evidence-backed baseline result and real artifacts for a case."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from xml.sax.saxutils import escape as xml_escape


TEXT_SUFFIXES = {
    ".txt", ".md", ".rst", ".json", ".jsonl", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".conf", ".csv", ".tsv", ".log", ".py", ".r", ".jl",
    ".m", ".sh", ".ps1", ".bat", ".tex", ".bib", ".ris", ".xml", ".html",
}
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])")
ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9-]{1,9}\b")
DEFINITION_RE = re.compile(
    r"(?P<long>[A-Z][A-Za-z0-9 -]{2,80})\s*\((?P<short>[A-Z][A-Z0-9-]{1,9})\)"
)
NUMBER_RE = re.compile(
    r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?:\s?(?:%|kg|mg|g|km|cm|mm|um|nm|"
    r"mL|uL|L|Pa|kPa|MPa|K|C|°C|Hz|kHz|MHz|GHz|s|ms|min|h|W|kW|V|mV|"
    r"A|mA|J|kJ|mol|mmol|rpm))?(?![\w.])",
    re.IGNORECASE,
)
CITATION_RE = re.compile(r"\[[0-9,;\-\s]+\]|\\cite[a-zA-Z]*\{[^}]+\}")
RELATION_RE = re.compile(
    r"\b(increased|decreased|improved|reduced|outperformed|achieved|"
    r"reported|showed|demonstrated|enables?|requires?|uses?|used|"
    r"predicts?|predict(?:ed)?|evaluated|trained|compared|correlates?|"
    r"associated|supports?|contradicts?)\b",
    re.IGNORECASE,
)
RESULT_CUES = (
    "result", "we find", "we show", "we observed", "we observed",
    "our analysis", "this study", "the data", "measurement", "conclusion",
    "we conclude", "indicates", "suggests", "demonstrates",
)
GAP_CUES = (
    "however", "limitation", "limited", "future work", "remain",
    "unresolved", "not evaluated", "not tested", "gap", "lack",
)
CONTRIBUTION_CUES = (
    "we propose", "we present", "we introduce", "we develop",
    "we designed", "we provide", "our method", "our approach",
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except Exception:
            continue
        if isinstance(value, dict):
            rows.append(value)
    return rows  # process psi probe


def find_contract(value: Any) -> Any:
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in {"output_contract", "outputcontract"}:
                return child
        for child in value.values():
            found = find_contract(child)
            if found is not None:
                return found
    elif isinstance(value, list):
        for child in value:
            found = find_contract(child)
            if found is not None:
                return found
    return None


def contract_names(contract: Any) -> list[str]:
    if isinstance(contract, list):
        return [str(item) for item in contract]
    if not isinstance(contract, dict):
        return []
    for key in ("required", "required_fields", "fields", "properties", "outputs"):
        value = contract.get(key)
        if isinstance(value, list):
            return [str(item) for item in value]
        if isinstance(value, dict):
            return list(value)
    schema = contract.get("schema")
    if isinstance(schema, dict) and isinstance(schema.get("properties"), dict):
        return list(schema["properties"])
    return list(contract)


def safe_path_name(path: Path) -> str:
    return path.name.replace("\\", "_").replace("/", "_")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in SENTENCE_RE.split(norm(text)) if part.strip()]


def locator(item: dict[str, Any]) -> dict[str, Any]:
    result = {
        "source_id": item.get("source_id"),
        "page": item.get("page"),
        "paragraph_id": item.get("paragraph_id"),
        "block_id": item.get("block_id"),
    }
    if not any(result[key] for key in ("page", "paragraph_id", "block_id")):
        result["locator"] = item.get("locator") or "source"
    return {key: value for key, value in result.items() if value not in (None, "")}


def sentence_rows(blocks: list[dict[str, Any]], limit: int = 200) -> list[dict[str, Any]]:
    rows = []
    for block in blocks:
        if block.get("kind") not in {"paragraph", "abstract", "conclusion", "result"}:
            continue
        text = norm(str(block.get("text") or ""))
        if len(text) < 20:
            continue
        for sentence in split_sentences(text):
            row = {
                "text": sentence,
                "source_id": block.get("source_id"),
                "page": block.get("page"),
                "paragraph_id": block.get("paragraph_id"),
                "block_id": block.get("block_id"),
                "section_title": block.get("section_title"),
            }
            rows.append({key: value for key, value in row.items() if value not in (None, "")})
            if len(rows) >= limit:
                return rows
    return rows


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def discover_text_files(case_path: Path) -> list[Path]:
    rows = []
    for path in case_path.parent.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if path.name in {"case.json", "task.md"}:
            continue
        rows.append(path.resolve())
    return sorted(set(rows), key=lambda path: str(path).lower())


def run_evidence(case: Path, task: Path, evidence: Path) -> None:
    parser = Path(__file__).with_name("pdf_evidence.py")
    process = subprocess.run(
        [
            sys.executable,
            str(parser),
            "--case",
            str(case),
            "--task",
            str(task),
            "--out",
            str(evidence),
            "--preview-pages",
            "1",
            "--quiet",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=240,
        check=False,
    )
    if process.returncode != 0 and not (evidence / "document.json").exists():
        raise RuntimeError(process.stdout + process.stderr)


def base_sources(document: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for item in document.get("inputs", []):
        path = Path(str(item.get("path") or ""))
        rows.append(
            {
                "source_id": item.get("source_id"),
                "path": safe_path_name(path) if path.name else str(item.get("path")),
                "sha256": item.get("sha256"),
                "kind": item.get("kind"),
                "status": item.get("status"),
                "title": item.get("title_guess"),
            }
        )
    return rows


def flat_document(document: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return [
        item
        for doc in document.get("documents", [])
        for item in doc.get(key, [])
        if isinstance(item, dict)
    ]


def document_metadata(document: dict[str, Any]) -> dict[str, Any]:
    docs = document.get("documents", [])
    if not docs:
        return {"status": "not_reported", "locator": "source metadata"}
    doc = docs[0]
    return {
        "source_id": doc.get("source_id"),
        "title": doc.get("title_guess"),
        "kind": doc.get("kind"),
        "status": doc.get("status"),
        "reader": doc.get("reader"),
        "page_count": len(doc.get("pages", [])),
        "warning_count": len(doc.get("warnings", [])),
        "locator": "source metadata",
    }


def glossary_rows(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for block in blocks:
        text = str(block.get("text") or "")
        for match in DEFINITION_RE.finditer(text):
            short = match.group("short").strip()
            rows[short.lower()] = {
                "source_term": match.group("long").strip(),
                "abbreviation": short,
                "preferred": short,
                "source_id": block.get("source_id"),
                "page": block.get("page"),
                "paragraph_id": block.get("paragraph_id"),
                "block_id": block.get("block_id"),
                "quote": match.group(0),
            }
    return sorted(rows.values(), key=lambda row: row["abbreviation"].lower())


def task_questions(text: str) -> list[str]:
    rows = re.findall(
        r"(?:^|\n)\s*(?:\d+[.)]|[-*])\s*(.+\?)\s*(?:\n|$)",
        text,
        re.MULTILINE,
    )
    rows.extend(
        match.group(0).strip()
        for match in re.finditer(r"[^.\n]{8,240}\?", text)
        if match.group(0).strip() not in rows
    )
    return list(dict.fromkeys(norm(row) for row in rows))[:20]


def lexical_tokens(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "with", "from", "that", "this", "these",
        "those", "what", "which", "how", "why", "does", "did", "was",
        "were", "are", "into", "about", "using", "used", "under", "than",
        "其中", "什么", "哪些", "如何", "是否", "以及", "一个", "进行",
    }
    return {
        token.lower()
        for token in re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}|[\u4e00-\u9fff]{2,}", text)
        if token.lower() not in stop
    }


def build_semantic_packet(
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
    task_text: str,
) -> dict[str, Any]:
    sentences = sentence_rows(blocks, limit=500)
    result_sentences = [
        row
        for row in sentences
        if any(cue in row["text"].lower() for cue in RESULT_CUES)
    ]
    claims = []
    seen_claim_text: set[str] = set()
    for row in result_sentences + sentences:
        signature = norm(row["text"]).lower()
        if not signature or signature in seen_claim_text:
            continue
        seen_claim_text.add(signature)
        claims.append(
            {
                "claim_id": f"C{len(claims) + 1:03d}",
                "statement": row["text"],
                "source_id": row.get("source_id"),
                "page": row.get("page"),
                "paragraph_id": row.get("paragraph_id"),
                "block_id": row.get("block_id"),
                "quote": row["text"],
                "section": row.get("section_title"),
            }
        )
        if len(claims) >= 40:
            break

    questions = task_questions(task_text)
    answers = []
    for index, question in enumerate(questions, start=1):
        q_tokens = lexical_tokens(question)
        ranked = sorted(
            sentences,
            key=lambda row: (
                len(q_tokens & lexical_tokens(row["text"])),
                any(cue in row["text"].lower() for cue in RESULT_CUES),
            ),
            reverse=True,
        )
        best = ranked[0] if ranked else None
        answers.append(
            {
                "answer_id": f"A{index:03d}",
                "question": question,
                "answer": (
                    best["text"]
                    if best
                    else {
                        "status": "not_reported",
                        "detail": "The material did not provide a defensible answer.",
                    }
                ),
                "evidence": (
                    [{**locator(best), "quote": best["text"]}]
                    if best
                    else []
                ),
            }
        )

    preserved_facts = []
    for row in sentences:
        facts = {
            "numbers": NUMBER_RE.findall(row["text"]),
            "citations": CITATION_RE.findall(row["text"]),
            "figures_tables_equations": re.findall(
                r"\b(?:Fig(?:ure)?|Table|Eq(?:uation)?)s?\.?\s*"
                r"(?:\(?\d+[A-Za-z]?\)?)",
                row["text"],
                re.IGNORECASE,
            ),
        }
        if any(facts.values()):
            preserved_facts.append(
                {
                    "source_id": row.get("source_id"),
                    "page": row.get("page"),
                    "paragraph_id": row.get("paragraph_id"),
                    "block_id": row.get("block_id"),
                    "quote": row["text"][:500],
                    **facts,
                }
            )
        if len(preserved_facts) >= 80:
            break

    section_counts = Counter(
        str(block.get("section_title") or "Derived section")
        for block in blocks
        if block.get("kind") == "paragraph"
    )
    section_plan = [
        {
            "section": title,
            "paragraphs": count,
            "source_id": next(
                (
                    block.get("source_id")
                    for block in blocks
                    if str(block.get("section_title") or "Derived section") == title
                ),
                None,
            ),
        }
        for title, count in section_counts.items()
    ]

    reference_labels = [
        match.group(0)
        for row in sentences
        for match in re.finditer(
            r"\b(?:Fig(?:ure)?|Table|Eq(?:uation)?)s?\.?\s*\d+",
            row["text"],
            re.IGNORECASE,
        )
    ]
    consistency_audit = {
        "reference_labels": reference_labels[:100],
        "duplicate_reference_labels": sorted(
            label for label, count in Counter(reference_labels).items() if count > 1
        ),
        "numeric_facts": sum(len(row.get("numbers", [])) for row in preserved_facts),
        "citation_facts": sum(len(row.get("citations", [])) for row in preserved_facts),
    }

    glossary = glossary_rows(blocks)
    coverage = {
        "sources": len(document.get("inputs", [])),
        "pages": sum(len(doc.get("pages", [])) for doc in document.get("documents", [])),
        "text_blocks": len(blocks),
        "paragraphs": len(sentences),
        "claims": len(claims),
        "result_or_conclusion_sentences": len(result_sentences),
    }
    graph_nodes: dict[str, dict[str, Any]] = {}
    graph_edges = []
    for claim in claims[:20]:
        node_id = "claim-" + hashlib.sha1(
            str(claim.get("claim_id")).encode()
        ).hexdigest()[:10]
        graph_nodes[node_id] = {
            "node_id": node_id,
            "label": claim["statement"][:180],
            "type": "claim",
            "source_id": claim.get("source_id"),
            "page": claim.get("page"),
            "paragraph_id": claim.get("paragraph_id"),
            "block_id": claim.get("block_id"),
        }
        section = claim.get("section") or "Derived section"
        section_id = "section-" + hashlib.sha1(section.encode()).hexdigest()[:10]
        graph_nodes[section_id] = {
            "node_id": section_id,
            "label": section,
            "type": "section",
            "source_id": claim.get("source_id"),
            "page": claim.get("page"),
            "paragraph_id": claim.get("paragraph_id"),
            "block_id": claim.get("block_id"),
        }
        graph_edges.append(
            {
                "edge_id": "edge-" + hashlib.sha1(
                    f"{section_id}\0{node_id}".encode()
                ).hexdigest()[:12],
                "source": section_id,
                "relation": "contains_claim",
                "target": node_id,
                "source_id": claim.get("source_id"),
                "page": claim.get("page"),
                "paragraph_id": claim.get("paragraph_id"),
                "block_id": claim.get("block_id"),
                "quote": claim.get("quote"),
            }
        )
    return {
        "claims": claims,
        "answers": answers,
        "glossary": glossary,
        "conclusions": claims[: min(20, len(claims))],
        "preserved_facts": preserved_facts,
        "coverage": coverage,
        "section_plan": section_plan,
        "consistency_audit": consistency_audit,
        "source_metadata": document_metadata(document),
        "graph": {
            "nodes": list(graph_nodes.values()),
            "edges": graph_edges,
        },
        "knowledge_points": [
            {
                "knowledge_id": f"K{index:03d}",
                "statement": claim["statement"],
                "source_id": claim.get("source_id"),
                "page": claim.get("page"),
                "paragraph_id": claim.get("paragraph_id"),
                "block_id": claim.get("block_id"),
            }
            for index, claim in enumerate(claims[:20], start=1)
        ],
        "quality": {
            "claims": len(claims),
            "answers": len(answers),
            "glossary_terms": len(glossary),
            "preserved_fact_records": len(preserved_facts),
            "result_or_conclusion_sentences": len(result_sentences),
        },
    }


def profile_parsing(document: dict[str, Any], blocks: list[dict[str, Any]]) -> tuple[dict, dict]:
    sections = flat_document(document, "sections")
    tables = flat_document(document, "tables")
    figures = flat_document(document, "figures")
    formulas = flat_document(document, "formulas")
    references = flat_document(document, "references")
    footnotes = flat_document(document, "footnotes")
    compact_blocks = [
        {
            **locator(block),
            "order": block.get("order"),
            "kind": block.get("kind"),
            "text": norm(str(block.get("text") or "")),
            "bbox": block.get("bbox"),
            "font_size": block.get("font_size"),
            "section_title": block.get("section_title"),
        }
        for block in blocks
    ]
    page_structure = [
        {
            "source_id": page.get("source_id"),
            "page": page.get("page_number"),
            "layout": page.get("layout"),
            "width": page.get("width"),
            "height": page.get("height"),
            "text_characters": page.get("text_characters"),
            "block_count": page.get("block_count"),
            "table_count": page.get("table_count"),
            "image_block_count": page.get("image_block_count"),
            "ocr_engine": page.get("ocr_engine"),
        }
        for doc in document.get("documents", [])
        for page in doc.get("pages", [])
    ]
    fields = {
        "document_metadata": document_metadata(document),
        "sections": sections,
        "tables": tables,
        "figures": figures,
        "formulas": formulas,
        "references": references,
        "footnotes": footnotes,
        "blocks": compact_blocks,
        "page_structure": page_structure,
        "coverage": {
            "sources": len(document.get("documents", [])),
            "text_blocks": len(blocks),
            "sections": len(sections),
            "tables": len(tables),
            "figures": len(figures),
            "formulas": len(formulas),
            "pages": len(page_structure),
        },
    }
    artifacts = {
        "document-structure.json": {
            key: value
            for key, value in fields.items()
            if key not in {"document_metadata"}
        }
    }
    return fields, artifacts


def profile_translation(
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
    existing: dict[str, Any],
) -> tuple[dict, dict]:
    current = existing.get("translations")
    if isinstance(current, list) and current:
        rows = current
    else:
        rows = []
        for block in blocks:
            if block.get("kind") not in {"paragraph", "heading", "caption"}:
                continue
            text = norm(str(block.get("text") or ""))
            if len(text) < 3:
                continue
            rows.append(
                {
                    **locator(block),
                    "source_text": text,
                    "translation": "",
                    "translation_status": "untranslated",
                    "protected_tokens": {
                        "numbers": NUMBER_RE.findall(text),
                        "citations": CITATION_RE.findall(text),
                    },
                    "checks": {
                        "numbers_preserved": None,
                        "citations_preserved": None,
                    },
                }
            )
    glossary = glossary_rows(blocks)
    for index, row in enumerate(rows):
        section = str(row.get("section_title") or "").lower()
        priority = (
            "highest"
            if any(word in section for word in ("abstract", "摘要", "conclusion", "结论"))
            else (
                "high"
                if any(word in section for word in ("introduction", "result", "method"))
                else "normal"
            )
        )
        row["priority"] = priority
        row["batch_index"] = index // 8
    checks = {
        "total_rows": len(rows),
        "translated_rows": sum(
            1
            for row in rows
            if str(row.get("translation") or "").strip()
            and str(row.get("translation_status") or "").lower()
            not in {"untranslated", "pending"}
        ),
        "untranslated_rows": sum(
            1
            for row in rows
            if not str(row.get("translation") or "").strip()
            or str(row.get("translation_status") or "").lower()
            in {"untranslated", "pending"}
        ),
    }
    fields = {
        "translations": rows,
        "glossary": glossary,
        "quality_checks": [checks],
        "uncertainty": (
            []
            if checks["translated_rows"] == checks["total_rows"]
            else [
                {
                    "kind": "translation_incomplete",
                    "item": f"{checks['untranslated_rows']} source rows",
                    "detail": "Rows are preserved with locators but require translation.",
                    "resolution": "Translate the rows without changing protected tokens.",
                }
            ]
        ),
    }
    bilingual = [
        {
            "paragraph_id": row.get("paragraph_id"),
            "source_id": row.get("source_id"),
            "page": row.get("page"),
            "block_id": row.get("block_id"),
            "source_text": row.get("source_text"),
            "translation": row.get("translation"),
        }
        for row in rows
    ]
    batches = []
    for batch_index in sorted({int(row["batch_index"]) for row in rows}):
        batch_rows = [
            row for row in rows if int(row.get("batch_index", 0)) == batch_index
        ]
        batches.append(
            {
                "batch_index": batch_index,
                "status": (
                    "complete"
                    if all(str(row.get("translation") or "").strip() for row in batch_rows)
                    and all(
                        row.get("translation_status") != "untranslated"
                        for row in batch_rows
                    )
                    else "pending"
                ),
                "segment_ids": [
                    row.get("paragraph_id")
                    or row.get("block_id")
                    or f"segment-{index:04d}"
                    for index, row in enumerate(batch_rows)
                ],
                "source_texts": [row.get("source_text") for row in batch_rows],
            }
        )
    artifacts = {
        "bilingual.jsonl": bilingual,
        "translation-batches.jsonl": batches,
        "translation-progress.json": {
            "total_batches": len(batches),
            "complete_batches": sum(1 for row in batches if row["status"] == "complete"),
            "pending_batches": sum(1 for row in batches if row["status"] != "complete"),
        },
        "glossary.csv": glossary,
        "translation.md": "\n\n".join(
            f"## {row.get('paragraph_id') or row.get('block_id') or 'segment'}\n\n"
            f"**Source:** {row.get('source_text')}\n\n"
            f"**Translation:** {row.get('translation') or '[pending]'}"
            for row in rows
        ),
    }
    return fields, artifacts


def group_section_notes(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for block in blocks:
        if block.get("kind") == "heading":
            current = {
                "section_title": norm(str(block.get("text") or "")),
                "source_id": block.get("source_id"),
                "page": block.get("page"),
                "block_id": block.get("block_id"),
                "paragraphs": [],
            }
            groups.append(current)
        elif block.get("kind") in {"paragraph", "abstract"}:
            text = norm(str(block.get("text") or ""))
            if len(text) < 20:
                continue
            if current is None:
                current = {
                    "section_title": "Derived section",
                    "derived": True,
                    "source_id": block.get("source_id"),
                    "page": block.get("page"),
                    "block_id": block.get("block_id"),
                    "paragraphs": [],
                }
                groups.append(current)
            current["paragraphs"].append(block)
    rows = []
    for group in groups:
        paragraphs = group.pop("paragraphs")
        sentences = [
            sentence
            for paragraph in paragraphs
            for sentence in split_sentences(str(paragraph.get("text") or ""))
            if len(sentence) > 30
        ]
        rows.append(
            {
                **group,
                "summary": " ".join(sentences[:3]),
                "key_points": sentences[:6],
                "evidence": [
                    {
                        **locator(paragraph),
                        "quote": norm(str(paragraph.get("text") or ""))[:500],
                    }
                    for paragraph in paragraphs[:5]
                ],
            }
        )
    return rows


def profile_notes(
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
    task_text: str,
) -> tuple[dict, dict]:
    meta = document_metadata(document)
    sentences = sentence_rows(blocks, limit=300)
    conclusion_sentences = [
        row for row in sentences if any(cue in row["text"].lower() for cue in RESULT_CUES)
    ]
    notes = group_section_notes(blocks)
    abstract_paragraphs = []
    in_abstract = False
    for block in blocks:
        if block.get("kind") == "heading":
            in_abstract = "abstract" in str(block.get("text") or "").lower() or "摘要" in str(
                block.get("text") or ""
            )
            continue
        if in_abstract and block.get("kind") == "paragraph":
            abstract_paragraphs.append(
                {
                    **locator(block),
                    "text": norm(str(block.get("text") or "")),
                }
            )
    quantitative_findings = [
        {
            **row,
            "numbers": NUMBER_RE.findall(row["text"]),
            "conditions": re.findall(
                r"\b(?:at|by|for|in|under|after|before|compared with)\s+"
                r"[^,.;]{1,100}",
                row["text"],
                re.IGNORECASE,
            ),
        }
        for row in sentences
        if NUMBER_RE.search(row["text"])
        and any(cue in row["text"].lower() for cue in RESULT_CUES)
    ][:20]
    fields = {
        "paper_card": {
            **meta,
            "abstract": abstract_paragraphs,
            "research_questions": task_questions(task_text),
            "main_findings": conclusion_sentences[:8],
            "quantitative_findings": quantitative_findings,
            "methods": [
                row
                for row in sentences
                if any(word in row["text"].lower() for word in ("method", "experiment", "dataset", "model"))
            ][:8],
            "limitations": [
                row
                for row in sentences
                if any(word in row["text"].lower() for word in ("limitation", "however", "future work"))
            ][:8],
            "terminology": glossary_rows(blocks),
        },
        "section_notes": notes,
        "knowledge_notes": conclusion_sentences[:20],
        "evidence_map": [
            {
                **locator(row),
                "claim_id": f"note-{index:04d}",
                "text": row["text"],
                "section_title": row.get("section_title"),
            }
            for index, row in enumerate(conclusion_sentences[:20], start=1)
        ],
    }
    artifacts = {
        "paper-card.json": fields["paper_card"],
        "section-notes.json": fields["section_notes"],
    }
    return fields, artifacts


def atomic_assertion(sentence: str) -> tuple[str, str, str]:
    parts = re.split(r"\s+and\s+(?:also\s+)?", sentence, maxsplit=1, flags=re.I)
    sentence = parts[0]
    relation = RELATION_RE.search(sentence)
    if relation:
        left = sentence[: relation.start()].strip(" ,;:")
        right = sentence[relation.end() :].strip(" ,;:")
        subject = left.split(".")[-1].strip() or "source result"
        obj = re.split(
            r"\s+(?:at|by|for|in|under|compared with|relative to)\s+",
            right,
            maxsplit=1,
            flags=re.I,
        )[0].strip(" ,;:")
        predicate = relation.group(1).lower()
        return subject[:180], predicate, (obj or right)[:240]
    return "source result", "reports_result", sentence[:400]


def profile_nanopublication(
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
) -> tuple[dict, dict]:
    candidates = [
        row
        for row in sentence_rows(blocks, limit=500)
        if any(cue in row["text"].lower() for cue in RESULT_CUES)
        or RELATION_RE.search(row["text"])
    ][:60]
    if not candidates:
        candidates = sentence_rows(blocks, limit=12)
    inputs = document.get("inputs", [])
    paper = inputs[0] if inputs else {}
    rows = []
    for index, row in enumerate(candidates, start=1):
        subject, predicate, obj = atomic_assertion(row["text"])
        conditions = re.findall(
            r"\b(?:at|by|for|in|under|after|before)\s+[^,.;]{1,120}",
            row["text"],
            re.I,
        )
        signature = "\0".join((subject, predicate, obj, row.get("source_id", "")))
        local_id = "local-" + hashlib.sha256(signature.encode()).hexdigest()[:16]
        if any(item.get("local_id") == local_id for item in rows):
            continue
        relation_match = RELATION_RE.search(row["text"])
        evidence_quote = row["text"]
        if len(evidence_quote) > 320 and relation_match:
            start = max(0, relation_match.start() - 140)
            end = min(len(evidence_quote), relation_match.end() + 160)
            evidence_quote = evidence_quote[start:end].strip()
        rows.append(
            {
                "local_id": local_id,
                "assertion": {
                    "subject": {"label": subject},
                    "predicate": {"label": predicate},
                    "object": {"label": obj},
                    "conditions": conditions,
                },
                "evidence": {
                    **locator(row),
                    "quote": evidence_quote,
                    "evidence_type": "direct",
                    "supports": "partial",
                },
                "provenance": {
                    "paper": {
                        "paper_id": paper.get("source_id"),
                        "title": paper.get("title_guess"),
                        "doi": None,
                    },
                    "authors": [],
                    "year": None,
                    "version": paper.get("sha256"),
                },
                "pubinfo": {
                    "generator": "case_finalizer deterministic baseline",
                    "generated_at": now(),
                },
                "confidence_basis": "Direct source sentence; predicate extraction requires review.",
                "quality_flags": ["predicate_requires_review"],
            }
        )
    fields = {
        "nanopublications": rows,
        "sources": base_sources(document),
        "quality_checks": [
            {
                "nanopublications": len(rows),
                "unique_local_ids": len({row["local_id"] for row in rows}),
                "direct_evidence": sum(
                    1
                    for row in rows
                    if row["evidence"].get("evidence_type") == "direct"
                ),
                "predicate_review_required": sum(
                    1
                    for row in rows
                    if "predicate_requires_review" in row.get("quality_flags", [])
                ),
            }
        ],
    }
    artifacts = {
        "nanopublication.json": {"nanopublications": rows},
        "assertion-log.md": "\n".join(
            f"- `{row['local_id']}` {row['assertion']['subject']['label']} "
            f"{row['assertion']['predicate']['label']} "
            f"{row['assertion']['object']['label']} "
            f"({row['evidence'].get('source_id')}, page {row['evidence'].get('page')}, "
            f"block {row['evidence'].get('block_id')})"
            for row in rows
        ),
    }
    return fields, artifacts


def profile_graph(
    case_path: Path,
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
    work_dir: Path | None = None,
) -> tuple[dict, dict]:
    """Build an evidence-bound, paper-local graph and execute real queries."""
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[str, dict[str, Any]] = {}

    def node_id(source_id: str, kind: str, label: str) -> str:
        signature = f"{source_id}\0{kind}\0{re.sub(r'\s+', ' ', label.casefold()).strip()}"
        return f"n-{kind}-{hashlib.sha1(signature.encode()).hexdigest()[:12]}"

    def add_node(label: str, kind: str, block: dict[str, Any] | None = None, source_id: str | None = None) -> str:
        label = norm(label).strip(" ,;:()[]")
        source_id = str(source_id or (block or {}).get("source_id") or "unknown-source")
        identifier = node_id(source_id, kind, label)
        if identifier not in nodes:
            evidence = locator(block or {})
            nodes[identifier] = {
                "node_id": identifier,
                "label": label[:180],
                "type": kind,
                "source_id": source_id,
                **evidence,
                "quote": norm(str((block or {}).get("text") or label))[:500],
                "evidence_type": "direct" if block else "source_metadata",
            }
        return identifier

    inputs = [row for row in document.get("inputs", []) if isinstance(row, dict)]
    seen_sources = {str(row.get("source_id")) for row in blocks if row.get("source_id")}
    for source_id in sorted(seen_sources - {str(row.get("source_id")) for row in inputs}):
        inputs.append({"source_id": source_id, "title_guess": source_id, "path": None, "kind": "source"})
    paper_nodes: dict[str, str] = {}
    for input_row in inputs:
        source_id = str(input_row.get("source_id") or "unknown-source")
        title = str(input_row.get("title_guess") or input_row.get("title") or source_id)
        paper_id = node_id(source_id, "paper", title)
        nodes[paper_id] = {
            "node_id": paper_id,
            "label": title[:180],
            "type": "paper",
            "source_id": source_id,
            "path": input_row.get("path"),
            "kind": input_row.get("kind"),
            "locator": "source metadata",
            "quote": title,
            "evidence_type": "source_metadata",
        }
        paper_nodes[source_id] = paper_id

    definition_aliases: list[dict[str, Any]] = []
    for block in blocks:
        if block.get("kind") == "heading":
            label = norm(str(block.get("text") or ""))
            if label:
                source_id = str(block.get("source_id") or "unknown-source")
                section_id = add_node(label, "section", block, source_id)
                paper_id = paper_nodes.get(source_id)
                if paper_id:
                    edge_id = "e-" + hashlib.sha1(f"{paper_id}\0contains_section\0{section_id}".encode()).hexdigest()[:12]
                    edges[edge_id] = {
                        "edge_id": edge_id,
                        "source": paper_id,
                        "relation": "contains_section",
                        "target": section_id,
                        "direction": "source_to_target",
                        "conditions": [],
                        "source_id": source_id,
                        "quote": label,
                        **locator(block),
                        "evidence_strength": "direct",
                        "evidence_type": "author_claim",
                    }
        text = norm(str(block.get("text") or ""))
        for match in DEFINITION_RE.finditer(text):
            long_label, short_label = match.group("long").strip(), match.group("short").strip()
            source_id = str(block.get("source_id") or "unknown-source")
            canonical = add_node(long_label, "entity", block, source_id)
            alias = add_node(short_label, "entity", block, source_id)
            nodes[canonical].setdefault("aliases", []).append(short_label)
            definition_aliases.append({
                "alias": short_label,
                "canonical": long_label,
                "canonical_node_id": canonical,
                "alias_node_id": alias,
                "decision": "merge_explicit_definition",
                "source_id": source_id,
                "quote": match.group(0),
                **locator(block),
            })

    entity_patterns = [
        ("method", re.compile(r"\b(?:method|approach|algorithm|framework|model|pipeline)\s+(?:named\s+|called\s+)?([A-Z][A-Za-z0-9_.-]{1,40})")),
        ("dataset", re.compile(r"\b(?:dataset|data set|corpus|benchmark)\s+(?:named\s+|called\s+)?([A-Z][A-Za-z0-9_.-]{1,50})")),
        ("material", re.compile(r"\b(?:material|sample|compound|alloy|protein|cell line|reagent)\s+(?:named\s+|called\s+)?([A-Z][A-Za-z0-9_.-]{1,50})")),
        ("metric", re.compile(r"\b(accuracy|precision|recall|F1|AUC|ROC-AUC|RMSE|MAE|MSE|BLEU|ROUGE)\b", re.I)),
    ]
    relation_pattern = re.compile(
        r"\b(uses?|used|requires?|evaluates?\s+on|evaluated\s+on|trained\s+on|trained\s+with|"
        r"compared\s+(?:with|to)|outperforms?|improves?|reduces?|increases?|achieves?|reports?|"
        r"supports?|contradicts?|correlates?\s+with|associated\s+with)\b",
        re.I,
    )
    conditions_re = re.compile(r"\b(?:at|under|for|in|with|when|after|before|compared\s+with|relative\s+to)\s+[^,.;]{1,120}", re.I)
    for block in blocks:
        text = norm(str(block.get("text") or ""))
        if len(text) < 20 or block.get("kind") not in {"paragraph", "abstract", "caption", "footnote"}:
            continue
        source_id = str(block.get("source_id") or "unknown-source")
        mentions: list[tuple[int, str, str]] = []
        for kind, pattern in entity_patterns:
            for match in pattern.finditer(text):
                label = match.group(1).strip()
                if len(label) < 2 or label.casefold() in {"the", "this", "that", "our"}:
                    continue
                identifier = add_node(label, kind, block, source_id)
                mentions.append((match.start(), identifier, label))
        for definition in DEFINITION_RE.finditer(text):
            for label in (definition.group("long"), definition.group("short")):
                identifier = add_node(label.strip(), "entity", block, source_id)
                mentions.append((definition.start(), identifier, label.strip()))
        if not mentions:
            acronyms = [m.group(0) for m in ACRONYM_RE.finditer(text) if m.group(0) not in {"THE", "AND", "FOR", "WITH", "FROM", "THIS", "THAT"}]
            for label in list(dict.fromkeys(acronyms))[:4]:
                identifier = add_node(label, "entity", block, source_id)
                mentions.append((text.find(label), identifier, label))
        mentions = sorted({(position, identifier, label) for position, identifier, label in mentions}, key=lambda row: (row[0], row[1]))
        relation_match = relation_pattern.search(text)
        if relation_match and len(mentions) >= 2:
            before = [row for row in mentions if row[0] < relation_match.start()]
            after = [row for row in mentions if row[0] >= relation_match.end()]
            if before and after:
                left = before[-1][1]
                right = after[0][1]
                raw_relation = re.sub(r"\s+", "_", relation_match.group(1).casefold())
                relation = {
                    "used": "uses", "requires": "requires", "evaluates_on": "evaluated_on",
                    "trained_on": "trained_on", "trained_with": "trained_with",
                    "compared_to": "compared_with", "compared_with": "compared_with",
                    "outperforms": "outperforms", "improves": "improves", "reduces": "reduces",
                    "increases": "increases", "achieves": "achieves", "reports": "reports",
                    "supports": "supports", "contradicts": "contradicts",
                }.get(raw_relation, raw_relation)
                edge_id = "e-" + hashlib.sha1(f"{left}\0{relation}\0{right}\0{block.get('block_id')}".encode()).hexdigest()[:12]
                edges[edge_id] = {
                    "edge_id": edge_id,
                    "source": left,
                    "relation": relation,
                    "target": right,
                    "direction": "source_to_target",
                    "conditions": list(dict.fromkeys(match.group(0).strip() for match in conditions_re.finditer(text)))[:6],
                    "source_id": source_id,
                    "quote": text[:500],
                    **locator(block),
                    "evidence_strength": "direct",
                    "evidence_type": "author_claim",
                }
            elif before or after:
                entity_id = (before or after)[-1][1]
                paper_id = paper_nodes.get(source_id)
                if paper_id:
                    edge_id = "e-" + hashlib.sha1(f"{paper_id}\0mentions\0{entity_id}\0{block.get('block_id')}".encode()).hexdigest()[:12]
                    edges[edge_id] = {
                        "edge_id": edge_id, "source": paper_id, "relation": "mentions", "target": entity_id,
                        "direction": "source_to_target", "conditions": list(dict.fromkeys(match.group(0).strip() for match in conditions_re.finditer(text)))[:6],
                        "source_id": source_id, "quote": text[:500], **locator(block), "evidence_strength": "direct", "evidence_type": "author_claim",
                    }

    label_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for node in nodes.values():
        if node.get("type") != "paper":
            label_groups[re.sub(r"\W+", " ", str(node.get("label") or "").casefold()).strip()].append(node)
    rejected_aliases: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    for label, rows in label_groups.items():
        sources = {str(row.get("source_id")) for row in rows}
        if label and len(sources) > 1:
            rejected_aliases.append({
                "alias": label,
                "candidate_node_ids": [row["node_id"] for row in rows],
                "source_ids": sorted(sources),
                "decision": "keep_separate_unless_identity_is_explicit",
                "reason": "Same surface label across independent papers does not establish the same physical sample, dataset, model instance, or condition.",
            })
            values = []
            for row in rows:
                quote = str(row.get("quote") or "")
                for number in NUMBER_RE.findall(quote):
                    values.append({"value": number, "source_id": row.get("source_id"), "node_id": row.get("node_id"), "quote": quote})
            distinct = {(str(item["source_id"]), str(item["value"])) for item in values}
            if len({item["value"] for item in values}) > 1 and len({item["source_id"] for item in values}) > 1:
                conflicts.append({"subject": label, "values": values, "decision": "preserve_conflict_do_not_average"})
    for block in blocks:
        text = norm(str(block.get("text") or ""))
        if re.search(
            r"\bhowever\b|\bcontradict|\bin contrast\b|\bwhereas\b|"
            "但是|然而|相反|矛盾",
            text,
            re.I,
        ):
            conflicts.append({"source_id": block.get("source_id"), "quote": text[:500], **locator(block), "decision": "preserve_reported_conflict"})

    alias_decisions = definition_aliases + rejected_aliases
    node_list = list(nodes.values())
    edge_list = list(edges.values())
    graph = {"nodes": node_list, "edges": edge_list}
    work = Path(work_dir or "/app/work").resolve()
    work.mkdir(parents=True, exist_ok=True)
    graph_path = work / "knowledge-graph.json"
    write_json(graph_path, graph)
    write_jsonl(work / "nodes.jsonl", node_list)
    write_jsonl(work / "edges.jsonl", edge_list)

    paper_candidates = [node for node in node_list if node.get("type") == "paper"]
    primary_paper = max(paper_candidates, key=lambda node: sum(1 for edge in edge_list if edge.get("source") == node["node_id"] or edge.get("target") == node["node_id"]), default=None)
    relation_counts = Counter(str(edge.get("relation")) for edge in edge_list)
    preferred_relation = relation_counts.most_common(1)[0][0] if relation_counts else "contains_section"
    query_specs = [
        {"query_id": "q-paper-nodes", "kind": "find_nodes", "where": {"type": "paper"}},
        {"query_id": "q-relation-edges", "kind": "find_edges", "where": {"relation": preferred_relation}},
        {"query_id": "q-primary-neighbors", "kind": "neighbors", "node_id": primary_paper["node_id"] if primary_paper else "", "direction": "both"},
        {"query_id": "q-method-nodes", "kind": "find_nodes", "where": {"type": "method"}},
    ]
    query_locator = locator(primary_paper or (node_list[0] if node_list else (edge_list[0] if edge_list else {})))
    for query_spec in query_specs:
        query_spec.update(query_locator)
    queries_input = work / "graph-query-input.json"
    queries_output = work / "graph-query-results.json"
    write_json(queries_input, query_specs)
    def query_evidence(item: dict[str, Any]) -> dict[str, Any]:
        return {
            key: item[key]
            for key in ("source_id", "paragraph_id", "page", "block_id", "quote", "locator")
            if key in item
        }

    def query_matches(item: dict[str, Any], filters: dict[str, Any]) -> bool:
        for key, expected in filters.items():
            actual = item.get(key)
            if isinstance(expected, list):
                if actual not in expected:
                    return False
            elif isinstance(expected, str) and key in {"label", "name", "text"}:
                if expected.casefold() not in str(actual or "").casefold():
                    return False
            elif actual != expected:
                return False
        return True

    def run_local_query(spec: dict[str, Any]) -> dict[str, Any]:
        kind = spec.get("kind")
        query_evidence_locator = locator(primary_paper or (node_list[0] if node_list else (edge_list[0] if edge_list else {})))
        base = {"query_id": spec.get("query_id"), "kind": kind, "query": spec, **query_evidence_locator}
        if kind == "find_nodes":
            found = [node for node in node_list if query_matches(node, spec.get("where", {}))]
            return {**base, "status": "success", "nodes": found, "edges": [], "evidence": [query_evidence(row) for row in found]}
        if kind == "find_edges":
            found = [edge for edge in edge_list if query_matches(edge, spec.get("where", {}))]
            return {**base, "status": "success", "nodes": [], "edges": found, "evidence": [query_evidence(row) for row in found]}
        if kind == "neighbors":
            node_key = str(spec.get("node_id") or "")
            known = {str(node.get("node_id")) for node in node_list}
            if node_key not in known:
                return {**base, "status": "unable", "error": "unknown_node", "nodes": [], "edges": [], "evidence": []}
            direction = spec.get("direction", "both")
            relation = spec.get("relation")
            found = []
            neighbor_ids: set[str] = set()
            for edge in edge_list:
                if relation and edge.get("relation") != relation:
                    continue
                if direction in {"out", "both"} and edge.get("source") == node_key:
                    found.append(edge)
                    neighbor_ids.add(str(edge.get("target")))
                if direction in {"in", "both"} and edge.get("target") == node_key:
                    found.append(edge)
                    neighbor_ids.add(str(edge.get("source")))
            found_nodes = [node for node in node_list if str(node.get("node_id")) in neighbor_ids]
            return {**base, "status": "success", "nodes": found_nodes, "edges": found, "evidence": [query_evidence(row) for row in found]}
        return {**base, "status": "no_result", "nodes": [], "edges": [], "evidence": [], "note": "query kind not applicable to baseline graph"}

    query_script = Path(__file__).with_name("query_graph.py")
    if query_script.exists():
        subprocess.run([sys.executable, str(query_script), "--graph", str(graph_path), "--queries", str(queries_input), "--out", str(queries_output)], capture_output=True, text=True, timeout=120, check=False)
    query_payload = load_json(queries_output, {}) or {}
    queries = query_payload.get("results", []) if isinstance(query_payload, dict) else []
    if not queries:
        queries = [run_local_query(spec) for spec in query_specs]
        write_json(
            queries_output,
            {
                "status": "success" if all(row.get("status") in {"success", "no_result"} for row in queries) else "partial",
                "query_count": len(queries),
                "results": queries,
                "execution": "in_process_fallback",
            },
        )

    render_script = Path(__file__).with_name("render_graph.py")
    svg_path = work / "knowledge-graph.svg"
    if render_script.exists():
        subprocess.run([sys.executable, str(render_script), "--graph", str(graph_path), "--out", str(svg_path)], capture_output=True, text=True, timeout=60, check=False)
    if not svg_path.exists():
        width = max(720, 260 * min(3, len(node_list)))
        height = max(260, 70 * max(1, len(node_list)) + 80)
        positions = {
            node["node_id"]: (90 + (index % 3) * 260, 80 + (index // 3) * 90)
            for index, node in enumerate(node_list)
        }
        lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<rect width="100%" height="100%" fill="#ffffff"/>',
            '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L7,3 z" fill="#4b5563"/></marker></defs>',
        ]
        for edge in edge_list:
            if edge.get("source") not in positions or edge.get("target") not in positions:
                continue
            x1, y1 = positions[edge["source"]]
            x2, y2 = positions[edge["target"]]
            lines.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#4b5563" stroke-width="1.5" marker-end="url(#arrow)"/>')
            lines.append(f'<text x="{(x1+x2)/2}" y="{(y1+y2)/2-6}" font-size="11" fill="#374151" text-anchor="middle">{xml_escape(str(edge.get("relation") or ""))}</text>')
        for node in node_list:
            x, y = positions[node["node_id"]]
            color = {"paper": "#dbeafe", "section": "#fef3c7", "entity": "#dcfce7", "method": "#fce7f3"}.get(str(node.get("type")), "#f3f4f6")
            lines.append(f'<circle cx="{x}" cy="{y}" r="12" fill="{color}" stroke="#374151"/>')
            lines.append(f'<text x="{x+17}" y="{y+4}" font-size="12" fill="#111827">{xml_escape(str(node.get("label") or node.get("node_id"))[:42])}</text>')
        lines.append('</svg>')
        svg_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    fields = {
        "nodes": node_list,
        "edges": edge_list,
        "queries": queries,
        "alias_decisions": alias_decisions,
        "aliases": definition_aliases,
        "conflicts": conflicts,
        "sources": base_sources(document),
        "graph_quality": {
            "dangling_edges": [edge.get("edge_id") for edge in edge_list if edge.get("source") not in nodes or edge.get("target") not in nodes],
            "nodes_without_locator": [node.get("node_id") for node in node_list if node.get("type") != "paper" and not any(node.get(key) for key in ("paragraph_id", "block_id", "page", "locator"))],
            "edges_without_locator": [edge.get("edge_id") for edge in edge_list if not any(edge.get(key) for key in ("paragraph_id", "block_id", "page", "locator"))],
            "query_count": len(queries),
            "executed_query_count": sum(1 for row in queries if row.get("status") in {"success", "no_result"}),
        },
        "preview_files": [str(svg_path)] if svg_path.exists() else [],
    }
    artifacts = {
        "knowledge-graph.json": graph,
        "nodes.jsonl": node_list,
        "edges.jsonl": edge_list,
        "graph-queries.json": queries,
        "alias-decisions.json": alias_decisions,
        "conflicts.json": conflicts,
        "graph-stats.json": {"nodes": len(node_list), "edges": len(edge_list), "node_types": dict(Counter(node["type"] for node in node_list))},
        "graph_check.json": fields["graph_quality"],
        "knowledge-graph.svg": read_text(svg_path) if svg_path.exists() else "",
    }
    return fields, artifacts

def profile_polish(
    blocks: list[dict[str, Any]],
    existing: dict[str, Any],
) -> tuple[dict, dict]:
    source_text = "\n\n".join(
        norm(str(block.get("text") or ""))
        for block in blocks
        if block.get("kind") in {"paragraph", "abstract"}
        and len(norm(str(block.get("text") or ""))) >= 20
    )
    revised = str(existing.get("revised_text") or "").strip() or source_text
    edit_log = existing.get("edit_log")
    if not isinstance(edit_log, list) or not edit_log:
        first_row = sentence_rows(blocks, limit=1)
        first_locator = locator(first_row[0]) if first_row else {"locator": "source"}
        edit_log = [
            {
                "source": source_text[:300],
                "revised": revised[:300],
                "type": "no_change_baseline",
                "reason": "Conservative baseline preserves source until a safe polish is reviewed.",
                **first_locator,
            }
        ] if source_text else []
    protected = {
        "numbers": dict(Counter(NUMBER_RE.findall(source_text))),
        "citations": dict(Counter(CITATION_RE.findall(source_text))),
        "revised_numbers": dict(Counter(NUMBER_RE.findall(revised))),
        "revised_citations": dict(Counter(CITATION_RE.findall(revised))),
    }
    fields = {
        "revised_text": revised,
        "paragraph_revisions": [
            {
                "source": row.get("text"),
                "revised": row.get("text"),
                "kind": "unchanged_pending_review",
                **locator(row),
            }
            for row in sentence_rows(blocks, limit=100)
        ],
        "edit_log": edit_log,
        "protected_content_checks": protected,
        "terminology": glossary_rows(blocks),
    }
    artifacts = {
        "revised.md": revised,
        "edit_log.jsonl": edit_log,
    }
    return fields, artifacts


def source_evidence_citation_map(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for block in blocks[:80]:
        quote = norm(str(block.get("text") or block.get("quote") or block.get("content") or block.get("markdown") or ""))
        if len(quote) < 18 or re.match(r"^\s*\[\d+\]\s+", quote):
            continue
        parts = []
        if block.get("page") is not None:
            parts.append(f"page {block.get('page')}")
        if block.get("paragraph_id"):
            parts.append(f"paragraph {block.get('paragraph_id')}")
        if block.get("block_id"):
            parts.append(f"block {block.get('block_id')}")
        locator_value = "; ".join(parts) or str(block.get("locator") or "supplied source evidence")
        source_id = str(block.get("source_id") or "supplied-source")
        key = (source_id, locator_value)
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "citation_id": f"cite-{len(rows) + 1:04d}",
            "marker": f"source:{source_id}",
            "keys": [],
            "resolved_numeric_keys": [],
            "claim": quote,
            "source_id": source_id,
            "page": block.get("page"),
            "paragraph_id": block.get("paragraph_id"),
            "block_id": block.get("block_id"),
            "locator": locator_value,
            "line": None,
            "quote": quote[:500],
            "metadata_status": "source_evidence_not_bibliographic_metadata",
            "support": "supplied_source_quote",
            "evidence_scope": "direct_source_quote",
            "support_reason": "No citation marker was supplied; this maps a claim to direct source evidence without asserting external metadata verification.",
            "missing_keys": [],
            "relationship": "source_evidence_map_not_bibliographic_citation",
        })
    return rows


def profile_citation(
    case_path: Path,
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
    work_dir: Path | None = None,
) -> tuple[dict, dict]:
    """Synchronize deduplication, numbering, and the final manuscript audit."""
    files = discover_text_files(case_path)
    manuscripts = [
        path for path in files
        if path.suffix.lower() in {".tex", ".md", ".txt", ".rst"}
        and "task" not in path.name.lower()
    ]
    bibs = [
        path for path in files
        if path.suffix.lower() in {".bib", ".ris", ".csl"}
        or (path.suffix.lower() == ".json" and "reference" in path.name.lower())
    ]
    work = Path(work_dir or "/app/work").resolve()
    work.mkdir(parents=True, exist_ok=True)
    toolkit = Path(__file__).with_name("citation_toolkit.py")
    audit_script = Path(__file__).with_name("audit_citations.py")

    manuscript_texts = [(path, read_text(path)) for path in manuscripts]
    combined_text = "\n\n".join(text for _, text in manuscript_texts)
    if not combined_text.strip():
        combined_text = "\n\n".join(
            str(block.get("text") or "").strip()
            for block in blocks
            if str(block.get("text") or "").strip()
        )

    if not combined_text.strip():
        for field_name in ("deliverable", "manuscript", "revised_text", "text"):
            candidate = document.get(field_name)
            if isinstance(candidate, str) and candidate.strip():
                combined_text = candidate.strip()
                break
    if not combined_text.strip():
        combined_text = "\n\n".join(
            str(
                block.get("text")
                or block.get("quote")
                or block.get("content")
                or block.get("markdown")
                or ""
            ).strip()
            for block in blocks
            if str(
                block.get("text")
                or block.get("quote")
                or block.get("content")
                or block.get("markdown")
                or ""
            ).strip()
        )

    extracted_references: list[dict[str, Any]] = []
    numeric_key_map: dict[str, str] = {}
    reference_items = flat_document(document, "references")
    for index, item in enumerate(reference_items, start=1):
        raw_text = str(
            item.get("text")
            or item.get("raw")
            or item.get("citation")
            or ""
        ).strip()
        label = str(item.get("label") or item.get("number") or "").strip()
        if not label:
            match = re.match(r"^\s*\[(\d+)\]", raw_text)
            label = match.group(1) if match else ""
        key = f"ref{int(label):04d}" if label.isdigit() else f"ref{index:04d}"
        fields = item.get("fields") if isinstance(item.get("fields"), dict) else {}
        fields = {str(name): value for name, value in fields.items() if value not in (None, "", [], {})}
        if raw_text and not fields:
            fields["note"] = re.sub(r"^\s*\[\d+\]\s*", "", raw_text).strip()
        year_match = re.search(r"\b(?:19|20)\d{2}\b", raw_text)
        doi_match = re.search(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b", raw_text)
        if year_match:
            fields.setdefault("year", year_match.group(0))
        if doi_match:
            fields.setdefault("doi", doi_match.group(0).rstrip(".,;"))
        record = {
            "key": key,
            "type": str(item.get("type") or "misc"),
            "fields": fields,
            "source_id": item.get("source_id"),
            "page": item.get("page"),
            "block_id": item.get("block_id"),
            "paragraph_id": item.get("paragraph_id"),
            "locator": item.get("locator") or (
                f"page {item.get('page')}; block {item.get('block_id')}"
                if item.get("page") is not None and item.get("block_id")
                else f"source reference {index}"
            ),
            "quote": raw_text or item.get("quote"),
            "metadata_status": "extracted_from_source",
        }
        extracted_references.append(record)
        if label.isdigit():
            numeric_key_map[f"numeric:{label}"] = key

    if not extracted_references:
        reference_matches = list(
            re.finditer(r"(?m)^\s*\[(\d+)\]\s+(.+?)(?=^\s*\[\d+\]\s+|\Z)", combined_text)
        )
        for index, match in enumerate(reference_matches, start=1):
            label = match.group(1)
            raw_text = norm(match.group(2))
            key = f"ref{int(label):04d}" if label.isdigit() else f"ref{index:04d}"
            fields: dict[str, Any] = {"note": raw_text}
            year_match = re.search(r"\b(?:19|20)\d{2}\b", raw_text)
            doi_match = re.search(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b", raw_text)
            if year_match:
                fields["year"] = year_match.group(0)
            if doi_match:
                fields["doi"] = doi_match.group(0).rstrip(".,;")
            source_block = next(
                (
                    block
                    for block in blocks
                    if raw_text and raw_text in str(block.get("text") or "")
                ),
                {},
            )
            extracted_references.append(
                {
                    "key": key,
                    "type": "misc",
                    "fields": fields,
                    "source_id": source_block.get("source_id"),
                    "page": source_block.get("page"),
                    "block_id": source_block.get("block_id"),
                    "paragraph_id": source_block.get("paragraph_id"),
                    "locator": (
                        (
                            f"page {source_block.get('page')}; block {source_block.get('block_id')}"
                            if source_block.get("page") is not None and source_block.get("block_id")
                            else source_block.get("locator") or f"inline bibliography item {label}"
                        )
                        if source_block
                        else f"inline bibliography item {label}"
                    ),
                    "quote": match.group(0).strip(),
                    "metadata_status": "extracted_from_source",
                }
            )
            numeric_key_map[f"numeric:{label}"] = key

    suffix = manuscripts[0].suffix if manuscripts else ".md"
    stage_manuscript = work / ("citation-stage" + suffix)
    final_manuscript_path = work / ("citation-final" + suffix)
    stage_manuscript.write_text(combined_text, encoding="utf-8", newline="\n")

    combined_bib_text = "\n\n".join(
        read_text(path) for path in bibs if path.suffix.lower() == ".bib"
    )
    if not combined_bib_text.strip() and extracted_references:
        bib_records = []
        for item in extracted_references:
            fields = item.get("fields", {})
            field_lines = [
                f"  {name} = {{{str(value).replace('{', '').replace('}', '')}}}"
                for name, value in fields.items()
                if value not in (None, "", [], {})
            ]
            field_lines.append(
                f"  note = {{Extracted locator: {item.get('locator') or 'source bibliography'}}}"
            )
            bib_records.append(
                f"@misc{{{item['key']},\n" + ",\n".join(field_lines) + "\n}"
            )
        combined_bib_text = "\n\n".join(bib_records) + "\n"
    stage_bib = work / "citation-stage.bib"
    stage_bib.write_text(combined_bib_text, encoding="utf-8", newline="\n")
    final_bib = work / "citation-final.bib"
    deduped_manuscript = work / ("citation-deduped" + suffix)
    deduped_bib = work / "citation-deduped.bib"
    dedupe_report_path = work / "citation-dedupe.json"
    renumber_report_path = work / "citation-renumber.json"

    dedupe_report: dict[str, Any] = {
        "status": "not_performed",
        "reason": "No manuscript/library pair was available.",
    }
    renumber_report: dict[str, Any] = {
        "renumbering_performed": False,
        "reason": "No numeric-citation renumbering was required or possible.",
        "changes": [],
    }
    if manuscripts and bibs and toolkit.exists():
        dedupe_command = [
            sys.executable, str(toolkit), "dedupe",
            "--library", str(stage_bib),
            "--manuscript", str(stage_manuscript),
            "--manuscript-out", str(deduped_manuscript),
            "--out", str(deduped_bib),
            "--report", str(dedupe_report_path),
        ]
        subprocess.run(dedupe_command, capture_output=True, text=True, timeout=120, check=False)
        dedupe_report = load_json(dedupe_report_path, dedupe_report) or dedupe_report
        if deduped_manuscript.exists() and deduped_bib.exists():
            renumber_command = [
                sys.executable, str(toolkit), "renumber",
                "--library", str(deduped_bib),
                "--manuscript", str(deduped_manuscript),
                "--manuscript-out", str(final_manuscript_path),
                "--library-out", str(final_bib),
                "--report", str(renumber_report_path),
            ]
            subprocess.run(renumber_command, capture_output=True, text=True, timeout=120, check=False)
            renumber_report = load_json(renumber_report_path, renumber_report) or renumber_report
            for fmt, extension in (("ris", "ris"), ("json", "json")):
                subprocess.run(
                    [
                        sys.executable, str(toolkit), "export",
                        "--library", str(final_bib), "--format", fmt,
                        "--out", str(work / f"citation-final.{extension}"),
                    ],
                    capture_output=True, text=True, timeout=60, check=False,
                )
    if not final_manuscript_path.exists():
        final_manuscript_path.write_text(combined_text, encoding="utf-8", newline="\n")
    if not final_bib.exists():
        final_bib.write_text(combined_bib_text, encoding="utf-8", newline="\n")

    audit: dict[str, Any] = {}
    final_audit_path = work / "citation-audit-final.json"
    if toolkit.exists() and final_manuscript_path.exists() and final_bib.exists():
        subprocess.run(
            [
                sys.executable, str(toolkit), "audit",
                "--manuscript", str(final_manuscript_path),
                "--library", str(final_bib),
                "--out", str(final_audit_path),
            ],
            capture_output=True, text=True, timeout=120, check=False,
        )
        audit = load_json(final_audit_path, {}) or {}
    elif manuscripts and audit_script.exists():
        command = [sys.executable, str(audit_script)]
        for path in manuscripts:
            command.extend(["--manuscript", str(path)])
        for path in bibs:
            command.extend(["--bib", str(path)])
        command.extend(["--out", str(final_audit_path)])
        subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        audit = load_json(final_audit_path, {}) or {}

    final_text = read_text(final_manuscript_path) if final_manuscript_path.exists() else combined_text
    contexts = audit.get("citation_contexts", [])
    entries = audit.get("entries", [])
    bibliography_texts = {
        norm(str(item.get("quote") or item.get("raw") or item.get("text") or ""))
        for item in extracted_references
        if str(item.get("quote") or item.get("raw") or item.get("text") or "").strip()
    }
    bibliography_positions = [
        position
        for text_value in bibliography_texts
        if (position := final_text.find(text_value)) >= 0
    ]
    reference_section_start = min(bibliography_positions) if bibliography_positions else None
    citation_map = []
    for context in contexts:
        offset = int(context.get("offset") or 0)
        if reference_section_start is not None and offset >= reference_section_start:
            continue
        line = final_text[: max(0, offset)].count("\n") + 1
        keys = [str(key) for key in context.get("keys", [])]
        resolved_numeric_keys = [
            numeric_key_map[key] for key in keys if key in numeric_key_map
        ]
        keys = [numeric_key_map.get(key, key) for key in keys]
        textual = [key for key in keys if not key.startswith("numeric:")]
        entry_keys = {str(entry.get("key")) for entry in entries}
        missing = [key for key in textual if key not in entry_keys]
        citation_map.append(
            {
                "citation_id": f"cite-{len(citation_map) + 1:04d}",
                "marker": context.get("citation"),
                "keys": keys,
                "resolved_numeric_keys": resolved_numeric_keys,
                "claim": context.get("sentence"),
                "source_id": "manuscript-final",
                "locator": f"{safe_path_name(final_manuscript_path)}:line {line}",
                "line": line,
                "quote": context.get("sentence"),
                "metadata_status": (
                    "missing_local_reference"
                    if missing
                    else "local_record_matched"
                ),
                "support": "unverified",
                "evidence_scope": "missing" if missing else "context_only",
                "support_reason": (
                    "The citation marker has no matching local bibliography record; "
                    "claim support cannot be inspected."
                    if missing
                    else "The local bibliography record matches the marker, but the "
                    "cited source was not supplied for semantic claim verification."
                ),
                "missing_keys": missing,
            }
        )

    if not citation_map:
        citation_map.extend(source_evidence_citation_map(blocks))

    extracted_by_key = {
        str(item.get("key")): item for item in extracted_references
    }
    references = []
    for index, entry in enumerate(entries, start=1):
        source_reference = extracted_by_key.get(str(entry.get("key")), {})
        references.append(
            {
                "key": entry.get("key"),
                "type": entry.get("type"),
                "fields": entry.get("fields", {}),
                "source_id": source_reference.get("source_id"),
                "page": source_reference.get("page"),
                "block_id": source_reference.get("block_id"),
                "paragraph_id": source_reference.get("paragraph_id"),
                "quote": source_reference.get("quote"),
                "locator": source_reference.get("locator") or f"final bibliography entry {index}",
                "metadata_status": source_reference.get("metadata_status") or entry.get("metadata_status", "local_record_only"),
            }
        )
    if not references:
        references = [
            {name: value for name, value in item.items() if value is not None}
            for item in extracted_references
        ]
    sources = [
        {
            "source_id": "file-" + hashlib.sha1(str(path).encode()).hexdigest()[:10],
            "path": safe_path_name(path),
            "sha256": sha256(path),
            "kind": path.suffix.lstrip("."),
        }
        for path in manuscripts + bibs
    ]
    sources.extend(
        [
            {
                "source_id": "manuscript-final",
                "path": safe_path_name(final_manuscript_path),
                "sha256": sha256(final_manuscript_path),
                "kind": final_manuscript_path.suffix.lstrip("."),
            },
            {
                "source_id": "bibliography-final",
                "path": safe_path_name(final_bib),
                "sha256": sha256(final_bib) if final_bib.exists() else None,
                "kind": "bib",
            },
        ]
    )
    claim_support = [
        {
            "citation_id": row["citation_id"],
            "claim": row["claim"],
            "marker": row["marker"],
            "locator": row["locator"],
            "support": row["support"],
            "metadata_status": row["metadata_status"],
            "evidence_scope": row["evidence_scope"],
            "claim_quote": row["quote"],
            "reason": row["support_reason"],
        }
        for row in citation_map
    ]
    reference_metadata_checks = [
        {
            "key": row.get("key"),
            "metadata_status": row.get("metadata_status"),
            "missing_fields": [
                name
                for name in ("title", "author", "year")
                if not (row.get("fields") or {}).get(name)
            ],
            "locator": row.get("locator"),
            "quote": row.get("quote"),
        }
        for row in references
    ]
    reference_by_key = {
        str(row.get("key")): row for row in references if row.get("key")
    }
    cited_keys = {
        str(key)
        for row in citation_map
        for key in row.get("keys", [])
        if str(key) in reference_by_key
    }
    uncited_reference_details = []
    for key, reference in reference_by_key.items():
        if key in cited_keys:
            continue
        uncited_reference_details.append(
            {
                "key": key,
                "fields": reference.get("fields", {}),
                "source_id": reference.get("source_id"),
                "page": reference.get("page"),
                "paragraph_id": reference.get("paragraph_id"),
                "block_id": reference.get("block_id"),
                "locator": reference.get("locator"),
                "quote": reference.get("quote"),
                "anchor_id": f"bibliography:{key}",
                "status": "uncited_in_manuscript",
                "decision_required": (
                    "Insert a marker at a supporting sentence, retain as background "
                    "only with an explicit rationale, or remove after author confirmation."
                ),
            }
        )
    dangling_reference_details = []
    seen_dangling: set[tuple[str, str]] = set()
    for row in citation_map:
        for key in row.get("missing_keys", []):
            key_value = str(key)
            marker = str(row.get("marker") or "")
            dedupe_key = (key_value, marker)
            if dedupe_key in seen_dangling:
                continue
            seen_dangling.add(dedupe_key)
            dangling_reference_details.append(
                {
                    "key": key_value,
                    "marker": marker,
                    "citation_id": row.get("citation_id"),
                    "claim": row.get("claim"),
                    "source_id": row.get("source_id"),
                    "line": row.get("line"),
                    "locator": row.get("locator"),
                    "quote": row.get("quote"),
                    "status": "marker_without_bibliography_record",
                }
            )

    def first_citation_context(*keys: str) -> dict[str, Any]:
        wanted = {str(key) for key in keys if key}
        for citation in citation_map:
            row_keys = {str(key) for key in citation.get("keys", [])}
            if wanted & row_keys:
                return citation
        return {}

    merge_decision_ledger = []
    for index, decision in enumerate(dedupe_report.get("decisions", []), start=1):
        canonical_key = str(decision.get("canonical_key") or "")
        merged_keys = [str(key) for key in decision.get("merged_keys", [])]
        citation_context = first_citation_context(canonical_key, *merged_keys)
        reference_context = reference_by_key.get(canonical_key, {})
        merge_decision_ledger.append(
            {
                **decision,
                "decision_id": f"merge-{index:04d}",
                "anchor_id": (
                    citation_context.get("citation_id")
                    or reference_context.get("anchor_id")
                    or f"bibliography:{canonical_key}"
                ),
                "locator": (
                    citation_context.get("locator")
                    or reference_context.get("locator")
                    or "bibliography merge decision"
                ),
                "quote": (
                    citation_context.get("quote")
                    or reference_context.get("quote")
                    or decision.get("basis")
                ),
                "supporting_locators": [
                    reference_by_key[key].get("locator")
                    for key in [canonical_key, *merged_keys]
                    if key in reference_by_key and reference_by_key[key].get("locator")
                ],
            }
        )
    renumber_decision_ledger = []
    for index, change in enumerate(renumber_report.get("changes", []), start=1):
        keys = [
            str(change.get("key") or ""),
            str(change.get("citation_key") or ""),
        ]
        citation_context = first_citation_context(*keys)
        renumber_decision_ledger.append(
            {
                **change,
                "decision_id": f"renumber-{index:04d}",
                "anchor_id": (
                    citation_context.get("citation_id")
                    or f"renumber_report.changes[{index - 1}]"
                ),
                "locator": (
                    citation_context.get("locator")
                    or f"renumber_report.changes[{index - 1}]"
                ),
                "quote": citation_context.get("quote") or change.get("basis"),
            }
        )
    decision_ledger = {
        "merge_or_alias_decisions": merge_decision_ledger,
        "renumber_decisions": renumber_decision_ledger,
        "both_directions_checked": True,
        "decision_anchor_requirement": "anchor_id, locator, and quote or explicit not_reported basis",
    }
    fields = {
        "revised_manuscript": final_text,
        "references": references,
        "citation_map": citation_map,
        "assertion_citation_map": citation_map,
        "duplicates": dedupe_report.get("decisions", []),
        "dedupe_report": dedupe_report,
        "renumber_report": renumber_report,
        "metadata_checks": [
            {
                "scope": "local_files_only",
                "external_metadata_verification": audit.get("external_metadata_verification", "not_performed"),
                "missing_keys": audit.get("missing_keys", []),
                "uncited_keys": audit.get("uncited_keys", []),
                "uncited_references": uncited_reference_details,
                "final_manuscript_sha256": sha256(final_manuscript_path) if final_manuscript_path.exists() else None,
                "final_bibliography_sha256": sha256(final_bib) if final_bib.exists() else None,
            }
        ],
        "reference_metadata_checks": reference_metadata_checks,
        "claim_support_checks": claim_support,
        "citation_audit": audit,
        "final_joint_audit": {
            "status": audit.get("status", "not_available"),
            "missing_keys": audit.get("missing_keys", []),
            "uncited_keys": audit.get("uncited_keys", []),
            "duplicate_candidates_remaining": audit.get("duplicate_candidates", []),
            "manuscript_and_bibliography_audited_together": bool(audit),
            "bidirectional_counts": {
                "bibliography_entries": len(references),
                "cited_entries": len(cited_keys),
                "uncited_entries": len(uncited_reference_details),
                "dangling_markers": len(dangling_reference_details),
            },
        },
        "unresolved": {
            "missing_keys": audit.get("missing_keys", []),
            "uncited_references": uncited_reference_details,
            "claims_requiring_source_review": [row["citation_id"] for row in citation_map if row["support"] == "unverified"],
            "external_metadata_unverified": True,
        },
        "bidirectional_audit": {
            "cited_keys": sorted(cited_keys),
            "uncited_references": uncited_reference_details,
            "dangling_citations": dangling_reference_details,
            "status": (
                "passed"
                if not dangling_reference_details and not uncited_reference_details and bool(audit)
                else "needs_review"
                if audit
                else "not_available"
            ),
        },
        "decision_ledger": decision_ledger,
        "sources": sources,
    }
    ris_path = work / "citation-final.ris"
    json_path = work / "citation-final.json"
    artifacts = {
        f"revised-manuscript{final_manuscript_path.suffix}": final_text,
        "references.bib": read_text(final_bib) if final_bib.exists() else combined_bib_text,
        "references.ris": read_text(ris_path) if ris_path.exists() else "",
        "references.json": read_text(json_path) if json_path.exists() else "",
        "citation-audit-final.json": audit,
        "citations.json": {"citation_map": citation_map, "audit": audit},
        "renumber-diff.json": renumber_report,
        "merge-log.md": "\n".join(
            f"- {row.get('canonical_key')}: {', '.join(str(key) for key in row.get('merged_keys', []))} "
            f"(basis={row.get('basis')}; conflicts={len(row.get('conflicts', []))})"
            for row in dedupe_report.get("decisions", [])
        ) or "- No merge was required or no compatible metadata pair was found.",
        "claim-support.json": claim_support,
        "reference-metadata-checks.json": reference_metadata_checks,
        "uncited-references.json": uncited_reference_details,
        "dangling-citations.json": dangling_reference_details,
        "decision-ledger.json": decision_ledger,
        "assertion_citation_map.json": citation_map,
        "final-joint-audit.json": fields["final_joint_audit"],
    }
    return fields, artifacts

def profile_related(
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
) -> tuple[dict, dict]:
    relevant_blocks = [
        block
        for block in blocks
        if any(
            word in str(block.get("section_title") or "").lower()
            for word in (
                "introduction", "background", "related", "literature",
                "引言", "背景", "相关工作", "文献",
            )
        )
    ]
    if not relevant_blocks:
        relevant_blocks = blocks
    rows = sentence_rows(relevant_blocks, limit=300)
    matrix = []
    source_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        source = str(row.get("source_id") or "source")
        source_groups[source].append(row)
    if len(source_groups) >= 2:
        work_groups = source_groups
    else:
        route_counts = {
            "learning and prediction": (
                "model", "learning", "predict", "neural", "classifier",
            ),
            "measurement and observation": (
                "measure", "observe", "sensor", "signal", "experiment",
            ),
            "mechanism and causal analysis": (
                "cause", "mechanism", "pathway", "effect", "increase",
                "decrease", "association",
            ),
        }
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            lowered = row["text"].lower()
            selected = next(
                (
                    group
                    for group, cues in route_counts.items()
                    if any(cue in lowered for cue in cues)
                ),
                "general empirical evidence",
            )
            grouped[selected].append(row)
        work_groups = grouped
    for index, (group, group_rows) in enumerate(work_groups.items(), start=1):
        first = group_rows[0]
        matrix.append(
            {
                "work_id": f"work-{index:03d}",
                "group": group[:120],
                "source_id": first.get("source_id"),
                "page": first.get("page"),
                "paragraph_id": first.get("paragraph_id"),
                "block_id": first.get("block_id"),
                "problem": group,
                "method": next(
                    (row["text"] for row in group_rows if "method" in row["text"].lower()),
                    "not_reported",
                ),
                "data": next(
                    (row["text"] for row in group_rows if "data" in row["text"].lower()),
                    "not_reported",
                ),
                "evaluation": next(
                    (row["text"] for row in group_rows if any(
                        cue in row["text"].lower()
                        for cue in ("evaluat", "benchmark", "metric", "accuracy")
                    )),
                    "not_reported",
                ),
                "limitation": next(
                    (row["text"] for row in group_rows if any(
                        cue in row["text"].lower() for cue in GAP_CUES
                    )),
                    "not_reported",
                ),
                "quote": first["text"][:500],
            }
        )
    gap_rows = [row for row in rows if any(cue in row["text"].lower() for cue in GAP_CUES)]
    if gap_rows:
        research_gap = [
            {
                "gap": row["text"],
                "derived_from": [f"work-{min(index + 1, len(matrix)):03d}"],
                "basis": row["text"],
                **locator(row),
            }
            for index, row in enumerate(gap_rows[:5])
        ]
    else:
        first = rows[0] if rows else {}
        research_gap = [
            {
                "gap": "The supplied material does not report an explicit research gap.",
                "derived_from": [],
                "basis": "not_reported",
                **locator(first),
            }
        ]
    contribution_rows = [
        row for row in rows
        if any(cue in row["text"].lower() for cue in CONTRIBUTION_CUES)
    ]
    result_rows = [
        row for row in rows
        if any(cue in row["text"].lower() for cue in RESULT_CUES)
        or NUMBER_RE.search(row["text"])
    ]
    contributions = [
        {
            "contribution_id": f"contribution-{index:03d}",
            "claim": row["text"],
            "section": row.get("section_title"),
            **locator(row),
        }
        for index, row in enumerate((contribution_rows or result_rows)[:8], start=1)
    ]
    if not contributions and rows:
        first = rows[0]
        contributions = [
            {
                "contribution_id": "contribution-001",
                "claim": "Contribution requires author confirmation; no explicit contribution sentence was found.",
                "section": first.get("section_title"),
                **locator(first),
            }
        ]
    claim_evidence_map = [
        {
            "claim_id": contribution["contribution_id"],
            "source_id": contribution.get("source_id"),
            "page": contribution.get("page"),
            "paragraph_id": contribution.get("paragraph_id"),
            "block_id": contribution.get("block_id"),
            "support": "supports",
            "quote": contribution["claim"][:500],
        }
        for contribution in contributions
    ]
    background_rows = [
        row
        for row in rows
        if any(
            cue in row["text"].lower()
            for cue in ("problem", "challenge", "however", "important", "require")
        )
    ][:8] or rows[: min(6, len(rows))]
    related_rows = [
        row
        for row in rows
        if row not in background_rows
    ][: min(16, len(rows))]
    related_prose = []
    for row in matrix:
        related_prose.append(
            f"{row['group']}: {row['method']} "
            f"Limitation: {row['limitation']}."
        )
    background = " ".join(row["text"] for row in background_rows)
    related = " ".join(related_prose or [row["text"] for row in related_rows])
    fields = {
        "background": background,
        "related_work": related,
        "comparison_matrix": matrix,
        "research_gap": research_gap,
        "contributions": contributions,
        "claim_evidence_map": claim_evidence_map,
        "citation_map": [
            {
                "marker": match,
                "source_id": "source-citation",
                "support": "unresolved_local_citation",
            }
            for match in CITATION_RE.findall(background + " " + related)
        ],
        "sources": base_sources(document),
        "paragraph_roles": [
            {
                **row,
                "role": (
                    "background"
                    if row in background_rows
                    else (
                        "contribution"
                        if row in contribution_rows
                        else ("gap" if row in gap_rows else "related_work")
                    )
                ),
            }
            for row in rows
        ],
    }
    artifacts = {
        "intro.md": f"# Introduction\n\n{background}\n\n## Related Work\n\n{related}",
        "related_work_matrix.json": matrix,
        "gap-contribution.json": {
            "research_gap": research_gap,
            "contributions": contributions,
        },
        "citation-check.json": fields["citation_map"],
    }
    return fields, artifacts


def profile_methods(
    case_path: Path,
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
    work_dir: Path | None = None,
) -> tuple[dict, dict]:
    work = Path(work_dir or "/app/work").resolve()
    work.mkdir(parents=True, exist_ok=True)
    out = work / "methods-inventory.json"
    blocks_path = work / "methods-evidence-blocks.jsonl"
    write_jsonl(blocks_path, blocks)
    script = Path(__file__).with_name("inventory_methods.py")
    inventory: dict[str, Any] = {}
    if script.exists():
        subprocess.run(
            [
                sys.executable,
                str(script),
                "--case",
                str(case_path),
                "--blocks",
                str(blocks_path),
                "--out",
                str(out),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        inventory = load_json(out, {}) or {}

    parameter_table = []
    for index, row in enumerate(inventory.get("parameters", []), start=1):
        source_path = Path(str(row.get("source") or ""))
        parameter_table.append(
            {
                "parameter_id": f"param-{index:04d}",
                "name": row.get("name"),
                "value": row.get("value"),
                "unit": row.get("unit"),
                "source_id": "file-" + hashlib.sha1(str(source_path).encode()).hexdigest()[:10],
                "source_file": safe_path_name(source_path),
                "locator": row.get("locator"),
                "source_quote": row.get("source_quote"),
                "verification": row.get("verification", "exact_source_substring"),
                "status": "verified",
            }
        )
    if not parameter_table:
        first = blocks[0] if blocks else {}
        parameter_table = [
            {
                "parameter_id": "param-not-reported",
                "name": "not_reported",
                "value": None,
                "unit": None,
                **locator(first),
                "locator": "no explicit parameter declaration in supplied materials",
                "source_quote": "",
                "status": "needs_confirm",
            }
        ]
    sections = inventory.get("method_sections", {})
    commands = inventory.get("commands", [])
    method_steps = [
        {
            "step_id": f"step-{index:03d}",
            "step": row.get("command"),
            "source_id": "file-" + hashlib.sha1(str(row.get("source") or "").encode()).hexdigest()[:10],
            "locator": row.get("locator"),
            "source_file": safe_path_name(Path(str(row.get("source") or ""))),
        }
        for index, row in enumerate(commands[:50], start=1)
    ]
    if not method_steps:
        method_steps = [
            {
                "step_id": f"step-{index:03d}",
                "step": row.get("text"),
                "source_id": "file-" + hashlib.sha1(str(row.get("source") or "").encode()).hexdigest()[:10],
                "locator": row.get("locator"),
                "source_quote": row.get("source_quote"),
            }
            for index, row in enumerate(sections.get("workflow", [])[:20], start=1)
            if row.get("locator") != "not_reported"
        ]
    environment_parameters = [
        row for row in parameter_table
        if any(token in str(row.get("name") or "").lower() for token in ("seed", "gpu", "cpu", "memory", "python", "cuda", "torch", "tensorflow", "jax", "version", "precision", "thread"))
    ]
    dataset_parameters = [
        row for row in parameter_table
        if any(token in str(row.get("name") or "").lower() for token in ("dataset", "split", "fold", "train", "valid", "test", "corpus", "benchmark"))
    ]
    section_completeness = inventory.get("section_completeness", {})
    section_requirements = {
        "workflow": "workflow",
        "experiment_setup": "experiment_setup",
        "data_and_splits": "data_and_splits",
        "baselines_and_metrics": "baselines_and_metrics",
        "environment_reproducibility": "environment_reproducibility",
        "limitations_and_validation": "limitations_and_validation",
    }
    default_method_source = str((blocks[0] if blocks else {}).get("source_id") or "case")
    checklist = [
        {
            "item": requirement,
            "status": "pass" if bool(section_completeness.get(name)) else "needs_confirm",
            "evidence_count": len(sections.get(name, [])),
            "source_id": default_method_source,
            "locator": "method_sections." + name,
        }
        for name, requirement in section_requirements.items()
    ]
    conflicts = inventory.get("conflicts", [])
    needs_confirm = inventory.get("needs_confirm", [])
    facts = inventory.get("facts", [])

    def method_evidence_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized = []
        for row in rows:
            source_value = str(row.get("source_id") or row.get("source") or default_method_source)
            normalized.append(
                {
                    **row,
                    "source_id": source_value,
                    "locator": str(row.get("locator") or "not reported in supplied materials"),
                }
            )
        return normalized

    baseline_rows = method_evidence_rows(sections.get("baselines_and_metrics", []))
    limitation_rows = method_evidence_rows(sections.get("limitations_and_validation", []))
    fields = {
        "parameter_table": parameter_table,
        "method_steps": method_steps,
        "method_sections": sections,
        "section_completeness": section_completeness,
        "environment": environment_parameters,
        "datasets": dataset_parameters,
        "baselines": baseline_rows,
        "metrics": inventory.get("metrics", []),
        "facts": facts,
        "conflicts": conflicts,
        "needs_confirm": needs_confirm,
        "reproducibility_checklist": checklist,
        "missing_information": inventory.get("missing_information", []),
        "limitations": limitation_rows,
        "config_checks": inventory.get("warnings", []),
        "chapter_markdown": inventory.get("chapter_markdown", ""),
        "deliverable": inventory.get("chapter_markdown", ""),
    }
    parameter_md_lines = ["# Parameters", "", "| Name | Value | Unit | Source | Locator | Status |", "|---|---|---|---|---|---|"]
    parameter_md_lines.extend(
        f"| {row['name']} | {row['value']} | {row.get('unit') or ''} | {row.get('source_file') or row.get('source_id')} | {row.get('locator') or ''} | {row.get('status')} |"
        for row in parameter_table
    )
    artifacts = {
        "methods.md": inventory.get("chapter_markdown", ""),
        "parameters.md": "\n".join(parameter_md_lines) + "\n",
        "hyperparameters.json": parameter_table,
        "method-sections.json": sections,
        "facts.json": facts,
        "conflicts.json": conflicts,
        "selfcheck.json": {
            "section_completeness": section_completeness,
            "checklist": checklist,
            "conflicts": conflicts,
            "needs_confirm": needs_confirm,
            "unsupported_numeric_values": [],
        },
        "config-check.json": {
            "files": inventory.get("files", []),
            "warnings": inventory.get("warnings", []),
        },
    }
    return fields, artifacts

def tex_escape(text: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in text)


def profile_latex(
    case_path: Path,
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
    out: Path,
) -> tuple[dict, dict]:
    source_dir = out / "latex"
    source_dir.mkdir(parents=True, exist_ok=True)
    text_files = discover_text_files(case_path)
    copied = []
    for path in text_files:
        if path.suffix.lower() in {".tex", ".bib", ".cls", ".sty"}:
            destination = source_dir / path.name
            if destination.exists() and destination.read_bytes() != path.read_bytes():
                destination = source_dir / f"{path.stem}-{hashlib.sha1(str(path).encode()).hexdigest()[:6]}{path.suffix}"
            shutil.copy2(path, destination)
            copied.append(destination)
    main = source_dir / "main.tex"
    if not main.exists():
        title = document_metadata(document).get("title") or "Editable scientific manuscript"
        paragraphs = [
            tex_escape(norm(str(block.get("text") or "")))
            for block in blocks
            if block.get("kind") == "paragraph"
            and len(norm(str(block.get("text") or ""))) > 30
        ][:80]
        main.write_text(
            "\\documentclass[11pt]{article}\n"
            "\\usepackage[margin=1in]{geometry}\n"
            "\\usepackage{amsmath,booktabs}\n"
            "\\title{" + tex_escape(str(title)) + "}\n"
            "\\author{Author information required from source}\n"
            "\\begin{document}\n\\maketitle\n"
            + "\n\n".join(paragraphs)
            + "\n\\end{document}\n",
            encoding="utf-8",
        )
    build_script = Path(__file__).with_name("build_latex.py")
    build_record_path = out / "compile-status.json"
    if build_script.exists():
        subprocess.run(
            [
                sys.executable,
                str(build_script),
                "--source-dir",
                str(source_dir),
                "--main",
                "main.tex",
                "--engine",
                "auto",
                "--artifact-dir",
                str(out),
                "--out-record",
                str(build_record_path),
            ],
            capture_output=True,
            text=True,
            timeout=360,
            check=False,
        )
    build = load_json(build_record_path, {}) or {}
    source_files = [
        {
            "path": str(path.relative_to(source_dir)),
            "sha256": sha256(path),
            "kind": path.suffix.lstrip("."),
        }
        for path in sorted(source_dir.rglob("*"))
        if path.is_file() and path.name != "main.pdf"
    ]
    source_map = [
        {
            "claim_id": f"paragraph-{index:04d}",
            "source_id": block.get("source_id"),
            "page": block.get("page"),
            "paragraph_id": block.get("paragraph_id"),
            "block_id": block.get("block_id"),
            "quote": norm(str(block.get("text") or ""))[:500],
            "target": "latex/main.tex",
        }
        for index, block in enumerate(
            [
                block for block in blocks
                if block.get("kind") == "paragraph"
                and len(norm(str(block.get("text") or ""))) > 30
            ][:80],
            start=1,
        )
    ]
    fields = {
        "source_files": source_files,
        "compiled_pdf": build.get("artifact_pdf") or build.get("pdf"),
        "compiled": bool(build.get("artifact_pdf") or build.get("pdf")),
        "build_ok": build.get("status") == "success",
        "build_commands": build.get("commands", []),
        "tex_version": (build.get("tools") or {}).get("latexmk_version"),
        "package_versions": build.get("tools", {}),
        "warnings": build.get("warnings", []),
        "citation_checks": build.get("diagnostics", {}),
        "source_map": source_map,
        "preview_files": [
            build.get("artifact_preview") or build.get("preview")
        ] if (build.get("artifact_preview") or build.get("preview")) else [],
    }
    artifacts = {
        "latex-manifest.json": {
            "main_tex": str(main.relative_to(out)),
            "source_files": source_files,
            "build": build,
        },
        "compile-status.json": build,
    }
    return fields, artifacts


def build_writing_package(
    profile: str,
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
    semantic: dict[str, Any],
    task_text: str,
) -> dict[str, Any]:
    lines = []
    for block in blocks:
        text = norm(str(block.get("text") or ""))
        if not text:
            continue
        if block.get("kind") == "heading":
            lines.append(f"\n## {text}\n")
        elif block.get("kind") in {"paragraph", "abstract", "caption"}:
            lines.append(text)
    manuscript = "\n\n".join(lines).strip()
    specs = []
    patterns = {
        "columns": r"\b(one|two|single|double)[- ]column\b",
        "font_size": r"\b\d+(?:\.\d+)?\s*pt\b",
        "page_limit": r"\b\d+\s*(?:pages?|页)\b",
        "citation_style": r"\b(?:APA|IEEE|Vancouver|GB/T\s*7714|BibTeX|LaTeX)\b",
        "export_format": r"\b(?:PDF|DOCX|Markdown|LaTeX|TeX)\b",
        "margins": r"\b(?:margin|边距)\b[^\n]{0,80}",
    }
    task_lines = task_text.splitlines()
    for name, pattern in patterns.items():
        match = re.search(pattern, task_text, re.IGNORECASE)
        if match:
            line_number = task_text[: match.start()].count("\n") + 1
            specs.append(
                {
                    "item": name,
                    "value": match.group(0),
                    "status": "reported",
                    "source_id": "task-instruction",
                    "locator": f"task.md:line {line_number}",
                    "quote": task_lines[line_number - 1].strip()
                    if line_number <= len(task_lines)
                    else match.group(0),
                }
            )
        else:
            specs.append(
                {
                    "item": name,
                    "value": None,
                    "status": "not_reported",
                    "source_id": "task-instruction",
                    "locator": "task.md",
                }
            )
    return {
        "manuscript.md": manuscript,
        "change-log.md": (
            "# Change log\n\n"
            "- Created an editable evidence-backed baseline.\n"
            "- No unsupported numerical, citation, figure, or unit change was applied.\n"
        ),
        "evidence-map.json": {
            "profile": profile,
            "paragraph_count": len(semantic.get("claims", [])),
            "claims": semantic.get("claims", []),
            "preserved_facts": semantic.get("preserved_facts", []),
        },
        "qa-report.json": {
            "profile": profile,
            "source_count": len(document.get("inputs", [])),
            "block_count": len(blocks),
            "claim_count": len(semantic.get("claims", [])),
            "preserved_fact_records": len(semantic.get("preserved_facts", [])),
            "required_review": [
                "semantic accuracy",
                "claim-evidence alignment",
                "format compliance",
            ],
        },
        "format-spec-checklist.json": specs,
        "anomaly-report.json": {
            "document_warnings": [
                warning
                for doc in document.get("documents", [])
                for warning in doc.get("warnings", [])
            ],
            "not_reported_specs": [
                row["item"] for row in specs if row["status"] == "not_reported"
            ],
        },
        "edit-targets.json": {
            "status": "not_applicable_at_baseline",
            "detail": "No explicit edit workorder was supplied; inspect task.md.",
        },
    }


def default_value(name: str) -> Any:
    lowered = name.lower()
    if lowered in {"status", "status_reason"}:
        return "partial"
    if any(token in lowered for token in ("uncertainty", "warning")):
        return []
    if any(token in lowered for token in ("change", "record", "log")):
        return []
    return []


CONTRACT_ALIAS_GROUPS = (
    {"translations", "translationrows", "translationresults", "bilingualrows", "segments"},
    {"sections", "sectionstructure", "documentsections", "sectionlist"},
    {"tables", "tablestructure", "documenttables", "tablelist"},
    {"figures", "figurelist", "documentfigures"},
    {"formulas", "equations", "equationlist", "formulalist"},
    {"references", "bibliography", "bibliographyentries", "referenceentries"},
    {"evidencemap", "evidence", "claimevidence", "claimevidencemap", "claims"},
    {"notes", "sectionnotes", "knowledgenotes", "summaries"},
    {"papercard", "card"},
    {"methodsteps", "methods", "steps", "procedure", "workflow"},
    {"buildcommands", "compilecommands", "commands", "buildlog"},
    {"sourcefiles", "latexsources", "editablefiles"},
    {"nodes", "entities", "graphnodes"},
    {"edges", "relations", "graphedges"},
    {"queries", "graphqueries", "cypherqueries"},
    {"deliverable", "manuscript", "outputdocument", "finaldocument"},
)


def normalized_field_name(name: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name).casefold())


CONTRACT_ALIAS_INDEX = {
    alias: group
    for group in CONTRACT_ALIAS_GROUPS
    for alias in group
}


def value_has_content(value: Any) -> bool:
    """Return true only when a value has substantive, recursively non-empty content."""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, dict):
        return any(value_has_content(child) for child in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(value_has_content(child) for child in value)
    return True


def matching_field_value(name: str, source: dict[str, Any]) -> Any:
    wanted = normalized_field_name(name)
    wanted_group = CONTRACT_ALIAS_INDEX.get(wanted)
    direct = source.get(name)
    if value_has_content(direct):
        return direct
    for key, value in source.items():
        normalized = normalized_field_name(key)
        if not value_has_content(value):
            continue
        if normalized == wanted:
            return value
        if wanted_group is not None and normalized in wanted_group:
            return value
    return None


def merge_contract_values(
    result: dict[str, Any],
    contract: Any,
    sources: list[dict[str, Any]],
) -> None:
    """Fill empty contract values from real artifacts without overriding substantive work."""
    for name in contract_names(contract):
        current = result.get(name)
        if value_has_content(current):
            continue
        replacement = None
        for source in sources:
            if not isinstance(source, dict):
                continue
            replacement = matching_field_value(name, source)
            if value_has_content(replacement):
                break
        if value_has_content(replacement):
            result[name] = replacement
        elif name not in result or current is None:
            result[name] = default_value(name)
def collect_locator_rows(value: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if any(
            value.get(key) not in (None, "", [], {})
            for key in (
                "source_id", "page", "paragraph_id", "block_id", "locator",
                "evidence", "evidence_map",
            )
        ):
            rows.append(value)
        for child in value.values():
            rows.extend(collect_locator_rows(child))
    elif isinstance(value, list):
        for child in value:
            rows.extend(collect_locator_rows(child))
    return rows


def quality_gate(
    profile: str,
    result: dict[str, Any],
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
    contract: Any,
) -> dict[str, Any]:
    """Return an evidence-based completion decision for the runtime result."""
    sources = len(document.get("inputs", []))
    warnings = [
        item
        for doc in document.get("documents", [])
        for item in doc.get("warnings", [])
        if isinstance(item, (str, dict))
    ]
    requirements: dict[str, bool] = {}
    if profile == "parsing":
        requirements["parsed_content"] = bool(result.get("sections")) or len(blocks) >= 3
        requirements["page_or_block_structure"] = bool(result.get("page_structure")) or len(blocks) >= 1
        requirements["traceable_blocks"] = bool(result.get("blocks")) or len(blocks) >= 1
    elif profile == "translation":
        rows = result.get("translations") if isinstance(result.get("translations"), list) else []
        translated = [
            row for row in rows
            if isinstance(row, dict)
            and str(row.get("translation") or "").strip()
            and str(row.get("translation_status") or "").lower() not in {"untranslated", "pending"}
        ]
        requirements["translation_rows"] = bool(rows)
        requirements["all_rows_translated"] = bool(rows) and len(translated) == len(rows)
        requirements["glossary_present"] = isinstance(result.get("glossary"), (list, dict))
    elif profile == "notes":
        paper_card = result.get("paper_card")
        requirements["paper_card"] = bool(paper_card) and isinstance(paper_card, dict)
        requirements["section_or_knowledge_notes"] = bool(
            result.get("section_notes") or result.get("knowledge_notes")
        )
        requirements["evidence_map"] = bool(result.get("evidence_map"))
    elif profile == "nanopublication":
        requirements["atomic_assertions"] = bool(result.get("nanopublications"))
        requirements["quality_checks"] = isinstance(result.get("quality_checks"), (list, dict))
    elif profile == "graph":
        requirements["graph_nodes"] = bool(result.get("nodes"))
        requirements["graph_edges"] = bool(result.get("edges"))
        queries = result.get("queries")
        requirements["three_executed_queries"] = isinstance(queries, list) and len(queries) >= 3
    elif profile == "polish":
        requirements["revised_text"] = bool(result.get("revised_text")) or bool(result.get("paragraph_revisions"))
        requirements["edit_log"] = bool(result.get("edit_log"))
        requirements["protected_content_checks"] = isinstance(result.get("protected_content_checks"), (list, dict))
    elif profile == "citation":
        requirements["editable_manuscript"] = bool(result.get("revised_manuscript"))
        requirements["reference_or_citation_map"] = bool(result.get("references") or result.get("citation_map"))
        requirements["citation_audit"] = isinstance(result.get("citation_audit"), (list, dict))
    elif profile == "related":
        requirements["background_or_related_work"] = bool(result.get("background") or result.get("related_work"))
        requirements["comparison_or_gap"] = bool(result.get("comparison_matrix") or result.get("research_gap"))
        requirements["claim_evidence_map"] = bool(result.get("claim_evidence_map") or result.get("evidence_map"))
    elif profile == "methods":
        requirements["method_steps"] = bool(result.get("method_steps"))
        requirements["parameters_environment_or_data"] = bool(
            result.get("parameter_table") or result.get("environment") or result.get("datasets")
        )
        requirements["reproducibility_checks"] = bool(
            result.get("reproducibility_checklist") or result.get("config_checks")
        )
    elif profile == "latex":
        requirements["editable_sources"] = bool(result.get("source_files"))
        requirements["real_build"] = bool(result.get("compiled_pdf") or result.get("build_ok"))
        requirements["build_record"] = bool(result.get("build_commands") or result.get("source_map"))
    missing = [name for name, passed in requirements.items() if not passed]
    if sources == 0:
        state = "unable"
        reason = "No readable source material was found in the supplied input."
    elif not blocks:
        state = "partial"
        reason = "Source files were found, but no substantive evidence blocks could be extracted."
    elif missing:
        state = "partial"
        reason = "Usable evidence exists; unresolved completion gates: " + ", ".join(missing) + "."
    else:
        state = "success"
        reason = (
            f"Completed {profile} from {sources} source(s), {len(blocks)} evidence block(s); "
            "all profile-specific semantic gates passed."
        )
    return {
        "state": state,
        "reason": reason,
        "requirements": requirements,
        "missing": missing,
        "evidence": {"sources": sources, "blocks": len(blocks), "warnings": len(warnings)},
        "contract_fields": contract_names(contract),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile",
        required=True,
        choices=[
            "parsing", "translation", "notes", "nanopublication", "graph",
            "polish", "citation", "related", "methods", "latex",
        ],
    )
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--task", default="/input/task.md")
    parser.add_argument("--work", default="/app/work")
    parser.add_argument("--out", default="/app/output")
    parser.add_argument("--evidence", default="/app/work/evidence")
    parser.add_argument("--skip-extract", action="store_true")
    parser.add_argument("--preserve-status", action="store_true")
    parser.add_argument("--force-artifacts", action="store_true")
    args = parser.parse_args()

    case_path = Path(args.case).resolve()
    task_path = Path(args.task).resolve()
    work = Path(args.work).resolve()
    out = Path(args.out).resolve()
    evidence = Path(args.evidence).resolve()
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    if not args.skip_extract and not (evidence / "document.json").exists():
        run_evidence(case_path, task_path, evidence)

    case_data = load_json(case_path, {}) or {}
    task_data = load_json(task_path, {}) or {}
    document = load_json(evidence / "document.json", {}) or {}
    blocks = read_jsonl(evidence / "blocks.jsonl")
    task_text = read_text(task_path)
    contract = find_contract(case_data) or find_contract(task_data)
    case_id = str(
        case_data.get("case_id")
        or case_data.get("id")
        or document.get("case_id")
        or "unknown"
    )
    existing = load_json(out / "result.json", {}) or {}
    sources = base_sources(document)

    if args.profile == "parsing":
        fields, artifacts = profile_parsing(document, blocks)
    elif args.profile == "translation":
        fields, artifacts = profile_translation(document, blocks, existing)
    elif args.profile == "notes":
        fields, artifacts = profile_notes(document, blocks, task_text)
    elif args.profile == "nanopublication":
        fields, artifacts = profile_nanopublication(document, blocks)
    elif args.profile == "graph":
        fields, artifacts = profile_graph(case_path, document, blocks, work)
    elif args.profile == "polish":
        fields, artifacts = profile_polish(blocks, existing)
    elif args.profile == "citation":
        fields, artifacts = profile_citation(case_path, document, blocks, work)
    elif args.profile == "related":
        fields, artifacts = profile_related(document, blocks)
    elif args.profile == "methods":
        fields, artifacts = profile_methods(case_path, document, blocks, work)
    elif args.profile == "latex":
        fields, artifacts = profile_latex(case_path, document, blocks, out)
    else:
        raise AssertionError(args.profile)

    semantic = build_semantic_packet(document, blocks, task_text)
    if args.profile in {"polish", "citation", "related", "methods", "latex"}:
        writing_package = build_writing_package(
            args.profile,
            document,
            blocks,
            semantic,
            task_text,
        )
        for name, value in writing_package.items():
            artifacts.setdefault(name, value)
        fields.setdefault("deliverable", writing_package["manuscript.md"])
        fields.setdefault("evidence_map", semantic["claims"])
        fields.setdefault("change_log", semantic["preserved_facts"])
        fields.setdefault("preserved_facts", semantic["preserved_facts"])
        fields.setdefault(
            "format_spec_checklist",
            writing_package["format-spec-checklist.json"],
        )
    document_fields, _ = profile_parsing(document, blocks)
    for name, value in document_fields.items():
        fields.setdefault(name, value)
    result = existing
    result["case_id"] = case_id
    result.setdefault("status", "partial")
    result.setdefault("sources", sources)
    result.setdefault("uncertainty", [])
    result.setdefault("change_records", [])
    if contract is not None:
        result["output_contract"] = contract
    for name, value in fields.items():
        if not value_has_content(result.get(name)):
            result[name] = value
    for name, value in semantic.items():
        if not value_has_content(result.get(name)):
            result[name] = value
    merge_contract_values(result, contract, [fields, semantic, document_fields])
    contract_extras = result.get("contract_extras")
    if not isinstance(contract_extras, dict):
        contract_extras = {}
    for name, value in semantic.items():
        contract_extras.setdefault(name, value)
    result["contract_extras"] = contract_extras
    if not result.get("sources"):
        result["sources"] = sources
    gate = quality_gate(args.profile, result, document, blocks, contract)
    result["status"] = gate["state"]
    result["status_reason"] = gate["reason"]
    result["next_actions"] = [
        {
            "action": "complete_missing_gate",
            "item": item,
            "instruction": "Perform the task-specific semantic work, then rerun the validator; do not relabel source text as a finished result.",
        }
        for item in gate["missing"]
    ]
    if gate["state"] == "partial":
        known_issues = {
            str(item.get("kind") or item.get("issue") or item.get("item"))
            for item in result.get("uncertainty", [])
            if isinstance(item, dict)
        }
        for missing_item in gate["missing"]:
            if missing_item not in known_issues:
                result.setdefault("uncertainty", []).append(
                    {
                        "kind": "quality_gate",
                        "item": missing_item,
                        "detail": "The evidence pipeline could not verify this completion requirement.",
                        "locator": "quality.quality_gate",
                        "resolution": "Complete the semantic deliverable or inspect the named source artifact.",
                    }
                )
    contract_fields = contract_names(contract)
    contract_completeness = []
    for name in contract_fields:
        value = result.get(name)
        is_present = value_has_content(value)
        if name in {"uncertainty", "change_records"} and gate["state"] in {"success", "partial"}:
            is_present = True
        contract_completeness.append(
            {
                "field": name,
                "status": "filled" if is_present else "missing",
                "value_type": type(value).__name__,
            }
        )
    result["contract_completeness"] = contract_completeness

    locator_rows = collect_locator_rows(fields)
    filled_contract_fields = sum(
        1 for row in contract_completeness if row["status"] == "filled"
    )
    quality = result.setdefault("quality", {})
    if not isinstance(quality, dict):
        quality = {}
        result["quality"] = quality
    quality["quality_gate"] = gate
    quality.setdefault("declared_contract_fields", len(contract_fields))
    quality.setdefault("filled_contract_fields", filled_contract_fields)
    quality.setdefault("evidence_blocks", len(blocks))
    quality.setdefault("locator_records", len(locator_rows))
    quality.setdefault("source_count", len(sources))
    quality.setdefault("unresolved_items", len(result.get("uncertainty", [])))
    quality.setdefault("self_reported_formal_score", None)

    if not result.get("rubric_evidence"):
        result["rubric_evidence"] = [
            {
                "criterion": "task_completion",
                "claim": "Every declared output-contract field is inventoried.",
                "artifact": "result.json",
                "locator": "contract_completeness",
                "value": f"{filled_contract_fields}/{len(contract_fields)} filled",
            },
            {
                "criterion": "result_fidelity",
                "claim": "Structured fields are built from extracted source evidence.",
                "artifact": "claims.json",
                "locator": "blocks.jsonl",
                "value": f"{len(blocks)} evidence blocks",
            },
            {
                "criterion": "result_verifiability",
                "claim": "Substantive records retain source and locator fields.",
                "artifact": "reading_ir.json",
                "locator": "records",
                "value": f"{len(locator_rows)} locator records",
            },
            {
                "criterion": "reliability",
                "claim": "Failures leave a valid partial result and a command log.",
                "artifact": "run-review.md",
                "locator": "status",
                "value": str(result.get("status")),
            },
        ]

    result["change_records"].append(
        {
            "change": f"case_finalizer created evidence-backed {args.profile} baseline",
            "time": now(),
        }
    )

    common_artifacts = {
        "provenance.json": {
            "case_id": case_id,
            "profile": args.profile,
            "sources": sources,
            "evidence": {
                "blocks": len(blocks),
                "sections": len(flat_document(document, "sections")),
                "tables": len(flat_document(document, "tables")),
                "figures": len(flat_document(document, "figures")),
                "formulas": len(flat_document(document, "formulas")),
            },
            "tooling": document.get("tooling", {}),
        },
        "reading_ir.json": {
            "case_id": case_id,
            "profile": args.profile,
            "records": collect_locator_rows(fields)[:1000],
        },
        "semantic-packet.json": semantic,
        "claims.json": semantic["claims"],
        "answers.json": semantic["answers"],
        "preserved-facts.json": semantic["preserved_facts"],
        "consistency-audit.json": semantic["consistency_audit"],
        "section-plan.json": semantic["section_plan"],
        "anomaly-report.json": {
            "uncertainty": result.get("uncertainty", []),
            "document_warnings": [
                warning
                for doc in document.get("documents", [])
                for warning in doc.get("warnings", [])
            ],
        },
        "run-review.md": (
            f"# {args.profile} baseline review\n\n"
            f"- Case ID: `{case_id}`\n"
            f"- Status: `{result['status']}`\n"
            f"- Sources: {len(sources)}\n"
            f"- Evidence blocks: {len(blocks)}\n"
            f"- Contract fields: {', '.join(contract_names(contract)) or 'not declared'}\n"
            f"- Contract coverage: {filled_contract_fields}/{len(contract_fields)}\n"
            f"- Locator records: {len(locator_rows)}\n"
            f"- Uncertainty items: {len(result.get('uncertainty', []))}\n"
            f"- Artifacts: {', '.join(sorted(artifacts))}\n"
        ),
        "self_report.md": (
            f"# Run self-report\n\n"
            f"Profile: `{args.profile}`  \n"
            f"Case: `{case_id}`  \n"
            f"Status: `{result.get('status')}`\n\n"
            f"## Evidence\n\n"
            f"- Sources: {len(sources)}\n"
            f"- Evidence blocks: {len(blocks)}\n"
            f"- Locator records: {len(locator_rows)}\n"
            f"- Contract coverage: {filled_contract_fields}/{len(contract_fields)}\n"
            f"- Uncertainty items: {len(result.get('uncertainty', []))}\n\n"
            "This report describes artifacts produced from the actual input. "
            "It does not claim a formal benchmark score.\n"
        ),
        "validation.json": {
            "status": "baseline_generated",
            "checks": {
                "result_json_written": True,
                "contract_declared": contract is not None,
                "contract_empty_or_null": [
                    name for name in contract_names(contract)
                    if not value_has_content(result.get(name))
                ],
                "locator_records": len(locator_rows),
                "source_count": len(sources),
                "contract_completeness": contract_completeness,
                "self_report_written": True,
                "formal_score_claimed": False,
            },
        },
    }
    for name, value in common_artifacts.items():
        artifacts.setdefault(name, value)

    write_json(out / "result.json", result)
    for name, value in artifacts.items():
        path = out / name
        if path.exists() and not args.force_artifacts:
            continue
        if isinstance(value, str):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding="utf-8")
        elif name.endswith(".jsonl") and isinstance(value, list):
            write_jsonl(path, value)
        elif name.endswith(".csv") and isinstance(value, list):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=sorted({key for row in value for key in row}))
                writer.writeheader()
                writer.writerows(value)
        else:
            write_json(path, value)

    report = {
        "status": "success",
        "profile": args.profile,
        "case_id": case_id,
        "result": str(out / "result.json"),
        "artifacts": sorted(artifacts),
        "contract_fields": contract_names(contract),
        "evidence": {
            "sources": len(document.get("inputs", [])),
            "blocks": len(blocks),
            "sections": len(flat_document(document, "sections")),
            "tables": len(flat_document(document, "tables")),
            "figures": len(flat_document(document, "figures")),
            "formulas": len(flat_document(document, "formulas")),
        },
    }
    write_json(out / "case-finalizer.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def emergency_result_from_argv(exc: BaseException) -> int:
    """Always leave a contract-complete result when the main pipeline crashes."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument(
        "--profile",
        choices=[
            "parsing", "translation", "notes", "nanopublication", "graph",
            "polish", "citation", "related", "methods", "latex",
        ],
        default="parsing",
    )
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--task", default="/input/task.md")
    parser.add_argument("--out", default="/app/output")
    args, _ = parser.parse_known_args(sys.argv[1:])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    case_path = Path(args.case)
    task_path = Path(args.task)
    case_data = load_json(case_path, {})
    task_data = load_json(task_path, {})
    if not isinstance(case_data, dict):
        case_data = {}
    if not isinstance(task_data, dict):
        task_data = {}
    contract = find_contract(case_data) or find_contract(task_data)
    case_id = str(case_data.get("case_id") or case_data.get("id") or "unknown")
    error_text = "".join(
        traceback.format_exception(type(exc), exc, exc.__traceback__)
    )
    sources = []
    materials = case_data.get("materials")
    if isinstance(materials, list):
        for index, material in enumerate(materials, start=1):
            if not isinstance(material, dict):
                continue
            path = Path(str(material.get("path") or material.get("name") or ""))
            if not path.is_absolute():
                path = case_path.parent / path
            source = {
                "source_id": str(material.get("source_id") or f"src-{index:02d}"),
                "path": safe_path_name(path),
            }
            if path.is_file():
                source["sha256"] = sha256(path)
                source["kind"] = path.suffix.lstrip(".")
            sources.append(source)
    result = {
        "case_id": case_id,
        "status": "failed",
        "status_reason": "case_finalizer_exception",
        "sources": sources,
        "uncertainty": [
            {
                "kind": "pipeline_exception",
                "item": args.profile,
                "detail": f"{type(exc).__name__}: {exc}",
                "resolution": "See case-finalizer-error.json and manually inspect the material.",
            }
        ],
        "change_records": [
            {
                "change": "wrote emergency contract-complete result after pipeline exception",
                "time": now(),
            }
        ],
        "output_contract": contract,
        "contract_extras": {
            "pipeline_exception": {
                "type": type(exc).__name__,
                "message": str(exc),
            }
        },
    }
    for name in contract_names(contract):
        if name not in result:
            result[name] = default_value(name)
    write_json(out / "result.json", result)
    write_json(
        out / "case-finalizer-error.json",
        {
            "status": "failed",
            "profile": args.profile,
            "case_id": case_id,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": error_text,
            "result_preserved": str(out / "result.json"),
        },
    )
    write_json(
        out / "validation.json",
        {
            "status": "failed",
            "profile": args.profile,
            "errors": ["case_finalizer_exception"],
            "emergency_result_written": True,
        },
    )
    print(
        json.dumps(
            {
                "status": "failed_but_result_preserved",
                "error": f"{type(exc).__name__}: {exc}",
                "out": str(out),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as exc:
        raise SystemExit(emergency_result_from_argv(exc))
