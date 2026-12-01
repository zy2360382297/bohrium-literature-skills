#!/usr/bin/env python3
"""Audit manuscript citation keys against local BibTeX records.

This is a deterministic local audit. It does not claim that external metadata
was verified unless a separate verifier records that fact.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


CITE_RE = re.compile(
    r"\\(?:cite|citep|citet|citealp|citeauthor|citeyear|parencite|textcite)\*?"
    r"(?:\s*\[[^\]]*\]){0,2}\s*\{([^}]+)\}",
    re.IGNORECASE,
)
NUMERIC_CITE_RE = re.compile(r"(?<!!)\[(\d+(?:\s*[-,;]\s*\d+)*)\]")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def join_cite_keys(raw: str) -> list[str]:
    return [key.strip() for key in raw.split(",") if key.strip()]


def extract_citations(text: str) -> tuple[list[str], list[dict]]:
    keys: list[str] = []
    contexts: list[dict] = []
    for match in CITE_RE.finditer(text):
        found = join_cite_keys(match.group(1))
        keys.extend(found)
        prefix = text[max(0, match.start() - 300) : match.start()]
        suffix = text[match.end() : match.end() + 300]
        sentence = (prefix.rsplit(". ", 1)[-1] + match.group(0) + suffix.split(". ", 1)[0]).strip()
        contexts.append(
            {
                "citation": match.group(0),
                "keys": found,
                "sentence": sentence,
                "offset": match.start(),
            }
        )
    for match in NUMERIC_CITE_RE.finditer(text):
        if any(context["offset"] <= match.start() < context["offset"] + len(context["citation"]) for context in contexts):
            continue
        found = [f"numeric:{part.strip()}" for part in re.split(r"[,;]", match.group(1)) if part.strip()]
        keys.extend(found)
        contexts.append(
            {
                "citation": match.group(0),
                "keys": found,
                "sentence": match.group(0),
                "offset": match.start(),
            }
        )
    return sorted(set(keys)), contexts


def balanced_entry(text: str, start: int) -> str | None:
    opening = text.find("{", start)
    if opening < 0:
        return None
    depth = 0
    for index in range(opening, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def clean_bib_value(value: str) -> str:
    value = value.strip().rstrip(",")
    if len(value) >= 2 and value[0] == "{" and value[-1] == "}":
        value = value[1:-1]
    elif len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        value = value[1:-1]
    value = re.sub(r"\\[a-zA-Z]+\s*", "", value)
    value = value.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", value).strip()


def parse_bibtex(text: str) -> list[dict]:
    entries: list[dict] = []
    for match in re.finditer(r"@(\w+)\s*\{", text, re.IGNORECASE):
        entry_type = match.group(1).lower()
        if entry_type in {"comment", "string", "preamble"}:
            continue
        block = balanced_entry(text, match.start())
        if not block:
            continue
        body = block[block.find("{") + 1 : -1]
        key, _, fields_text = body.partition(",")
        key = key.strip()
        fields: dict[str, str] = {}
        field_pattern = re.compile(
            r"(\w+)\s*=\s*(\{(?:[^{}]|\{[^{}]*\})*\}|\"[^\"]*\"|[^,\n]+)",
            re.DOTALL,
        )
        for field in field_pattern.finditer(fields_text):
            fields[field.group(1).lower()] = clean_bib_value(field.group(2))
        entries.append(
            {
                "key": key,
                "type": entry_type,
                "fields": fields,
                "metadata_status": "local_record_only",
            }
        )
    return entries


def normalized_title(value: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", value.lower()).strip()


def duplicate_candidates(entries: list[dict]) -> list[dict]:
    groups: dict[str, list[str]] = {}
    for entry in entries:
        fields = entry["fields"]
        doi = fields.get("doi", "").lower().removeprefix("https://doi.org/").strip()
        if doi:
            groups.setdefault("doi:" + doi, []).append(entry["key"])
        title = normalized_title(fields.get("title", ""))
        year = fields.get("year", "")
        if title:
            groups.setdefault(f"title-year:{title}|{year}", []).append(entry["key"])
    return [
        {"candidate_group": key, "keys": sorted(set(keys)), "action": "review_not_auto_merge"}
        for key, keys in groups.items()
        if len(set(keys)) > 1
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manuscript", action="append", required=True)
    parser.add_argument("--bib", action="append", default=[])
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    manuscript_paths = [Path(value) for value in args.manuscript]
    bib_paths = [Path(value) for value in args.bib]
    missing_files = [
        str(path) for path in manuscript_paths + bib_paths if not path.exists()
    ]
    manuscript_text = "\n\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in manuscript_paths
        if path.exists()
    )
    bib_text = "\n\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in bib_paths
        if path.exists()
    )
    cited_keys, contexts = extract_citations(manuscript_text)
    entries = parse_bibtex(bib_text)
    entry_keys = {entry["key"] for entry in entries}
    textual_keys = [key for key in cited_keys if not key.startswith("numeric:")]
    missing_keys = sorted(key for key in textual_keys if key not in entry_keys)
    uncited_keys = sorted(entry_keys - set(textual_keys))
    status = "partial" if missing_files else "success"
    result = {
        "status": status,
        "audit_scope": "local_files_only",
        "external_metadata_verification": "not_performed",
        "manuscripts": [
            {"path": str(path), "sha256": sha256(path)}
            for path in manuscript_paths
            if path.exists()
        ],
        "bibliographies": [
            {"path": str(path), "sha256": sha256(path)}
            for path in bib_paths
            if path.exists()
        ],
        "cited_keys": cited_keys,
        "missing_keys": missing_keys,
        "uncited_keys": uncited_keys,
        "entries": entries,
        "duplicate_candidates": duplicate_candidates(entries),
        "citation_contexts": contexts,
        "missing_files": missing_files,
        "warnings": [],
    }
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": status,
                "cited_keys": len(cited_keys),
                "missing_keys": missing_keys,
                "duplicate_candidates": len(result["duplicate_candidates"]),
                "out": str(output),
            },
            ensure_ascii=False,
        )
    )
    return 0 if not missing_files else 1


if __name__ == "__main__":
    raise SystemExit(main())
