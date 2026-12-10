#!/usr/bin/env python3
"""Mechanically audit bilingual rows without translating or rewriting them."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


NUMBER_RE = re.compile(r"(?<![\w.])[\u2212+-]?\d+(?:[.,]\d+)*(?![\w.])")
UNIT_RE = re.compile(
    r"(?<![A-Za-z])("
    r"kg|mg|\u00b5g|ng|km|cm|mm|\u00b5m|nm|mL|\u00b5L|pL|Pa|kPa|MPa|GPa|"
    r"K|\u00b0C|\u00b0F|Hz|kHz|MHz|GHz|eV|keV|MeV|GeV|mol|mmol|\u00b5mol|"
    r"h|min|s|ms|\u00b5s|ns|W|kW|MW|V|mV|A|mA|J|kJ|MJ|L|dL|cGy|Gy|mSv|"
    r"Bq|rpm|%|\u2030"
    r")(?![A-Za-z])"
)
CITATION_RE = re.compile(
    r"\[(?:\d{1,3}(?:\s*[,\-\u2013]\s*\d{1,3})*)\]|"
    r"\\cite\w*\{[^}]+\}|"
    r"\((?:[A-Z][A-Za-z\u00c0-\u024f-]+(?:\s+(?:et\s+al\.?|and\s+[A-Z][A-Za-z-]+))?,?\s*)?"
    r"(?:19|20)\d{2}[a-z]?(?:\s*;\s*[^()]{0,50})?\)"
)
LABEL_RE = re.compile(
    r"\b(?:Fig(?:ure)?|Tab(?:le)?|Eq(?:uation)?|Section|Sec\.?|Appendix)"
    r"\s*\(?\d+(?:\.\d+)*[a-z]?\)?", re.IGNORECASE,
)
FORMULA_RE = re.compile(
    r"(?<![\w\u4e00-\u9fff])[A-Za-z]\s*(?:[=<>+\-*/])\s*[A-Za-z0-9_.\-\u2212/+ ]{1,32}"
)
SECTION_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)+\b")
NEGATION_RE = re.compile(
    r"\b(?:not|no|never|none|neither|nor|without|unless|except|only|solely|"
    r"cannot|can't|doesn't|don't|isn't|aren't|wasn't|weren't)\b|"
    r"(?:\u4e0d\u80fd|\u65e0\u6cd5|\u6ca1\u6709|\u5e76\u975e|\u4ece\u672a|"
    r"\u5c1a\u672a|\u672a\u80fd|\u672a\u89c1|\u4e0d\u5b58\u5728|"
    r"\u4e0d\u5305\u542b|\u4e0d\u5177\u5907|[\u4e0d\u672a\u65e0\u975e])",
    re.IGNORECASE,
)
QUANTIFIER_RE = re.compile(
    r"\b(?:all|any|each|every|some|most|many|few|none|only|at least|at most|"
    r"more than|less than|between|approximately|about)\b|"
    r"(?:\u6240\u6709|\u6bcf(?:\u4e2a|\u4e00)?|\u4efb\u4e00|\u4e00\u4e9b|"
    r"\u591a\u6570|\u5c11\u6570|\u4ec5|\u81f3\u5c11|\u81f3\u591a|"
    r"\u8d85\u8fc7|\u5c11\u4e8e|\u4e4b\u95f4|\u5927\u7ea6)",
    re.IGNORECASE,
)
HEDGE_LEVELS = {
    "may": ("may", "might", "could", "\u53ef\u80fd", "\u6216\u8bb8", "\u4e5f\u8bb8"),
    "suggest": ("suggest", "indicate", "appear", "\u63d0\u793a", "\u4f3c\u4e4e", "\u6697\u793a"),
    "show": ("show", "demonstrate", "find", "\u663e\u793a", "\u5c55\u793a", "\u53d1\u73b0"),
    "confirm": ("confirm", "establish", "prove", "\u786e\u8ba4", "\u8bc1\u5b9e", "\u8bc1\u660e"),
}
STOP_TERMS = {
    "the", "and", "for", "with", "from", "that", "this", "these", "those",
    "are", "was", "were", "has", "have", "had", "into", "about", "using",
    "used", "use", "their", "our", "its", "can", "not", "more", "most", "than",
    "\u7684", "\u548c", "\u4e0e", "\u5728", "\u5bf9", "\u7531", "\u4ece",
    "\u8fd9", "\u8fd9\u4e9b", "\u6211\u4eec", "\u5176", "\u53ef\u4ee5",
    "\u4e0d", "\u66f4", "\u6700", "\u6bd4",
}


def normalized_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def multiset(pattern: re.Pattern[str], text: str) -> list[str]:
    return sorted(normalized_space(match).replace(" ", "") for match in pattern.findall(text))


def source_text(row: dict[str, Any]) -> str:
    value = row.get("source_text", row.get("source", row.get("src", "")))
    return str(value or "")


def target_text(row: dict[str, Any]) -> str:
    value = row.get("translation", row.get("target", row.get("tgt", "")))
    if isinstance(value, dict):
        value = value.get("text", value.get("target", ""))
    return str(value or "")


def row_id(row: dict[str, Any], index: int) -> str:
    return str(row.get("seg_id") or row.get("paragraph_id") or row.get("block_id") or f"S{index:05d}")


def locator(row: dict[str, Any]) -> dict[str, Any]:
    return {
        key: row.get(key)
        for key in ("source_id", "page", "paragraph_id", "block_id", "bbox", "section_number")
        if row.get(key) not in (None, "", [])
    }


def flatten_glossary(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        if isinstance(value.get("terms"), list):
            return flatten_glossary(value["terms"])
        return [
            {"source": str(key), "target": target, "locked": True}
            for key, target in value.items()
            if isinstance(target, str) and target.strip()
        ]
    if not isinstance(value, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        source = item.get("source", item.get("source_term", item.get("src", "")))
        target = item.get("target", item.get("target_term", item.get("tgt", "")))
        if str(source or "").strip() and str(target or "").strip():
            rows.append({
                "source": str(source).strip(),
                "target": str(target).strip(),
                "locked": bool(item.get("locked", True)),
                "note": item.get("note"),
            })
    return rows


def term_hits(text: str, glossary: list[dict[str, Any]]) -> list[dict[str, Any]]:
    lowered = text.lower()
    hits = [term for term in glossary if term.get("locked", True) and term["source"].lower() in lowered]
    return sorted(hits, key=lambda item: -len(item["source"]))


def hedge_level(text: str) -> str | None:
    lowered = text.lower()
    for level in ("confirm", "show", "suggest", "may"):
        if any(cue in lowered for cue in HEDGE_LEVELS[level]):
            return level
    return None


def candidate_terms(sources: Iterable[str], limit: int = 40) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    examples: dict[str, str] = {}
    for text in sources:
        words = re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", text)
        lowered = [word.lower() for word in words]
        for size in (1, 2, 3):
            for index in range(0, max(0, len(lowered) - size + 1)):
                gram = lowered[index:index + size]
                if not gram or gram[0] in STOP_TERMS or gram[-1] in STOP_TERMS:
                    continue
                term = " ".join(gram)
                if len(term) >= 4 and not all(part in STOP_TERMS for part in gram):
                    counts[term] += 1
                    examples.setdefault(term, normalized_space(text)[:240])
        for acronym in re.findall(r"\b[A-Z]{2,8}\b", text):
            if acronym.lower() not in STOP_TERMS:
                counts[acronym] += 1
                examples.setdefault(acronym, normalized_space(text)[:240])
    candidates = [
        {"source": term, "count": count, "example": examples.get(term)}
        for term, count in counts.items() if count >= 2
    ]
    candidates.sort(key=lambda row: (-(row["count"] * (1.0 + 0.35 * (len(row["source"].split()) - 1))), row["source"]))
    kept: list[dict[str, Any]] = []
    for row in candidates:
        if any(
            row["source"] != other["source"]
            and row["source"] in other["source"]
            and other["count"] >= row["count"]
            for other in kept
        ):
            continue
        kept.append(row)
        if len(kept) >= limit:
            break
    return kept


def check_row(row: dict[str, Any], glossary: list[dict[str, Any]]) -> list[dict[str, Any]]:
    src, tgt = source_text(row), target_text(row)
    if not tgt.strip():
        return [{"code": "empty", "severity": "error", "detail": "no translation"}]
    issues: list[dict[str, Any]] = []
    for kind, pattern in (
        ("number", NUMBER_RE), ("unit", UNIT_RE), ("citation", CITATION_RE),
        ("label", LABEL_RE), ("formula", FORMULA_RE),
    ):
        want, got = Counter(multiset(pattern, src)), Counter(multiset(pattern, tgt))
        if want != got:
            issues.append({
                "code": f"{kind}_mismatch", "severity": "error",
                "detail": {"missing": list((want - got).elements())[:10], "extra": list((got - want).elements())[:10]},
            })
    for term in term_hits(src, glossary):
        if term["target"] not in tgt:
            issues.append({"code": "term_missing", "severity": "error", "detail": {"term": term["source"], "expected": term["target"]}})
    if NEGATION_RE.search(src) and not NEGATION_RE.search(tgt):
        issues.append({"code": "negation_maybe_lost", "severity": "warning", "detail": [m.group(0) for m in NEGATION_RE.finditer(src)][:8]})
    if QUANTIFIER_RE.search(src) and not QUANTIFIER_RE.search(tgt):
        issues.append({"code": "quantifier_maybe_lost", "severity": "warning", "detail": [m.group(0) for m in QUANTIFIER_RE.finditer(src)][:8]})
    src_hedge, tgt_hedge = hedge_level(src), hedge_level(tgt)
    if src_hedge and not tgt_hedge:
        issues.append({"code": "hedge_maybe_lost", "severity": "warning", "detail": {"source_level": src_hedge}})
    if normalized_space(src) == normalized_space(tgt):
        issues.append({"code": "untranslated", "severity": "error", "detail": "identical"})
    else:
        ascii_ratio = sum(ord(char) < 128 for char in tgt) / max(1, len(tgt))
        if ascii_ratio > 0.88 and len(src) > 40:
            issues.append({"code": "mostly_source_language", "severity": "error", "detail": f"{ascii_ratio:.0%} ASCII"})
    ratio = len(tgt) / max(1, len(src))
    if row.get("kind", row.get("type")) != "heading" and ratio < 0.20:
        issues.append({"code": "possibly_truncated", "severity": "warning", "detail": f"target/source length ratio {ratio:.2f}"})
    section_number = row.get("section_number")
    if not section_number:
        match = SECTION_NUMBER_RE.search(src)
        section_number = match.group(0) if match else None
    if section_number and str(section_number) not in tgt:
        issues.append({"code": "section_number_lost", "severity": "warning", "detail": str(section_number)})
    if not locator(row):
        issues.append({"code": "missing_locator", "severity": "error", "detail": "row has no source/page/paragraph/block locator"})
    return issues


def audit_translation_result(result: dict[str, Any]) -> dict[str, Any]:
    raw_rows = result.get("translations")
    if not isinstance(raw_rows, list) or not raw_rows:
        nested = result.get("translation")
        raw_rows = nested.get("segments") if isinstance(nested, dict) else result.get("segments")
    rows = [row for row in raw_rows or [] if isinstance(row, dict)]
    glossary = flatten_glossary(result.get("glossary", result.get("terminology", [])))
    targets: dict[str, set[str]] = {}
    for term in glossary:
        targets.setdefault(term["target"], set()).add(term["source"].lower())
    conflicts = {target: sorted(sources) for target, sources in targets.items() if len(sources) > 1}
    candidates = candidate_terms(source_text(row) for row in rows)
    audit_rows: list[dict[str, Any]] = []
    review_queue: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        identifier = row_id(row, index)
        issues = check_row(row, glossary)
        status = "error" if any(issue["severity"] == "error" for issue in issues) else ("warning" if issues else "ok")
        checks = {
            "status": status, "issues": issues,
            "numbers": "ok" if not any(i["code"].startswith("number_") for i in issues) else "error",
            "units": "ok" if not any(i["code"].startswith("unit_") for i in issues) else "error",
            "citations": "ok" if not any(i["code"].startswith("citation_") for i in issues) else "error",
            "figrefs": "ok" if not any(i["code"].startswith("label_") for i in issues) else "error",
            "formulas": "ok" if not any(i["code"].startswith("formula_") for i in issues) else "error",
            "negation": "ok" if not any(i["code"] == "negation_maybe_lost" for i in issues) else "warn",
            "qualifiers": "ok" if not any(i["code"] in {"hedge_maybe_lost", "quantifier_maybe_lost"} for i in issues) else "warn",
        }
        row["seg_id"] = identifier
        row["verification"] = checks
        row["check_status"] = status
        audit_rows.append({"seg_id": identifier, **locator(row), "status": status, "issues": issues})
        for issue in issues:
            review_queue.append({"seg_id": identifier, **locator(row), "code": issue["code"], "severity": issue["severity"], "detail": issue["detail"], "source_excerpt": normalized_space(source_text(row))[:240], "target_excerpt": normalized_space(target_text(row))[:240]})
    translated = sum(1 for row in rows if target_text(row).strip())
    locators = sum(1 for row in rows if locator(row))
    errors = sum(1 for row in audit_rows if row["status"] == "error")
    warnings = sum(1 for row in audit_rows if row["status"] == "warning")
    issue_counts = Counter(issue["severity"] for row in audit_rows for issue in row["issues"])
    locked_terms = sum(1 for term in glossary if term.get("locked", True))
    repeated_terms = any(row["count"] >= 2 for row in candidates)
    summary = {
        "segments": len(rows), "translated": translated,
        "translated_ratio": round(translated / max(1, len(rows)), 4),
        "locator_ratio": round(locators / max(1, len(rows)), 4),
        "rows_ok": sum(1 for row in audit_rows if row["status"] == "ok"),
        "rows_with_errors": errors, "rows_with_warnings": warnings,
        "missing": len(rows) - translated, "issue_counts": dict(issue_counts),
        "locked_glossary_terms": locked_terms, "glossary_candidates": len(candidates),
        "glossary_conflicts": conflicts,
    }
    requirements = {
        "translation_rows": bool(rows),
        "all_rows_translated": bool(rows) and translated == len(rows),
        "all_rows_have_locators": bool(rows) and locators == len(rows),
        "locked_glossary_when_terms_repeat": locked_terms > 0 or not repeated_terms,
        "no_glossary_conflicts": not conflicts,
        "no_hard_token_or_term_errors": errors == 0,
    }
    missing = [name for name, passed in requirements.items() if not passed]
    state = "unable" if translated == 0 else ("partial" if missing else "success")
    return {"state": state, "requirements": requirements, "missing": missing, "summary": summary, "rows": audit_rows, "review_queue": review_queue, "glossary_candidates": candidates}


def apply_audit(result: dict[str, Any]) -> dict[str, Any]:
    report = audit_translation_result(result)
    result["translation_audit"] = report
    result["review_queue"] = report["review_queue"][:500]
    result["quality_checks"] = [report["summary"]]
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--write-result", action="store_true")
    args = parser.parse_args()
    result = json.loads(args.result.read_text(encoding="utf-8-sig"))
    report = apply_audit(result)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.write_result:
        args.result.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"state": report["state"], "missing": report["missing"], **report["summary"]}, ensure_ascii=False, indent=2))
    return 0 if report["state"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
