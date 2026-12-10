#!/usr/bin/env python3
"""Audit, deduplicate, renumber, synchronize, and export citation libraries."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path
from typing import Any, Iterable

from audit_citations import duplicate_candidates, extract_citations, parse_reference_file

KEY_FIELDS = ("doi", "title", "authors", "author", "year", "journal", "booktitle", "publisher", "volume", "number", "pages", "url")
TEX_CITE_RE = re.compile(
    r"\\(?P<cmd>cite|citep|citet|citealp|citeauthor|citeyear|parencite|textcite)\*?"
    r"(?P<opts>(?:\s*\[[^\]]*\]){0,2})\s*\{(?P<keys>[^}]+)\}",
    re.IGNORECASE,
)
NUMERIC_RE = re.compile(r"(?<!!)\[(\d+(?:\s*[-,;]\s*\d+)*)\]")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8", newline="\n")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalized_title(value: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", value.casefold()).strip()


def first_author(entry: dict[str, Any]) -> str:
    fields = entry.get("fields", {})
    authors = fields.get("authors") or fields.get("author") or []
    if isinstance(authors, str):
        authors = re.split(r"\s+and\s+|;", authors)
    if not isinstance(authors, list):
        return ""
    for author in authors:
        if isinstance(author, dict):
            value = author.get("family") or author.get("literal") or author.get("name") or ""
        else:
            value = author
        value = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", str(value).casefold()).strip()
        if value:
            return value
    return ""


def exact_doi(entry: dict[str, Any]) -> str:
    value = str(entry.get("fields", {}).get("doi") or "").strip().casefold()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value)
    return value.rstrip(" .;")


def entry_quality(entry: dict[str, Any]) -> tuple[int, int, str]:
    fields = entry.get("fields", {})
    score = sum(bool(fields.get(key)) for key in KEY_FIELDS)
    if exact_doi(entry):
        score += 10
    if fields.get("title") and fields.get("year"):
        score += 2
    return (score, len(json.dumps(fields, ensure_ascii=False)), str(entry.get("key") or ""))


def compatible_identity(entries: list[dict[str, Any]]) -> bool:
    keys = {(normalized_title(str(e.get("fields", {}).get("title") or "")), first_author(e), str(e.get("fields", {}).get("year") or "")) for e in entries}
    return len(keys) == 1 and all(all(item) for item in keys)


def union_groups(entries: list[dict[str, Any]]) -> list[list[int]]:
    parent = list(range(len(entries)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        a, b = find(left), find(right)
        if a != b:
            parent[b] = a

    by_identifier: dict[str, list[int]] = {}
    for index, entry in enumerate(entries):
        doi = exact_doi(entry)
        if doi:
            by_identifier.setdefault("doi:" + doi, []).append(index)
        title = normalized_title(str(entry.get("fields", {}).get("title") or ""))
        year = str(entry.get("fields", {}).get("year") or "")
        author = first_author(entry)
        if title and year and author:
            by_identifier.setdefault(f"identity:{title}|{author}|{year}", []).append(index)
    for indices in by_identifier.values():
        for index in indices[1:]:
            if compatible_identity([entries[indices[0]], entries[index]]) or exact_doi(entries[indices[0]]) == exact_doi(entries[index]):
                union(indices[0], index)
    groups: OrderedDict[int, list[int]] = OrderedDict()
    for index in range(len(entries)):
        groups.setdefault(find(index), []).append(index)
    return list(groups.values())


def merge_fields(canonical: dict[str, Any], other: dict[str, Any]) -> list[dict[str, Any]]:
    fields = canonical.setdefault("fields", {})
    conflicts: list[dict[str, Any]] = []
    for key, value in other.get("fields", {}).items():
        if value in (None, "", [], {}):
            continue
        if key not in fields or fields.get(key) in (None, "", [], {}):
            fields[key] = value
        elif fields.get(key) != value:
            conflicts.append({"field": key, "kept": fields.get(key), "conflicting_value": value, "conflicting_key": other.get("key")})
    return conflicts


def dedupe_entries(entries: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str], list[dict[str, Any]]]:
    result: list[dict[str, Any]] = []
    alias: dict[str, str] = {}
    decisions: list[dict[str, Any]] = []
    for group in union_groups(entries):
        members = [entries[index] for index in group]
        canonical = dict(max(members, key=entry_quality))
        canonical["fields"] = dict(canonical.get("fields", {}))
        conflicts: list[dict[str, Any]] = []
        for member in members:
            if str(member.get("key")) == str(canonical.get("key")):
                continue
            conflicts.extend(merge_fields(canonical, member))
            alias[str(member.get("key"))] = str(canonical.get("key"))
        if len(members) > 1:
            basis = "exact_doi" if exact_doi(canonical) else "title_first_author_year"
            decisions.append({"canonical_key": canonical.get("key"), "merged_keys": [member.get("key") for member in members], "basis": basis, "identity": exact_doi(canonical) or {"title": normalized_title(str(canonical.get("fields", {}).get("title") or "")), "first_author": first_author(canonical), "year": canonical.get("fields", {}).get("year")}, "conflicts": conflicts, "action": "merged"})
        result.append(canonical)
    return result, alias, decisions


def replace_tex_keys(text: str, alias: dict[str, str]) -> tuple[str, list[dict[str, Any]]]:
    changes: list[dict[str, Any]] = []

    def replacement(match: re.Match[str]) -> str:
        keys = [key.strip() for key in match.group("keys").split(",") if key.strip()]
        updated = list(dict.fromkeys(alias.get(key, key) for key in keys))
        if updated != keys:
            value = f"\\{match.group('cmd')}{match.group('opts')}{{{','.join(updated)}}}"
            changes.append({"before": match.group(0), "after": value, "kind": "citation_key_sync"})
            return value
        return match.group(0)

    return TEX_CITE_RE.sub(replacement, text), changes


def expand_numeric_group(raw: str) -> list[int]:
    found: list[int] = []
    for part in re.split(r"[,;]", raw):
        part = part.strip()
        if not part:
            continue
        range_match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
        if range_match:
            start, end = int(range_match.group(1)), int(range_match.group(2))
            if start <= end and end - start <= 200:
                found.extend(range(start, end + 1))
            else:
                found.extend([start, end])
        elif part.isdigit():
            found.append(int(part))
    return found


def entry_number_map(entries: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    mapped: dict[int, dict[str, Any]] = {}
    for index, entry in enumerate(entries, start=1):
        raw = entry.get("fields", {}).get("citation_number") or entry.get("citation_number") or index
        try:
            number = int(str(raw).strip())
        except ValueError:
            number = index
        mapped[number] = entry
    return mapped


def renumber_numeric_citations(text: str, entries: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    old_to_entry = entry_number_map(entries)
    order: list[str] = []
    tokens: list[dict[str, Any]] = []
    for match in NUMERIC_RE.finditer(text):
        old_numbers = expand_numeric_group(match.group(1))
        resolved = [old_to_entry.get(number) for number in old_numbers]
        if any(entry is None for entry in resolved):
            tokens.append({"offset": match.start(), "raw": match.group(0), "numbers": old_numbers, "resolved": False})
            continue
        for entry in resolved:
            key = str(entry.get("key"))
            if key not in order:
                order.append(key)
        tokens.append({"offset": match.start(), "raw": match.group(0), "numbers": old_numbers, "resolved": True})
    new_number = {key: index for index, key in enumerate(order, start=1)}
    changes: list[dict[str, Any]] = []

    def replacement(match: re.Match[str]) -> str:
        old_numbers = expand_numeric_group(match.group(1))
        resolved = [old_to_entry.get(number) for number in old_numbers]
        if any(entry is None for entry in resolved):
            return match.group(0)
        numbers = sorted({new_number[str(entry.get("key"))] for entry in resolved})
        after = "[" + ",".join(str(number) for number in numbers) + "]"
        if after != match.group(0):
            changes.append({"before": match.group(0), "after": after, "kind": "first_appearance_renumber"})
        return after

    revised = NUMERIC_RE.sub(replacement, text)
    for entry in entries:
        number = new_number.get(str(entry.get("key")))
        if number is not None:
            entry.setdefault("fields", {})["citation_number"] = str(number)
    return revised, {"renumbering_performed": bool(changes), "first_appearance_order": order, "new_number_map": new_number, "changes": changes, "unresolved_numeric_tokens": [token for token in tokens if not token["resolved"]]}


def bibtex_value(value: Any) -> str:
    if isinstance(value, list):
        value = " and ".join(str(item.get("family") or item.get("literal") or item.get("name") or item) if isinstance(item, dict) else str(item) for item in value)
    text = str(value or "")
    return "{" + text.replace("}", "\\}") + "}"


def render_bibtex(entries: Iterable[dict[str, Any]]) -> str:
    blocks: list[str] = []
    for entry in entries:
        fields = entry.get("fields", {})
        lines = [f"@{entry.get('type') or 'article'}{{{entry.get('key')},"]
        preferred = ["title", "author", "authors", "year", "journal", "booktitle", "volume", "number", "pages", "doi", "url", "citation_number"]
        emitted: set[str] = set()
        for key in preferred:
            if key in fields and fields[key] not in (None, "", [], {}):
                output_key = "author" if key == "authors" else key
                if output_key in emitted:
                    continue
                lines.append(f"  {output_key} = {bibtex_value(fields[key])},")
                emitted.add(output_key)
        for key in sorted(fields):
            if key in preferred or key in emitted or fields[key] in (None, "", [], {}):
                continue
            lines.append(f"  {key} = {bibtex_value(fields[key])},")
        if len(lines) > 1:
            lines[-1] = lines[-1].rstrip(',')
        lines.append("}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def entry_year(entry: dict[str, Any]) -> str:
    return str(entry.get("fields", {}).get("year") or "n.d.")


def entry_authors(entry: dict[str, Any]) -> str:
    value = entry.get("fields", {}).get("authors") or entry.get("fields", {}).get("author") or ""
    if isinstance(value, list):
        return "; ".join(str(item.get("family") or item.get("literal") or item.get("name") or item) if isinstance(item, dict) else str(item) for item in value)
    return re.sub(r"\s+and\s+", "; ", str(value))


def render_ris(entries: Iterable[dict[str, Any]]) -> str:
    lines: list[str] = []
    for entry in entries:
        fields = entry.get("fields", {})
        lines.extend(["TY  - " + str(entry.get("type") or "JOUR").upper(), "TI  - " + str(fields.get("title") or ""), "PY  - " + entry_year(entry)])
        authors = entry_authors(entry)
        for author in [part.strip() for part in authors.split(";") if part.strip()]:
            lines.append("AU  - " + author)
        for tag, key in (("JO", "journal"), ("T2", "booktitle"), ("VL", "volume"), ("IS", "number"), ("SP", "pages"), ("DO", "doi"), ("UR", "url")):
            if fields.get(key):
                lines.append(f"{tag}  - {fields[key]}")
        lines.extend(["ER  - ", ""])
    return "\n".join(lines)


def render_csl_json(entries: Iterable[dict[str, Any]]) -> str:
    output = []
    for entry in entries:
        fields = entry.get("fields", {})
        authors = entry_authors(entry)
        output.append({"id": entry.get("key"), "type": entry.get("type") or "article-journal", "title": fields.get("title") or "", "author": [{"literal": author.strip()} for author in authors.split(";") if author.strip()], "issued": {"date-parts": [[entry_year(entry)]]}, "container-title": fields.get("journal") or fields.get("booktitle") or "", "volume": fields.get("volume") or "", "issue": fields.get("number") or "", "page": fields.get("pages") or "", "DOI": exact_doi(entry), "URL": fields.get("url") or ""})
    return json.dumps(output, ensure_ascii=False, indent=2) + "\n"


def audit_payload(manuscript: Path, libraries: list[Path]) -> dict[str, Any]:
    text = read_text(manuscript) if manuscript.exists() else ""
    cited, contexts = extract_citations(text)
    entries = [entry for library in libraries if library.exists() for entry in parse_reference_file(library)]
    keys = {str(entry.get("key")) for entry in entries}
    textual = [key for key in cited if not key.startswith("numeric:")]
    missing = sorted(key for key in textual if key not in keys)
    return {"status": "success" if manuscript.exists() and all(path.exists() for path in libraries) and not missing else "partial", "manuscript": str(manuscript), "bibliographies": [str(path) for path in libraries], "cited_keys": cited, "missing_keys": missing, "uncited_keys": sorted(keys - set(textual)), "duplicate_candidates": duplicate_candidates(entries), "citation_contexts": contexts, "entries": entries, "external_metadata_verification": "not_performed"}


def cmd_audit(args: argparse.Namespace) -> int:
    payload = audit_payload(Path(args.manuscript), [Path(value) for value in args.library])
    write_json(Path(args.out), payload)
    print(json.dumps({"status": payload["status"], "missing": len(payload["missing_keys"]), "entries": len(payload["entries"]), "out": args.out}, ensure_ascii=False))
    return 0


def cmd_dedupe(args: argparse.Namespace) -> int:
    library, manuscript = Path(args.library), Path(args.manuscript)
    if not library.exists() or not manuscript.exists():
        print("input_missing", file=sys.stderr)
        return 3
    entries = parse_reference_file(library)
    deduped, alias, decisions = dedupe_entries(entries)
    revised, key_changes = replace_tex_keys(read_text(manuscript), alias)
    write_text(Path(args.manuscript_out), revised)
    write_text(Path(args.out), render_bibtex(deduped))
    report = {"status": "success", "operation": "dedupe", "before_entries": len(entries), "after_entries": len(deduped), "alias_map": alias, "decisions": decisions, "citation_key_changes": key_changes, "remaining_duplicate_candidates": duplicate_candidates(deduped)}
    write_json(Path(args.report), report)
    print(json.dumps({"status": "success", "before": len(entries), "after": len(deduped), "merged": len(alias), "out": args.out}, ensure_ascii=False))
    return 0


def cmd_renumber(args: argparse.Namespace) -> int:
    library, manuscript = Path(args.library), Path(args.manuscript)
    if not library.exists() or not manuscript.exists():
        print("input_missing", file=sys.stderr)
        return 3
    entries = parse_reference_file(library)
    revised, report = renumber_numeric_citations(read_text(manuscript), entries)
    report.update({"status": "success", "operation": "renumber", "entries": len(entries)})
    write_text(Path(args.manuscript_out), revised)
    write_text(Path(args.library_out), render_bibtex(entries))
    write_json(Path(args.report), report)
    print(json.dumps({"status": "success", "renumbered": report["renumbering_performed"], "changes": len(report["changes"]), "out": args.library_out}, ensure_ascii=False))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    library = Path(args.library)
    if not library.exists():
        print("input_missing", file=sys.stderr)
        return 3
    entries = parse_reference_file(library)
    fmt = args.format.lower()
    value = render_ris(entries) if fmt == "ris" else render_csl_json(entries) if fmt == "json" else render_bibtex(entries)
    write_text(Path(args.out), value)
    print(json.dumps({"status": "success", "format": fmt, "entries": len(entries), "out": args.out}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--manuscript", required=True)
    audit.add_argument("--library", action="append", required=True)
    audit.add_argument("--out", required=True)
    audit.set_defaults(func=cmd_audit)
    dedupe = sub.add_parser("dedupe")
    dedupe.add_argument("--library", required=True)
    dedupe.add_argument("--manuscript", required=True)
    dedupe.add_argument("--manuscript-out", required=True)
    dedupe.add_argument("--out", required=True)
    dedupe.add_argument("--report", required=True)
    dedupe.set_defaults(func=cmd_dedupe)
    renumber = sub.add_parser("renumber")
    renumber.add_argument("--library", required=True)
    renumber.add_argument("--manuscript", required=True)
    renumber.add_argument("--manuscript-out", required=True)
    renumber.add_argument("--library-out", required=True)
    renumber.add_argument("--report", required=True)
    renumber.set_defaults(func=cmd_renumber)
    export = sub.add_parser("export")
    export.add_argument("--library", required=True)
    export.add_argument("--format", choices=["bib", "ris", "json"], required=True)
    export.add_argument("--out", required=True)
    export.set_defaults(func=cmd_export)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
