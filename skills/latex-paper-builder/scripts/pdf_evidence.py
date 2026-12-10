#!/usr/bin/env python3
"""Extract a reproducible, page-anchored evidence package from scientific inputs.

The script intentionally uses only optional third-party PDF readers that are
commonly preinstalled on scientific agent images:
  * PyMuPDF (preferred; module name ``pymupdf`` or legacy ``fitz``)
  * pypdf (fallback text extraction)

It never invents text. Pages that cannot be read are reported as partial with
an explicit failure reason. OCR is attempted only when a text layer is absent
and a Tesseract executable/module is available.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import textwrap
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree as ET


TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".json",
    ".jsonl",
    ".xml",
    ".xhtml",
    ".html",
    ".tex",
    ".bib",
    ".csv",
    ".tsv",
    ".yaml",
    ".yml",
    ".py",
    ".r",
    ".jl",
    ".m",
    ".sh",
    ".ps1",
    ".bat",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".log",
    ".ipynb",
}
SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | {".pdf", ".docx"}
CONTROL_FILENAMES = {
    "case.json",
    "task.md",
    "resources.yaml",
    "resources.yml",
    "corpus-manifest.json",
    "manifest.json",
}
HEADING_RE = re.compile(
    r"^\s*(?:(?:\d+(?:\.\d+)*)|(?:[IVX]+)|(?:[A-Z]))[.)]?\s+\S",
    re.IGNORECASE,
)
CAPTION_RE = re.compile(
    r"^\s*(?:fig(?:ure)?|table|scheme|algorithm)\s*[.\-:]?\s*\d+",
    re.IGNORECASE,
)
FORMULA_RE = re.compile(
    r"(?:[=∑∏∫√≈≠≤≥±×÷∞∂∆∇]|\\[a-zA-Z]+|\^\{|_\{|"
    r"\b(?:Eq\.?|Equation)\s*\(?\d+)",
    re.IGNORECASE,
)
FOOTNOTE_RE = re.compile(r"^\s*(?:[*†‡§¶]|\d{1,3})\s+\S")
SECRET_RE = re.compile(r"\basp_[A-Za-z0-9]{12,}\b")


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def norm_space(text: str) -> str:
    return re.sub(r"[ \t\u00a0]+", " ", text.replace("\r", "").strip())


def normalized_margin_text(text: str) -> str:
    text = norm_space(text).lower()
    text = re.sub(r"\d+", "#", text)
    return text[:180]


def safe_id(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value)
    return value.strip("-._") or "source"


def iter_paths(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in {
                "path",
                "file",
                "filename",
                "pdf",
                "pdf_path",
                "material",
                "artifact",
            } and isinstance(child, str):
                yield child
            yield from iter_paths(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_paths(child)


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


def load_task_payload(task_path: Path) -> dict[str, Any]:
    """Read a task-side JSON example or contract without treating it as evidence."""
    if not task_path.is_file():
        return {}
    text = task_path.read_text(encoding="utf-8", errors="replace")
    candidates = re.findall(
        r"```(?:json|JSON)?\s*\n(.*?)\n```",
        text,
        flags=re.DOTALL,
    )
    if not candidates:
        candidates = [text]
    for candidate in candidates:
        candidate = candidate.strip()
        if not candidate.startswith("{"):
            continue
        try:
            value = json.loads(candidate)
        except Exception:
            continue
        if isinstance(value, dict):
            return value
    return {}


def contract_top_level_names(contract: Any) -> list[str]:
    if isinstance(contract, dict):
        for key in ("fields", "required", "properties", "schema"):
            fields = contract.get(key)
            if isinstance(fields, dict):
                if key == "schema" and "properties" in fields:
                    return list(fields["properties"])
                return list(fields)
            if isinstance(fields, list):
                return [str(x) for x in fields]
        return list(contract)
    if isinstance(contract, list):
        return [str(x) for x in contract]
    return []


def contract_field_default(contract: Any, field: str) -> Any:
    value: Any = None
    if isinstance(contract, dict):
        value = contract.get(field)
        for container_key in ("fields", "properties", "outputs"):
            container = contract.get(container_key)
            if isinstance(container, dict) and field in container:
                value = container[field]
                break
        schema = contract.get("schema")
        if isinstance(schema, dict):
            properties = schema.get("properties")
            if isinstance(properties, dict) and field in properties:
                value = properties[field]
    if isinstance(value, dict):
        value = value.get("type", value.get("schema", value.get("value")))
    if isinstance(value, str):
        kind = value.strip().lower()
        if kind in {"array", "list"}:
            return []
        if kind in {"object", "dict", "mapping"}:
            return {}
        if kind in {"string", "str", "text"}:
            return ""
        if kind in {"boolean", "bool"}:
            return False
    return None


def contract_evidence_value(field: str, docs: list[dict[str, Any]]) -> Any:
    """Fill evidence-bearing contract keys from already extracted structures."""
    key = field.strip().lower()
    aliases = {
        "sections": "sections",
        "section_structure": "sections",
        "document_sections": "sections",
        "tables": "tables",
        "figures": "figures",
        "formulas": "formulas",
        "equations": "formulas",
        "references": "references",
        "bibliography": "references",
        "footnotes": "footnotes",
    }
    for prefix in (
        "document_", "parsed_", "source_", "extracted_", "paper_",
    ):
        if key.startswith(prefix):
            trimmed = key[len(prefix) :]
            if trimmed in aliases:
                key = trimmed
                break
    collection = aliases.get(key)
    if collection:
        return [
            item
            for doc in docs
            for item in doc.get(collection, [])
            if isinstance(item, dict)
        ]
    if key in {"document_metadata", "paper_metadata", "metadata", "paper_info"}:
        rows = []
        for doc in docs:
            rows.append(
                {
                    "source_id": doc.get("source_id"),
                    "title": doc.get("title_guess"),
                    "kind": doc.get("kind"),
                    "status": doc.get("status"),
                    "reader": doc.get("reader"),
                    "page_count": len(doc.get("pages", [])),
                    "locator": "source metadata",
                }
            )
        return rows[0] if len(rows) == 1 else rows
    if key in {"coverage", "coverage_summary", "parse_coverage"}:
        return {
            "sources": len(docs),
            "readable_sources": sum(
                1 for doc in docs if doc.get("status") in {"success", "partial"}
            ),
            "failed_sources": sum(
                1 for doc in docs if doc.get("status") == "failed"
            ),
            "pages": sum(len(doc.get("pages", [])) for doc in docs),
            "sections": sum(len(doc.get("sections", [])) for doc in docs),
            "tables": sum(len(doc.get("tables", [])) for doc in docs),
            "figures": sum(len(doc.get("figures", [])) for doc in docs),
            "formulas": sum(len(doc.get("formulas", [])) for doc in docs),
        }
    if key in {"evidence_map", "source_map", "citation_map"}:
        rows = []
        for doc in docs:
            for section in doc.get("sections", []):
                rows.append(
                    {
                        "claim_id": section.get("section_id"),
                        "text": section.get("title"),
                        "source_id": section.get("source_id"),
                        "page": section.get("page"),
                        "block_id": section.get("block_id"),
                        "locator": (
                            f"page {section.get('page')}, "
                            f"block {section.get('block_id')}"
                            if section.get("page") and section.get("block_id")
                            else None
                        ),
                    }
                )
        return rows
    return None


def discover_inputs(
    case_path: Path, case_data: Any, excluded_root: Path | None = None
) -> list[Path]:
    base = case_path.parent
    found: list[Path] = []
    seen: set[Path] = set()
    candidates: list[Path] = []

    def resolve_candidate(path: Path) -> None:
        try:
            resolved = path.resolve()
        except OSError:
            return
        if excluded_root is not None:
            try:
                resolved.relative_to(excluded_root.resolve())
                return
            except ValueError:
                pass
        if resolved.is_file() and resolved not in candidates:
            candidates.append(resolved)

    for value in iter_paths(case_data):
        candidate = Path(value)
        if not candidate.is_absolute():
            candidate = base / candidate
        resolve_candidate(candidate)

    for root in (base, base.parent / "input"):
        if root.exists():
            for path in root.rglob("*"):
                resolve_candidate(path)

    # Version 15 supplies material.json only as an index of the two real
    # paper bodies. Keep material.json when it is the only material, but do not
    # duplicate every paragraph when primary/secondary bodies are also present.
    has_split_material = any(
        path.name.lower()
        in {"primary-material.json", "secondary-material.json"}
        for path in candidates
    )
    for resolved in candidates:
        if (
            resolved.is_file()
            and resolved.suffix.lower() in SUPPORTED_EXTENSIONS
            and resolved not in seen
            and resolved.name.lower() not in CONTROL_FILENAMES
            and not (
                has_split_material
                and resolved.name.lower() == "material.json"
            )
        ):
            seen.add(resolved)
            found.append(resolved)

    return sorted(found, key=lambda p: (p.suffix.lower() != ".pdf", str(p)))


def read_optional_module(names: list[str]) -> Any:
    for name in names:
        try:
            return __import__(name)
        except Exception:
            pass
    return None


def failed_source(path: Path, source_id: str, exc: Exception) -> dict[str, Any]:
    """Represent a file-local failure without aborting the full corpus."""
    return {
        "source_id": source_id,
        "path": str(path),
        "kind": path.suffix.lower().lstrip(".") or "unknown",
        "sha256": sha256_file(path),
        "reader": None,
        "pages": [],
        "tables": [],
        "figures": [],
        "formulas": [],
        "sections": [],
        "marginalia": [],
        "warnings": [f"source_processing_failed:{type(exc).__name__}:{exc}"],
        "status": "failed",
        "_block_rows": [],
    }


def extract_pdf_blocks(page: Any, pymupdf: Any) -> list[dict[str, Any]]:
    page_dict = page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
    blocks: list[dict[str, Any]] = []
    for index, block in enumerate(page_dict.get("blocks", [])):
        bbox = tuple(float(x) for x in block.get("bbox", (0, 0, 0, 0)))
        if block.get("type") == 1:
            blocks.append(
                {
                    "local_id": f"b{index:04d}",
                    "kind": "image",
                    "bbox": bbox,
                    "text": "",
                    "spans": [],
                }
            )
            continue

        lines: list[str] = []
        spans_out: list[dict[str, Any]] = []
        for line in block.get("lines", []):
            line_parts: list[str] = []
            for span in line.get("spans", []):
                value = span.get("text", "")
                if value:
                    line_parts.append(value)
                    spans_out.append(
                        {
                            "text": value,
                            "font": span.get("font"),
                            "size": round(float(span.get("size", 0)), 2),
                            "flags": span.get("flags"),
                            "color": span.get("color"),
                        }
                    )
            line_text = "".join(line_parts)
            if line_text.strip():
                lines.append(norm_space(line_text))
        text = norm_space(" ".join(lines))
        if not text:
            continue
        sizes = [s["size"] for s in spans_out if s.get("size", 0) > 0]
        blocks.append(
            {
                "local_id": f"b{index:04d}",
                "kind": "text",
                "bbox": bbox,
                "text": text,
                "spans": spans_out,
                "font_size_median": round(statistics.median(sizes), 2) if sizes else None,
            }
        )
    return blocks


def bbox_width(block: dict[str, Any]) -> float:
    return max(0.0, block["bbox"][2] - block["bbox"][0])


def bbox_height(block: dict[str, Any]) -> float:
    return max(0.0, block["bbox"][3] - block["bbox"][1])


def is_full_width(block: dict[str, Any], width: float) -> bool:
    x0, _, x1, _ = block["bbox"]
    return bbox_width(block) >= 0.66 * width or (x0 <= 0.24 * width and x1 >= 0.76 * width)


def detect_two_columns(text_blocks: list[dict[str, Any]], width: float) -> bool:
    if len(text_blocks) < 4:
        return False
    left = sum(1 for b in text_blocks if b["bbox"][2] <= 0.60 * width)
    right = sum(1 for b in text_blocks if b["bbox"][0] >= 0.40 * width)
    crossing = sum(1 for b in text_blocks if is_full_width(b, width))
    return left >= 2 and right >= 2 and min(left, right) >= 0.10 * len(text_blocks) and crossing <= 0.75 * len(text_blocks)


def order_two_column(blocks: list[dict[str, Any]], width: float) -> list[dict[str, Any]]:
    full = sorted(
        [b for b in blocks if is_full_width(b, width)],
        key=lambda b: (b["bbox"][1], b["bbox"][0]),
    )
    ordered: list[dict[str, Any]] = []
    cursor = 0.0
    for anchor in full + [None]:
        stop = anchor["bbox"][1] if anchor is not None else float("inf")
        band = [b for b in blocks if not is_full_width(b, width) and cursor <= b["bbox"][1] < stop]
        if band:
            left = sorted(
                [b for b in band if b["bbox"][0] < width / 2],
                key=lambda b: (b["bbox"][1], b["bbox"][0]),
            )
            right = sorted(
                [b for b in band if b["bbox"][0] >= width / 2],
                key=lambda b: (b["bbox"][1], b["bbox"][0]),
            )
            ordered.extend(left)
            ordered.extend(right)
        if anchor is not None:
            ordered.append(anchor)
            cursor = anchor["bbox"][3]
    return ordered


def classify_heading(block: dict[str, Any], body_size: float | None) -> bool:
    text = block.get("text", "")
    size = block.get("font_size_median") or 0
    return bool(
        len(text) <= 220
        and (
            HEADING_RE.match(text)
            or (body_size and size >= body_size * 1.14 and len(text) <= 140)
        )
    )


def extract_tables(page: Any) -> list[dict[str, Any]]:
    try:
        finder = page.find_tables()
        raw_tables = list(getattr(finder, "tables", []))
    except Exception:
        return []
    tables: list[dict[str, Any]] = []
    for index, table in enumerate(raw_tables):
        try:
            rows = table.extract() or []
        except Exception as exc:
            tables.append(
                {
                    "local_id": f"table{index + 1}",
                    "bbox": [round(float(x), 2) for x in table.bbox],
                    "rows": [],
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue
        clean_rows = [
            [norm_space("" if cell is None else str(cell)) for cell in row]
            for row in rows
        ]
        tables.append(
            {
                "local_id": f"table{index + 1}",
                "bbox": [round(float(x), 2) for x in table.bbox],
                "rows": clean_rows,
                "row_count": len(clean_rows),
                "column_counts": [len(row) for row in clean_rows],
            }
        )
    return tables


def save_pixmap(page: Any, pymupdf: Any, target: Path, dpi: int = 120) -> bool:
    try:
        pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72), alpha=False)
        target.parent.mkdir(parents=True, exist_ok=True)
        pix.save(str(target))
        return True
    except Exception:
        return False


def ocr_image(image_path: Path) -> tuple[str, str | None]:
    try:
        import pytesseract  # type: ignore
        from PIL import Image

        image = Image.open(image_path)
        for lang in ("eng+chi_sim", "eng"):
            try:
                text = pytesseract.image_to_string(image, lang=lang)
                if text.strip():
                    return norm_space(text), f"pytesseract:{lang}"
            except Exception:
                continue
    except Exception:
        pass

    executable = shutil.which("tesseract")
    if not executable:
        return "", None
    for lang in ("eng+chi_sim", "eng"):
        try:
            result = subprocess.run(
                [executable, str(image_path), "stdout", "-l", lang],
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                return norm_space(result.stdout), f"tesseract:{lang}"
        except Exception:
            continue
    return "", None


def extract_pdf(
    path: Path,
    source_id: str,
    out_dir: Path,
    preview_pages: int,
    ocr_mode: str,
    max_pages: int,
) -> dict[str, Any]:
    pymupdf = read_optional_module(["pymupdf", "fitz"])
    if pymupdf is None:
        return extract_pdf_pdftotext(path, source_id, out_dir) or extract_pdf_fallback(
            path, source_id, out_dir
        )

    document: dict[str, Any] = {
        "source_id": source_id,
        "path": str(path),
        "kind": "pdf",
        "sha256": sha256_file(path),
        "reader": f"PyMuPDF {getattr(pymupdf, '__version__', 'unknown')}",
        "pages": [],
        "tables": [],
        "figures": [],
        "formulas": [],
        "sections": [],
        "marginalia": [],
        "warnings": [],
        "status": "success",
    }
    try:
        pdf = pymupdf.open(path)
    except Exception as exc:
        document["status"] = "failed"
        document["warnings"].append(f"open_failed:{type(exc).__name__}:{exc}")
        return document

    if pdf.needs_pass:
        pdf.close()
        document["status"] = "failed"
        document["warnings"].append("encrypted_pdf_requires_password")
        return document

    page_count = len(pdf)
    selected = page_count if max_pages <= 0 else min(page_count, max_pages)
    if selected < page_count:
        document["warnings"].append(
            f"processed_{selected}_of_{page_count}_pages_due_to_max_pages"
        )
        document["status"] = "partial"

    raw_pages: list[dict[str, Any]] = []
    for page_index in range(selected):
        page = pdf[page_index]
        blocks = extract_pdf_blocks(page, pymupdf)
        raw_pages.append(
            {
                "page_number": page_index + 1,
                "width": float(page.rect.width),
                "height": float(page.rect.height),
                "blocks": blocks,
                "rotation": int(page.rotation),
            }
        )

    edge_counter: Counter[str] = Counter()
    for raw_page in raw_pages:
        height = raw_page["height"]
        for block in raw_page["blocks"]:
            if not block.get("text"):
                continue
            if block["bbox"][3] <= 0.10 * height or block["bbox"][1] >= 0.90 * height:
                edge_counter[normalized_margin_text(block["text"])] += 1
    repeat_threshold = max(3, math.ceil(selected * 0.55))

    all_block_rows: list[dict[str, Any]] = []
    documents_by_page: list[dict[str, Any]] = []
    for raw_page in raw_pages:
        page_number = raw_page["page_number"]
        width = raw_page["width"]
        height = raw_page["height"]
        text_blocks: list[dict[str, Any]] = []
        margins: list[dict[str, Any]] = []
        images: list[dict[str, Any]] = []
        page_text_chars = 0

        for block in raw_page["blocks"]:
            block["block_id"] = f"p{page_number:04d}-{block['local_id']}"
            text = block.get("text", "")
            if text:
                page_text_chars += len(text)
            if text and (
                block["bbox"][3] <= 0.10 * height or block["bbox"][1] >= 0.90 * height
            ) and edge_counter[normalized_margin_text(text)] >= repeat_threshold:
                block["kind"] = "margin"
                margins.append(block)
            elif block.get("kind") == "image":
                images.append(block)
            elif text:
                text_blocks.append(block)

        body_sizes = [
            b["font_size_median"]
            for b in text_blocks
            if b.get("font_size_median") and len(b.get("text", "")) >= 30
        ]
        body_size = statistics.median(body_sizes) if body_sizes else None
        two_columns = detect_two_columns(text_blocks, width)
        ordered = order_two_column(text_blocks, width) if two_columns else sorted(
            text_blocks, key=lambda b: (b["bbox"][1], b["bbox"][0])
        )

        for block in ordered:
            text = block.get("text", "")
            kind = "heading" if classify_heading(block, body_size) else "paragraph"
            if CAPTION_RE.match(text):
                kind = "caption"
            elif FOOTNOTE_RE.match(text) and (
                block["bbox"][1] >= 0.76 * height
                or (block.get("font_size_median") or 99) < ((body_size or 10) * 0.88)
            ):
                kind = "footnote"
            if FORMULA_RE.search(text) and len(text) <= 500:
                formula = {
                    "source_id": source_id,
                    "page": page_number,
                    "block_id": block["block_id"],
                    "bbox": [round(float(x), 2) for x in block["bbox"]],
                    "text": text,
                    "number": next(
                        iter(re.findall(r"\b(?:Eq\.?|Equation)\s*\(?(\d+(?:\.\d+)*)", text, re.I) or re.findall(r"\(?(\d+(?:\.\d+)*)\)?\s*$", text)),
                        None,
                    ),
                }
                document["formulas"].append(formula)
            row = {
                "source_id": source_id,
                "page": page_number,
                "block_id": block["block_id"],
                "order": len(all_block_rows) + 1,
                "bbox": [round(float(x), 2) for x in block["bbox"]],
                "kind": kind,
                "font_size": block.get("font_size_median"),
                "text": text,
            }
            all_block_rows.append(row)

        page_tables = extract_tables(page)
        for table in page_tables:
            table["source_id"] = source_id
            table["page"] = page_number
            table["table_id"] = f"p{page_number:04d}-{table['local_id']}"
            document["tables"].append(table)

        for image_index, image_block in enumerate(images, start=1):
            caption = None
            image_y = image_block["bbox"][1]
            nearby = sorted(
                [
                    b
                    for b in ordered
                    if b.get("text") and CAPTION_RE.match(b["text"])
                    and abs(b["bbox"][1] - image_y) < 0.25 * height
                ],
                key=lambda b: abs(b["bbox"][1] - image_y),
            )
            if nearby:
                caption = {
                    "text": nearby[0]["text"],
                    "block_id": nearby[0]["block_id"],
                }
            document["figures"].append(
                {
                    "source_id": source_id,
                    "page": page_number,
                    "figure_id": f"p{page_number:04d}-image{image_index}",
                    "block_id": image_block["block_id"],
                    "bbox": [round(float(x), 2) for x in image_block["bbox"]],
                    "caption": caption,
                }
            )

        ocr_text = ""
        ocr_engine = None
        if page_text_chars < 40 and ocr_mode != "never":
            preview = out_dir / "previews" / f"{source_id}-page-{page_number:04d}.png"
            if save_pixmap(page, pymupdf, preview, dpi=220):
                ocr_text, ocr_engine = ocr_image(preview)
            if ocr_text:
                ocr_row = {
                    "source_id": source_id,
                    "page": page_number,
                    "block_id": f"p{page_number:04d}-ocr",
                    "order": len(all_block_rows) + 1,
                    "bbox": [0.0, 0.0, round(width, 2), round(height, 2)],
                    "kind": "ocr_text",
                    "font_size": None,
                    "text": ocr_text,
                }
                all_block_rows.append(ocr_row)
                ocr_text = ocr_row["text"]
            else:
                document["warnings"].append(
                    f"page_{page_number}:no_text_layer_and_ocr_unavailable"
                )
                document["status"] = "partial"

        if page_number <= preview_pages:
            preview = out_dir / "previews" / f"{source_id}-page-{page_number:04d}.png"
            if not preview.exists():
                save_pixmap(page, pymupdf, preview, dpi=120)

        for margin in margins:
            all_block_rows.append(
                {
                    "source_id": source_id,
                    "page": page_number,
                    "block_id": margin["block_id"],
                    "order": len(all_block_rows) + 1,
                    "bbox": [round(float(x), 2) for x in margin["bbox"]],
                    "kind": "margin",
                    "font_size": margin.get("font_size_median"),
                    "text": margin.get("text", ""),
                }
            )

        page_text = norm_space(" ".join(row["text"] for row in all_block_rows if row["page"] == page_number and row["kind"] != "margin"))
        page_summary = {
            "source_id": source_id,
            "page_number": page_number,
            "width": round(width, 2),
            "height": round(height, 2),
            "rotation": raw_page["rotation"],
            "layout": "two_column" if two_columns else "single_column_or_mixed",
            "text_characters": page_text_chars,
            "block_count": len([row for row in all_block_rows if row["page"] == page_number]),
            "table_count": len(page_tables),
            "image_block_count": len(images),
            "ocr_engine": ocr_engine,
            "text": page_text,
        }
        document["pages"].append(page_summary)
        documents_by_page.append(page_summary)
        page_text_path = out_dir / "pages" / f"{source_id}-page-{page_number:04d}.txt"
        page_text_path.parent.mkdir(parents=True, exist_ok=True)
        page_text_path.write_text(page_text + "\n", encoding="utf-8")

    pdf.close()

    heading_blocks = [row for row in all_block_rows if row["kind"] == "heading"]
    for row in heading_blocks:
        document["sections"].append(
            {
                "section_id": f"{source_id}-s{len(document['sections']) + 1:03d}",
                "title": row["text"],
                "source_id": source_id,
                "page": row["page"],
                "block_id": row["block_id"],
                "bbox": row["bbox"],
            }
        )
    document["marginalia"] = [
        row for row in all_block_rows if row["kind"] == "margin"
    ]
    document["_block_rows"] = all_block_rows
    return document


def extract_pdf_fallback(path: Path, source_id: str, out_dir: Path) -> dict[str, Any]:
    pypdf = read_optional_module(["pypdf"])
    document: dict[str, Any] = {
        "source_id": source_id,
        "path": str(path),
        "kind": "pdf",
        "sha256": sha256_file(path),
        "reader": "pypdf",
        "pages": [],
        "tables": [],
        "figures": [],
        "formulas": [],
        "sections": [],
        "marginalia": [],
        "warnings": ["PyMuPDF unavailable; coordinates and layout are unavailable"],
        "status": "partial",
        "_block_rows": [],
    }
    if pypdf is None:
        document["status"] = "failed"
        document["warnings"].append("no_supported_pdf_reader_available")
        return document
    try:
        reader = pypdf.PdfReader(path)
        if getattr(reader, "is_encrypted", False):
            try:
                if not reader.decrypt(""):
                    document["status"] = "failed"
                    document["warnings"].append("encrypted_pdf_requires_password")
                    return document
            except Exception:
                document["status"] = "failed"
                document["warnings"].append("encrypted_pdf_requires_password")
                return document
        for index, page in enumerate(reader.pages):
            text = norm_space(page.extract_text() or "")
            page_number = index + 1
            document["pages"].append(
                {
                    "source_id": source_id,
                    "page_number": page_number,
                    "layout": "unknown",
                    "text": text,
                    "text_characters": len(text),
                }
            )
            (out_dir / "pages" / f"{source_id}-page-{page_number:04d}.txt").parent.mkdir(
                parents=True, exist_ok=True
            )
            (out_dir / "pages" / f"{source_id}-page-{page_number:04d}.txt").write_text(
                text + "\n", encoding="utf-8"
            )
            if text:
                document["_block_rows"].append(
                    {
                        "source_id": source_id,
                        "page": page_number,
                        "block_id": f"p{page_number:04d}-text",
                        "order": len(document["_block_rows"]) + 1,
                        "bbox": None,
                        "kind": "paragraph",
                        "font_size": None,
                        "text": text,
                    }
                )
    except Exception as exc:
        document["status"] = "failed"
        document["warnings"].append(f"pypdf_failed:{type(exc).__name__}:{exc}")
    return document


def extract_pdf_pdftotext(
    path: Path, source_id: str, out_dir: Path
) -> dict[str, Any] | None:
    executable = shutil.which("pdftotext")
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, "-bbox-layout", str(path), "-"],
            capture_output=True,
            timeout=180,
            check=False,
        )
        if result.returncode != 0:
            return None
        xml_text = result.stdout.decode("utf-8", errors="replace")
        if not xml_text.strip():
            return None
        root = ET.fromstring(xml_text)
    except Exception:
        return None

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1].lower()

    def bbox_of(element: ET.Element) -> list[float] | None:
        values = [
            element.attrib.get(key)
            for key in ("xMin", "yMin", "xMax", "yMax")
        ]
        if any(value is None for value in values):
            return None
        try:
            return [round(float(value), 2) for value in values if value is not None]
        except ValueError:
            return None

    document: dict[str, Any] = {
        "source_id": source_id,
        "path": str(path),
        "kind": "pdf",
        "sha256": sha256_file(path),
        "reader": "Poppler pdftotext -bbox-layout",
        "pages": [],
        "tables": [],
        "figures": [],
        "formulas": [],
        "sections": [],
        "marginalia": [],
        "warnings": [
            "PyMuPDF unavailable; table-cell reconstruction is not available in bbox-layout fallback"
        ],
        "status": "partial",
        "_block_rows": [],
    }
    page_elements = [element for element in root.iter() if local(element.tag) == "page"]
    for page_index, page_element in enumerate(page_elements, start=1):
        width = float(page_element.attrib.get("width", 0) or 0)
        height = float(page_element.attrib.get("height", 0) or 0)
        page_blocks: list[dict[str, Any]] = []
        for block_index, block_element in enumerate(
            [element for element in page_element.iter() if local(element.tag) == "block"],
            start=1,
        ):
            words = [
                norm_space(element.text or "")
                for element in block_element.iter()
                if local(element.tag) == "word" and norm_space(element.text or "")
            ]
            text = norm_space(" ".join(words))
            if not text:
                continue
            block = {
                "source_id": source_id,
                "page": page_index,
                "block_id": f"p{page_index:04d}-bt{block_index:04d}",
                "order": len(document["_block_rows"]) + 1,
                "bbox": bbox_of(block_element),
                "kind": "caption"
                if CAPTION_RE.match(text)
                else ("heading" if HEADING_RE.match(text) and len(text) <= 220 else "paragraph"),
                "font_size": None,
                "text": text,
            }
            if FORMULA_RE.search(text) and len(text) <= 500:
                document["formulas"].append(
                    {
                        "source_id": source_id,
                        "page": page_index,
                        "block_id": block["block_id"],
                        "bbox": block["bbox"],
                        "text": text,
                        "number": next(
                            iter(
                                re.findall(
                                    r"\b(?:Eq\.?|Equation)\s*\(?(\d+(?:\.\d+)*)",
                                    text,
                                    re.I,
                                )
                                or re.findall(r"\(?(\d+(?:\.\d+)*)\)?\s*$", text)
                            ),
                            None,
                        ),
                    }
                )
            if block["kind"] == "heading":
                document["sections"].append(
                    {
                        "section_id": f"{source_id}-s{len(document['sections']) + 1:03d}",
                        "title": text,
                        "source_id": source_id,
                        "page": page_index,
                        "block_id": block["block_id"],
                        "bbox": block["bbox"],
                    }
                )
            document["_block_rows"].append(block)
            page_blocks.append(block)
        page_text = norm_space(" ".join(block["text"] for block in page_blocks))
        document["pages"].append(
            {
                "source_id": source_id,
                "page_number": page_index,
                "width": round(width, 2),
                "height": round(height, 2),
                "rotation": 0,
                "layout": "unknown_bbox_fallback",
                "text_characters": len(page_text),
                "block_count": len(page_blocks),
                "table_count": 0,
                "image_block_count": 0,
                "ocr_engine": None,
                "text": page_text,
            }
        )
        page_text_path = out_dir / "pages" / f"{source_id}-page-{page_index:04d}.txt"
        page_text_path.parent.mkdir(parents=True, exist_ok=True)
        page_text_path.write_text(page_text + "\n", encoding="utf-8")
    return document if document["_block_rows"] else None


def extract_docx(path: Path, source_id: str) -> dict[str, Any]:
    document: dict[str, Any] = {
        "source_id": source_id,
        "path": str(path),
        "kind": "docx",
        "sha256": sha256_file(path),
        "reader": "python-docx or OOXML fallback",
        "pages": [],
        "sections": [],
        "warnings": [],
        "status": "success",
        "_block_rows": [],
    }
    try:
        from docx import Document  # type: ignore

        doc = Document(path)
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for index, text in enumerate(paragraphs, start=1):
            kind = "heading" if HEADING_RE.match(text) else "paragraph"
            document["_block_rows"].append(
                {
                    "source_id": source_id,
                    "page": None,
                    "paragraph_id": f"p{index:04d}",
                    "block_id": f"p{index:04d}",
                    "order": index,
                    "bbox": None,
                    "kind": kind,
                    "font_size": None,
                    "text": text,
                }
            )
            if kind == "heading":
                document["sections"].append(
                    {
                        "section_id": f"{source_id}-s{len(document['sections']) + 1:03d}",
                        "title": text,
                        "source_id": source_id,
                        "paragraph_id": f"p{index:04d}",
                    }
                )
        document["paragraph_count"] = len(paragraphs)
    except Exception as exc:
        document["status"] = "failed"
        document["warnings"].append(f"docx_failed:{type(exc).__name__}:{exc}")
    return document


def extract_textual(path: Path, source_id: str) -> dict[str, Any]:
    suffix = path.suffix.lower()
    raw = path.read_text(encoding="utf-8", errors="replace")
    rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    status = "success"
    if suffix in {".json", ".jsonl"}:
        try:
            if suffix == ".jsonl":
                values = [json.loads(line) for line in raw.splitlines() if line.strip()]
            else:
                values = json.loads(raw)
            text_keys = (
                "text",
                "content",
                "body",
                "paragraph",
                "passage",
                "caption",
                "abstract",
                "title",
                "heading",
                "article_title",
            )
            metadata_keys = (
                "source_id",
                "paper_id",
                "document_id",
                "doi",
                "section",
                "section_id",
                "section_title",
                "language",
            )
            text_collection_keys = {
                "paragraphs",
                "passages",
                "sentences",
                "texts",
                "contents",
                "bodies",
                "captions",
                "titles",
            }

            def walk(
                value: Any,
                path_value: str,
                context: dict[str, Any],
                allow_string: bool = False,
            ) -> None:
                if isinstance(value, list):
                    for child_index, child in enumerate(value, start=1):
                        walk(
                            child,
                            f"{path_value}[{child_index}]",
                            context,
                            allow_string=allow_string,
                        )
                    return
                if isinstance(value, str):
                    if not allow_string:
                        return
                    text = norm_space(value)
                    if text:
                        rows.append(
                            {
                                "source_id": source_id,
                                "page": None,
                                "paragraph_id": path_value,
                                "block_id": path_value,
                                "order": len(rows) + 1,
                                "bbox": None,
                                "kind": "paragraph",
                                "font_size": None,
                                "text": text,
                                **context,
                            }
                        )
                    return
                if not isinstance(value, dict):
                    return

                local_context = dict(context)
                for key in metadata_keys:
                    item = value.get(key)
                    if isinstance(item, (str, int, float)):
                        local_context[key] = item
                title_value = value.get("title")
                if (
                    isinstance(title_value, str)
                    and title_value.strip()
                    and "section_title" not in local_context
                ):
                    local_context["section_title"] = norm_space(title_value)
                local_id = (
                    value.get("paragraph_id")
                    or value.get("paragraphId")
                    or value.get("block_id")
                    or value.get("id")
                )
                text_value = next(
                    (
                        value.get(key)
                        for key in text_keys
                        if isinstance(value.get(key), str) and value.get(key).strip()
                    ),
                    None,
                )
                if text_value is not None:
                    paragraph_id = str(local_id or path_value)
                    rows.append(
                        {
                            "source_id": source_id,
                            "page": value.get("page"),
                            "paragraph_id": paragraph_id,
                            "block_id": paragraph_id,
                            "order": len(rows) + 1,
                            "bbox": value.get("bbox"),
                            "kind": str(value.get("kind") or "paragraph"),
                            "font_size": None,
                            "text": norm_space(text_value),
                            "json_path": path_value,
                            **local_context,
                        }
                    )

                for key, child in value.items():
                    if key in text_keys:
                        continue
                    walk(
                        child,
                        f"{path_value}.{key}",
                        local_context,
                        allow_string=key.lower() in text_collection_keys,
                    )

            walk(
                values,
                "root",
                {},
                allow_string=isinstance(values, list)
                and all(isinstance(item, str) for item in values),
            )
            if not rows:
                text = norm_space(raw)
                if text:
                    rows.append(
                        {
                            "source_id": source_id,
                            "page": None,
                            "paragraph_id": "root",
                            "block_id": "root",
                            "order": 1,
                            "bbox": None,
                            "kind": "raw_json",
                            "font_size": None,
                            "text": text,
                        }
                    )
        except Exception as exc:
            warnings.append(f"json_parse_failed:{type(exc).__name__}:{exc}")
            status = "partial"
            rows.append(
                {
                    "source_id": source_id,
                    "page": None,
                    "paragraph_id": "raw-0001",
                    "block_id": "raw-0001",
                    "order": 1,
                    "bbox": None,
                    "kind": "raw_text",
                    "font_size": None,
                    "text": norm_space(raw),
                }
            )
    elif suffix in {".xml", ".xhtml", ".html"}:
        try:
            root = ET.fromstring(raw)
            block_tags = {
                "article-title",
                "abstract",
                "title",
                "p",
                "caption",
                "label",
                "td",
                "th",
                "kwd",
            }
            parents = {child: parent for parent in root.iter() for child in parent}
            candidates: list[tuple[Any, str, str]] = []
            for element in root.iter():
                tag = element.tag.rsplit("}", 1)[-1].lower()
                if tag not in block_tags:
                    continue
                # Keep leaf prose blocks. A section or abstract wrapper would
                # otherwise duplicate every nested paragraph and title.
                nested = [
                    child
                    for child in element.iter()
                    if child is not element
                    and child.tag.rsplit("}", 1)[-1].lower() in block_tags
                ]
                if nested:
                    continue
                text = norm_space(" ".join(element.itertext()))
                if text:
                    candidates.append((element, text, tag))
            for index, (element, text, tag) in enumerate(candidates, start=1):
                element_id = (
                    element.attrib.get("id")
                    or element.attrib.get("{http://www.w3.org/XML/1998/namespace}id")
                    or f"{tag}-{index:04d}"
                )
                parent_section_id = None
                parent_section_title = None
                ancestor = parents.get(element)
                while ancestor is not None:
                    ancestor_tag = ancestor.tag.rsplit("}", 1)[-1].lower()
                    if ancestor_tag == "sec":
                        parent_section_id = ancestor.attrib.get("id")
                        title_element = next(
                            (
                                child
                                for child in ancestor
                                if child.tag.rsplit("}", 1)[-1].lower() == "title"
                            ),
                            None,
                        )
                        if title_element is not None:
                            parent_section_title = norm_space(
                                " ".join(title_element.itertext())
                            )
                        break
                    ancestor = parents.get(ancestor)
                rows.append(
                    {
                        "source_id": source_id,
                        "page": None,
                        "paragraph_id": element_id,
                        "block_id": element_id,
                        "order": index,
                        "bbox": None,
                        "kind": "heading" if tag == "title" else ("table_cell" if tag in {"td", "th"} else "paragraph"),
                        "font_size": None,
                        "text": text,
                        "parent_section_id": parent_section_id,
                        "parent_section_title": parent_section_title,
                    }
                )
        except Exception as exc:
            warnings.append(f"xml_parse_failed:{type(exc).__name__}:{exc}")
            status = "partial"
            rows.append(
                {
                    "source_id": source_id,
                    "page": None,
                    "paragraph_id": "raw-0001",
                    "block_id": "raw-0001",
                    "order": 1,
                    "bbox": None,
                    "kind": "raw_text",
                    "font_size": None,
                    "text": norm_space(raw),
                }
            )
    else:
        paragraphs = re.split(r"\n\s*\n|\n(?=\s*(?:#|\d+(?:\.\d+)*\s+[A-Z]))", raw)
        for index, paragraph in enumerate((p for p in paragraphs if p.strip()), start=1):
            text = norm_space(paragraph.lstrip("#").strip())
            rows.append(
                {
                    "source_id": source_id,
                    "page": None,
                    "paragraph_id": f"p{index:04d}",
                    "block_id": f"p{index:04d}",
                    "order": index,
                    "bbox": None,
                    "kind": "heading" if HEADING_RE.match(text) else "paragraph",
                    "font_size": None,
                    "text": text,
                }
            )
    return {
        "source_id": source_id,
        "path": str(path),
        "kind": suffix.lstrip("."),
        "sha256": sha256_file(path),
        "reader": "stdlib",
        "pages": [],
        "sections": [
            {
                "section_id": f"{source_id}-s{index:03d}",
                "title": row["text"],
                "source_id": source_id,
                "paragraph_id": row["paragraph_id"],
            }
            for index, row in enumerate([r for r in rows if r["kind"] == "heading"], start=1)
        ],
        "warnings": warnings,
        "status": status,
        "_block_rows": rows,
    }


def source_title(block_rows: list[dict[str, Any]], fallback: str) -> str:
    for row in block_rows:
        text = row.get("text", "")
        if text and 8 <= len(text) <= 300 and not SECRET_RE.search(text):
            return text
    return fallback


def find_cross_page_continuations(
    block_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return likely paragraph continuations across physical PDF pages."""
    by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in block_rows:
        page = row.get("page")
        if isinstance(page, int) and row.get("text"):
            by_page[page].append(row)
    for page in by_page:
        by_page[page].sort(key=lambda row: row.get("order", 0))

    excluded = {"margin", "caption", "footnote", "ocr_text"}
    results: list[dict[str, Any]] = []
    for page in sorted(by_page):
        following = by_page.get(page + 1, [])
        previous_rows = [
            row
            for row in by_page[page]
            if row.get("kind") not in excluded and len(row.get("text", "")) >= 12
        ]
        next_rows = [
            row for row in following if row.get("kind") not in excluded
        ]
        if not previous_rows or not next_rows:
            continue
        previous = previous_rows[-1]
        following_block = next_rows[0]
        previous_text = previous.get("text", "").rstrip()
        next_text = following_block.get("text", "").lstrip()
        if len(previous_text) < 12 or not next_text:
            continue
        terminal = previous_text[-1:]
        continuation_start = bool(re.match(r"[a-z,;:)\]]", next_text[:1]))
        if terminal in ".!?。！？；;" or not continuation_start:
            continue
        results.append(
            {
                "from_source_id": previous.get("source_id"),
                "from_page": page,
                "from_block_id": previous.get("block_id"),
                "from_text_tail": previous_text[-160:],
                "to_source_id": following_block.get("source_id"),
                "to_page": page + 1,
                "to_block_id": following_block.get("block_id"),
                "to_text_head": next_text[:160],
                "confidence": "high" if next_text[:1].islower() else "medium",
                "reason": "previous_block_lacks_terminal_punctuation_and_next_block_continues_lowercase_or_punctuation",
                "recommended_action": "join only after visual confirmation; retain both page and block locators",
            }
        )
    return results


def extract_reference_entries(
    block_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Segment blocks after a References/Bibliography heading without invention."""
    ordered = sorted(block_rows, key=lambda row: row.get("order", 0))
    heading_index = None
    for index, row in enumerate(ordered):
        plain = re.sub(r"^\s*(?:\d+(?:\.\d+)*|#+)[.)]?\s*", "", row.get("text", ""))
        plain = re.sub(r"[^A-Za-z\u4e00-\u9fff ]+", " ", plain).strip().lower()
        if plain in {
            "references",
            "bibliography",
            "works cited",
            "literature cited",
            "参考文献",
            "参考资料",
            "引用文献",
        }:
            heading_index = index
            break
    if heading_index is None:
        return []

    heading = ordered[heading_index]
    heading_page = heading.get("page")
    heading_bbox = heading.get("bbox")
    heading_y = None
    if isinstance(heading_bbox, list) and len(heading_bbox) >= 4:
        try:
            heading_y = float(heading_bbox[3])
        except (TypeError, ValueError):
            heading_y = None

    entries: list[dict[str, Any]] = []
    for row in ordered[heading_index + 1 :]:
        if row.get("kind") == "margin":
            continue
        if row.get("kind") == "heading":
            break
        # A references heading is usually in the final column. Blocks in another
        # column above it are body text, not bibliography entries, even when the
        # page-order traversal visits them after the heading.
        row_page = row.get("page")
        if heading_page is not None and row_page == heading_page and heading_y is not None:
            row_bbox = row.get("bbox")
            if isinstance(row_bbox, list) and len(row_bbox) >= 4:
                try:
                    if float(row_bbox[1]) < heading_y - 4.0:
                        continue
                except (TypeError, ValueError):
                    pass
        text = row.get("text", "").strip()
        if not text:
            continue
        parts = [
            norm_space(part)
            for part in re.split(
                r"(?=(?:\[\d+\]|\(\d+\)|\b\d{1,3}\.\s+[A-Z\u4e00-\u9fff]))",
                text,
            )
            if norm_space(part)
        ]
        for part_index, part in enumerate(parts, start=1):
            entries.append(
                {
                    "reference_id": f"{row.get('source_id')}-r{len(entries) + 1:04d}",
                    "source_id": row.get("source_id"),
                    "page": row.get("page"),
                    "paragraph_id": row.get("paragraph_id"),
                    "block_id": row.get("block_id"),
                    "part": part_index,
                    "text": part,
                }
            )
    return entries


def build_contract_skeleton(
    case_data: Any,
    task_data: dict[str, Any],
    case_id: str,
    docs: list[dict[str, Any]],
) -> dict[str, Any]:
    contract = find_contract(case_data)
    if contract is None:
        contract = find_contract(task_data)
    names = contract_top_level_names(contract)
    skeleton = {
        "case_id": case_id,
        "status": "partial",
        "sources": [
            {
                "source_id": doc["source_id"],
                "path": doc["path"],
                "sha256": doc["sha256"],
                "kind": doc["kind"],
            }
            for doc in docs
        ],
        "uncertainty": [],
        "change_records": [
            {
                "change": "initialized result skeleton from input contract",
                "time": now_utc(),
            }
        ],
        "output_contract": contract,
    }
    for name in names:
        if name not in skeleton:
            extracted = contract_evidence_value(name, docs)
            skeleton[name] = (
                extracted
                if extracted is not None
                else contract_field_default(contract, name)
            )
    return skeleton


def write_empty_evidence(
    out_dir: Path,
    case_path: Path,
    task_path: Path,
    case_data: dict[str, Any],
    task_data: dict[str, Any],
    case_id: str,
    reason: str,
) -> dict[str, Any]:
    """Write an honest, contract-complete partial package when no input is usable."""
    case_payload = {
        "case_id": case_id,
        "status": "unable",
        "sources": [],
        "uncertainty": [reason],
        "change_records": [
            {
                "change": "created an honest no-evidence package",
                "reason": reason,
                "time": now_utc(),
            }
        ],
        "output_contract": find_contract(case_data) or find_contract(task_data),
    }
    contract_names = contract_top_level_names(
        find_contract(case_data) or find_contract(task_data)
    )
    for name in contract_names:
        if name not in case_payload:
            case_payload[name] = None

    manifest = {
        "schema_version": "pdf-evidence/v1",
        "generated_at": now_utc(),
        "status": "unable",
        "case_id": case_id,
        "case_file": str(case_path),
        "task_file": str(task_path),
        "python": sys.version.split()[0],
        "tooling": {},
        "inputs": [],
        "evidence_policy": {
            "uncertainty": "no supported input was available; no content was invented",
        },
        "documents": [],
        "uncertainty": [reason],
    }
    write_json(out_dir / "document.json", manifest)
    write_jsonl(out_dir / "blocks.jsonl", [])
    for name in ("tables.json", "figures.json", "formulas.json", "sections.json"):
        write_json(out_dir / name, [])
    write_jsonl(out_dir / "pages.jsonl", [])
    write_json(out_dir / "result-skeleton.json", case_payload)
    (out_dir / "README.md").write_text(
        "# Evidence extraction report\n\n"
        "- Status: `unable`\n"
        f"- Case ID: `{case_id or 'unknown'}`\n"
        f"- Reason: {reason}\n",
        encoding="utf-8",
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--task", default="/input/task.md")
    parser.add_argument("--out", default="/app/work/evidence")
    parser.add_argument("--preview-pages", type=int, default=1)
    parser.add_argument("--max-pages", type=int, default=0)
    parser.add_argument("--ocr", choices=["auto", "always", "never"], default="auto")
    parser.add_argument(
        "--fail-on-unreadable",
        action="store_true",
        help="Return nonzero when the evidence summary is failed or unable.",
    )
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    case_path = Path(args.case)
    task_path = Path(args.task)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not case_path.exists():
        print(f"ERROR: case file not found: {case_path}", file=sys.stderr)
        return 2
    try:
        case_data = json.loads(case_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"ERROR: cannot parse case JSON: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    task_data = load_task_payload(task_path)

    case_id = str(
        case_data.get("case_id")
        or case_data.get("id")
        or case_data.get("caseId")
        or case_data.get("case", {}).get("id", "")
        if isinstance(case_data, dict)
        else ""
    )
    inputs = discover_inputs(case_path, case_data, excluded_root=out_dir)
    if not inputs:
        manifest = write_empty_evidence(
            out_dir,
            case_path,
            task_path,
            case_data,
            task_data,
            case_id,
            "no_supported_input_materials_found",
        )
        if not args.quiet:
            print(
                json.dumps(
                    {
                        "status": manifest["status"],
                        "case_id": case_id,
                        "inputs": 0,
                        "blocks": 0,
                        "out": str(out_dir),
                        "warnings": 1,
                    },
                    ensure_ascii=False,
                )
            )
        return 1 if args.fail_on_unreadable else 0

    docs: list[dict[str, Any]] = []
    all_blocks: list[dict[str, Any]] = []
    for index, path in enumerate(inputs, start=1):
        source_id = f"src-{index:02d}-{safe_id(path.stem)}"
        try:
            if path.suffix.lower() == ".pdf":
                doc = extract_pdf(
                    path,
                    source_id,
                    out_dir,
                    max(0, args.preview_pages),
                    args.ocr,
                    max(0, args.max_pages),
                )
            elif path.suffix.lower() == ".docx":
                doc = extract_docx(path, source_id)
            else:
                doc = extract_textual(path, source_id)
        except Exception as exc:
            doc = failed_source(path, source_id, exc)
        block_rows = doc.pop("_block_rows", [])
        doc["continuations"] = find_cross_page_continuations(block_rows)
        doc["references"] = extract_reference_entries(block_rows)
        doc["footnotes"] = [
            row for row in block_rows if row.get("kind") == "footnote"
        ]
        doc["title_guess"] = source_title(block_rows, path.stem)
        docs.append(doc)
        all_blocks.extend(block_rows)

    for block in all_blocks:
        block_size = len(block.get("text", ""))
        block["text_characters"] = block_size
    summary_status = "success"
    if any(doc.get("status") == "failed" for doc in docs):
        summary_status = "partial" if any(doc.get("status") != "failed" for doc in docs) else "failed"
    elif any(doc.get("status") == "partial" for doc in docs):
        summary_status = "partial"

    manifest = {
        "schema_version": "pdf-evidence/v1",
        "generated_at": now_utc(),
        "status": summary_status,
        "case_id": case_id,
        "case_file": str(case_path),
        "task_file": str(task_path),
        "python": sys.version.split()[0],
        "tooling": {
            "pymupdf": getattr(read_optional_module(["pymupdf", "fitz"]), "__version__", None),
            "pypdf": getattr(read_optional_module(["pypdf"]), "__version__", None),
            "tesseract": shutil.which("tesseract"),
        },
        "inputs": [
            {
                "source_id": doc["source_id"],
                "path": doc["path"],
                "sha256": doc["sha256"],
                "kind": doc["kind"],
                "status": doc["status"],
                "title_guess": doc["title_guess"],
                "page_count": len(doc.get("pages", [])),
                "warning_count": len(doc.get("warnings", [])),
            }
            for doc in docs
        ],
        "evidence_policy": {
            "page": "1-based physical PDF page",
            "bbox": "[x0, y0, x1, y1] in PDF points",
            "paragraph_anchor": "source paragraph id when no PDF page exists",
            "uncertainty": "unreadable or inferred content must be recorded, never silently filled",
        },
        "documents": docs,
    }
    write_json(out_dir / "document.json", manifest)
    write_jsonl(out_dir / "blocks.jsonl", all_blocks)
    write_json(
        out_dir / "tables.json",
        [
            {**table, "source_path": doc["path"]}
            for doc in docs
            for table in doc.get("tables", [])
        ],
    )
    write_json(
        out_dir / "figures.json",
        [
            {**figure, "source_path": doc["path"]}
            for doc in docs
            for figure in doc.get("figures", [])
        ],
    )
    write_json(
        out_dir / "formulas.json",
        [
            {**formula, "source_path": doc["path"]}
            for doc in docs
            for formula in doc.get("formulas", [])
        ],
    )
    write_json(
        out_dir / "sections.json",
        [
            {**section, "source_path": doc["path"]}
            for doc in docs
            for section in doc.get("sections", [])
        ],
    )
    write_jsonl(
        out_dir / "pages.jsonl",
        [
            {**page, "source_path": doc["path"]}
            for doc in docs
            for page in doc.get("pages", [])
        ],
    )
    write_json(
        out_dir / "result-skeleton.json",
        build_contract_skeleton(case_data, task_data, case_id, docs),
    )
    report_lines = [
        "# Evidence extraction report",
        "",
        f"- Status: `{summary_status}`",
        f"- Case ID: `{case_id or 'unknown'}`",
        f"- Inputs: {len(inputs)}",
        f"- Text blocks: {len(all_blocks)}",
        "",
        "## Sources",
        "",
    ]
    for doc in docs:
        report_lines.append(
            f"- `{doc['source_id']}`: {doc['kind']}, status={doc['status']}, "
            f"pages={len(doc.get('pages', []))}, warnings={len(doc.get('warnings', []))}, "
            f"sha256=`{doc['sha256']}`"
        )
        for warning in doc.get("warnings", []):
            report_lines.append(f"  - Warning: {warning}")
    (out_dir / "README.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    if not args.quiet:
        print(
            json.dumps(
                {
                    "status": summary_status,
                    "case_id": case_id,
                    "inputs": len(inputs),
                    "blocks": len(all_blocks),
                    "out": str(out_dir),
                    "warnings": sum(len(doc.get("warnings", [])) for doc in docs),
                },
                ensure_ascii=False,
            )
        )
    if args.fail_on_unreadable and summary_status not in {"success", "partial"}:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
