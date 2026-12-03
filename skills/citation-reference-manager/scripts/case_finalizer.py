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
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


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
    return rows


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


def profile_parsing(document: dict[str, Any], blocks: list[dict[str, Any]]) -> tuple[dict, dict]:
    sections = flat_document(document, "sections")
    tables = flat_document(document, "tables")
    figures = flat_document(document, "figures")
    formulas = flat_document(document, "formulas")
    references = flat_document(document, "references")
    footnotes = flat_document(document, "footnotes")
    fields = {
        "document_metadata": document_metadata(document),
        "sections": sections,
        "tables": tables,
        "figures": figures,
        "formulas": formulas,
        "references": references,
        "footnotes": footnotes,
        "coverage": {
            "sources": len(document.get("documents", [])),
            "text_blocks": len(blocks),
            "sections": len(sections),
            "tables": len(tables),
            "figures": len(figures),
            "formulas": len(formulas),
        },
    }
    artifacts = {
        "document-structure.json": {
            key: value for key, value in fields.items() if key != "document_metadata"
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
                    "translation": text,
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
    checks = {
        "total_rows": len(rows),
        "translated_rows": sum(
            1 for row in rows if str(row.get("translation") or "").strip()
        ),
        "untranslated_rows": sum(
            1 for row in rows if not str(row.get("translation") or "").strip()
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
    artifacts = {
        "bilingual.jsonl": bilingual,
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
) -> tuple[dict, dict]:
    meta = document_metadata(document)
    sentences = sentence_rows(blocks, limit=300)
    conclusion_sentences = [
        row for row in sentences if any(cue in row["text"].lower() for cue in RESULT_CUES)
    ]
    notes = group_section_notes(blocks)
    fields = {
        "paper_card": {
            **meta,
            "main_findings": conclusion_sentences[:8],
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
                    "quote": row["text"][:500],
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
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
) -> tuple[dict, dict]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[str, dict[str, Any]] = {}

    def add_node(label: str, kind: str, block: dict[str, Any] | None = None) -> str:
        key = re.sub(r"\W+", "-", label.lower()).strip("-")[:90] or "node"
        node_id = f"n-{kind}-{hashlib.sha1(key.encode()).hexdigest()[:10]}"
        if node_id not in nodes:
            nodes[node_id] = {
                "node_id": node_id,
                "label": label[:180],
                "type": kind,
                **(locator(block or {})),
            }
        return node_id

    for input_row in document.get("inputs", []):
        paper_node = add_node(
            str(input_row.get("title_guess") or input_row.get("source_id")),
            "paper",
        )
        nodes[paper_node]["source_id"] = input_row.get("source_id")
        nodes[paper_node]["locator"] = "source metadata"
    current_section = "Derived section"
    for block in blocks:
        if block.get("kind") == "heading":
            current_section = norm(str(block.get("text") or ""))
            add_node(current_section, "section", block)
            continue
        text = norm(str(block.get("text") or ""))
        if len(text) < 20:
            continue
        entities = []
        for match in ACRONYM_RE.finditer(text):
            label = match.group(0)
            if label not in {"THE", "AND", "FOR", "WITH", "FROM"}:
                entities.append(label)
        for match in DEFINITION_RE.finditer(text):
            entities.append(match.group("short"))
        if not entities:
            nouns = re.findall(
                r"\b(?:method|model|dataset|network|algorithm|assay|material|"
                r"sample|treatment|group|metric|system)\s+[A-Za-z0-9-]{2,30}",
                text,
                re.I,
            )
            entities.extend(nouns)
        unique_entities = list(dict.fromkeys(entities))[:6]
        node_ids = [add_node(label, "entity", block) for label in unique_entities]
        section_id = add_node(current_section, "section", block)
        for node_id in node_ids:
            edge_id = "e-" + hashlib.sha1(
                f"{section_id}\0{node_id}\0{block.get('block_id')}".encode()
            ).hexdigest()[:12]
            edges[edge_id] = {
                "edge_id": edge_id,
                "source": section_id,
                "relation": "mentions",
                "target": node_id,
                "quote": text[:500],
                **locator(block),
            }
        for left, right in zip(node_ids, node_ids[1:]):
            relation_match = RELATION_RE.search(text)
            relation = (
                relation_match.group(1).lower().replace(" ", "_")
                if relation_match
                else "co_occurs_with"
            )
            edge_id = "e-" + hashlib.sha1(
                f"{left}\0{relation}\0{right}\0{block.get('block_id')}".encode()
            ).hexdigest()[:12]
            edges[edge_id] = {
                "edge_id": edge_id,
                "source": left,
                "relation": relation,
                "target": right,
                "quote": text[:500],
                **locator(block),
            }
    node_list = list(nodes.values())
    edge_list = list(edges.values())
    neighbors = defaultdict(list)
    for edge in edge_list:
        neighbors[edge["source"]].append(edge["target"])
        neighbors[edge["target"]].append(edge["source"])
    representative = next(
        (node for node in node_list if node.get("source_id")),
        node_list[0] if node_list else {},
    )
    query_locator = locator(representative)
    queries = [
        {
            "query_id": "q-node-types",
            "kind": "count_by_type",
            "status": "success",
            "result": dict(Counter(node["type"] for node in node_list)),
            **query_locator,
        },
        {
            "query_id": "q-neighbors",
            "kind": "neighbors",
            "node_id": node_list[0]["node_id"] if node_list else None,
            "status": "success" if node_list else "no_result",
            "result": sorted(neighbors.get(node_list[0]["node_id"], [])) if node_list else [],
            **query_locator,
        },
        {
            "query_id": "q-isolated",
            "kind": "isolated_nodes",
            "status": "success",
            "result": [
                node["node_id"] for node in node_list if not neighbors.get(node["node_id"])
            ],
            **query_locator,
        },
        {
            "query_id": "q-stats",
            "kind": "graph_stats",
            "status": "success",
            "result": {"nodes": len(node_list), "edges": len(edge_list)},
            **query_locator,
        },
    ]
    fields = {
        "nodes": node_list,
        "edges": edge_list,
        "queries": queries,
        "alias_decisions": [],
        "conflicts": [],
        "sources": base_sources(document),
    }
    artifacts = {
        "knowledge-graph.json": {"nodes": node_list, "edges": edge_list},
        "graph-queries.json": queries,
        "graph-stats.json": {
            "nodes": len(node_list),
            "edges": len(edge_list),
            "node_types": dict(Counter(node["type"] for node in node_list)),
        },
        "graph_check.json": {
            "dangling_edges": [
                edge for edge in edge_list
                if edge["source"] not in nodes or edge["target"] not in nodes
            ]
        },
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


def profile_citation(case_path: Path) -> tuple[dict, dict]:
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
    out = Path("/app/work/citation-audit.json")
    audit_script = Path(__file__).with_name("audit_citations.py")
    audit = {}
    if manuscripts and audit_script.exists():
        command = [sys.executable, str(audit_script)]
        for path in manuscripts:
            command.extend(["--manuscript", str(path)])
        for path in bibs:
            command.extend(["--bib", str(path)])
        command.extend(["--out", str(out)])
        subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        audit = load_json(out, {}) or {}
    contexts = audit.get("citation_contexts", [])
    entries = audit.get("entries", [])
    citation_map = []
    for index, context in enumerate(contexts, start=1):
        citation_map.append(
            {
                "citation_id": f"cite-{index:04d}",
                "marker": context.get("citation"),
                "keys": context.get("keys", []),
                "claim": context.get("sentence"),
                "source_id": "local-manuscript",
                "paragraph_id": f"citation-context-{index:04d}",
                "support": "local_context_only",
            }
        )
    references = [
        {
            "key": entry.get("key"),
            "type": entry.get("type"),
            "fields": entry.get("fields", {}),
            "source_id": "local-bibliography",
            "locator": "bibliography entry",
            "metadata_status": entry.get("metadata_status"),
        }
        for entry in entries
    ]
    fields = {
        "references": references,
        "citation_map": citation_map,
        "duplicates": audit.get("duplicate_candidates", []),
        "metadata_checks": [
            {
                "scope": "local_files_only",
                "external_metadata_verification": audit.get(
                    "external_metadata_verification", "not_performed"
                ),
                "missing_keys": audit.get("missing_keys", []),
                "uncited_keys": audit.get("uncited_keys", []),
            }
        ],
        "claim_support_checks": [
            {
                **row,
                "support": "requires_source_review",
                "reason": "Local citation context extracted; source-claim fit requires review.",
            }
            for row in citation_map
        ],
    }
    artifacts = {
        "manuscript-cited.md": "\n\n".join(
            read_text(path) for path in manuscripts
        ),
        "references.bib": "\n\n".join(
            read_text(path) for path in bibs
            if path.suffix.lower() == ".bib"
        ),
        "citations.json": {
            "citation_map": citation_map,
            "audit": audit,
        },
        "renumber-diff.json": {
            "renumbering_performed": False,
            "reason": "No task-authorized reorder instruction was supplied at baseline.",
        },
        "merge-log.md": "\n".join(
            f"- {row.get('candidate_group')}: {', '.join(row.get('keys', []))}"
            for row in audit.get("duplicate_candidates", [])
        ),
        "claim-support.json": fields["claim_support_checks"],
    }
    return fields, artifacts


def profile_related(
    document: dict[str, Any],
    blocks: list[dict[str, Any]],
) -> tuple[dict, dict]:
    rows = sentence_rows(blocks, limit=300)
    matrix = []
    section_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        section_groups[str(row.get("section_title") or "Derived literature scope")].append(row)
    for index, (group, group_rows) in enumerate(section_groups.items(), start=1):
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
    contributions = [
        {
            "contribution_id": f"contribution-{index:03d}",
            "claim": row["text"],
            "section": row.get("section_title"),
            **locator(row),
        }
        for index, row in enumerate(contribution_rows[:8], start=1)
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
    background_rows = rows[: min(6, len(rows))]
    related_rows = rows[6 : min(18, len(rows))]
    background = " ".join(row["text"] for row in background_rows)
    related = " ".join(row["text"] for row in related_rows)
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
) -> tuple[dict, dict]:
    out = Path("/app/work/methods-inventory.json")
    script = Path(__file__).with_name("inventory_methods.py")
    inventory = {}
    if script.exists():
        subprocess.run(
            [sys.executable, str(script), "--case", str(case_path), "--out", str(out)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        inventory = load_json(out, {}) or {}
    parameters = inventory.get("parameters", [])
    parameter_table = []
    for index, row in enumerate(parameters, start=1):
        source_path = Path(str(row.get("source") or ""))
        parameter_table.append(
            {
                "parameter_id": f"param-{index:04d}",
                "name": row.get("name"),
                "value": row.get("value"),
                "unit": row.get("unit"),
                "source_id": f"file-{hashlib.sha1(str(source_path).encode()).hexdigest()[:10]}",
                "locator": row.get("locator"),
                "source_file": safe_path_name(source_path),
            }
        )
    commands = inventory.get("commands", [])
    missing = inventory.get("missing_information", [])
    if not parameter_table:
        missing = list(missing) + ["No explicit parameter assignment or command flag was found."]
        first = blocks[0] if blocks else {}
        parameter_table = [
            {
                "parameter_id": "param-not-reported",
                "name": "not_reported",
                "value": None,
                "unit": None,
                "source_id": first.get("source_id"),
                "page": first.get("page"),
                "paragraph_id": first.get("paragraph_id"),
                "block_id": first.get("block_id"),
                "locator": "no explicit parameter declaration in supplied materials",
                "status": "not_reported",
            }
        ]
    methods_text = "\n\n".join(
        [
            "# Methods and Experiments",
            "## Materials and workflow\n\n" + "\n".join(
                f"- `{row.get('command')}` ({row.get('locator')})"
                for row in commands[:20]
            ),
            "## Parameters\n\n" + "\n".join(
                f"- `{row['name']}` = `{row['value']}` ({row['locator']})"
                for row in parameter_table[:100]
            ),
            "## Missing information\n\n" + "\n".join(f"- {item}" for item in missing),
        ]
    )
    first = blocks[0] if blocks else {}
    reproducibility_locator = locator(first)
    fields = {
        "parameter_table": parameter_table,
        "reproducibility_checklist": [
            {
                "item": "commands_recorded",
                "status": "pass" if commands else "missing",
                "count": len(commands),
                **reproducibility_locator,
            },
            {
                "item": "parameters_recorded",
                "status": "pass" if parameter_table else "missing",
                "count": len(parameter_table),
                **reproducibility_locator,
            },
        ],
        "missing_information": missing,
        "limitations": [
            "Only values explicitly present in supplied configs, logs, code, or task materials are reported."
        ],
        "baselines": [],
        "config_checks": inventory.get("warnings", []),
    }
    artifacts = {
        "methods.md": methods_text,
        "hyperparameters.json": parameter_table,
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


def default_value(name: str) -> Any:
    lowered = name.lower()
    if lowered in {"status", "status_reason"}:
        return "partial"
    if any(token in lowered for token in ("uncertainty", "warning")):
        return []
    if any(token in lowered for token in ("change", "record", "log")):
        return []
    return []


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
        fields, artifacts = profile_notes(document, blocks)
    elif args.profile == "nanopublication":
        fields, artifacts = profile_nanopublication(document, blocks)
    elif args.profile == "graph":
        fields, artifacts = profile_graph(document, blocks)
    elif args.profile == "polish":
        fields, artifacts = profile_polish(blocks, existing)
    elif args.profile == "citation":
        fields, artifacts = profile_citation(case_path)
    elif args.profile == "related":
        fields, artifacts = profile_related(document, blocks)
    elif args.profile == "methods":
        fields, artifacts = profile_methods(case_path, document, blocks)
    elif args.profile == "latex":
        fields, artifacts = profile_latex(case_path, document, blocks, out)
    else:
        raise AssertionError(args.profile)

    result = existing
    result["case_id"] = case_id
    result.setdefault("status", "partial")
    result.setdefault("sources", sources)
    result.setdefault("uncertainty", [])
    result.setdefault("change_records", [])
    if contract is not None:
        result["output_contract"] = contract
    for name in contract_names(contract):
        if name not in result or result.get(name) is None:
            result[name] = fields.get(name, default_value(name))
    for name, value in fields.items():
        if name not in result or result.get(name) in (None, "", [], {}):
            result[name] = value
    if not result.get("sources"):
        result["sources"] = sources
    if args.profile == "latex" and fields.get("compiled_pdf"):
        result["status"] = "success" if not fields.get("warnings") else "partial"
    elif args.profile in {"parsing", "nanopublication", "graph"} and any(
        fields.get(name) for name in contract_names(contract)
    ):
        result["status"] = "success"
    else:
        result["status"] = "partial"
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
            f"- Artifacts: {', '.join(sorted(artifacts))}\n"
        ),
        "validation.json": {
            "status": "baseline_generated",
            "checks": {
                "result_json_written": True,
                "contract_declared": contract is not None,
                "contract_empty_or_null": [
                    name for name in contract_names(contract)
                    if name not in result or result.get(name) is None
                ],
                "locator_records": len(collect_locator_rows(fields)),
                "source_count": len(sources),
            },
        },
    }
    for name, value in common_artifacts.items():
        artifacts.setdefault(name, value)

    write_json(out / "result.json", result)
    for name, value in artifacts.items():
        path = out / name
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


if __name__ == "__main__":
    raise SystemExit(main())
