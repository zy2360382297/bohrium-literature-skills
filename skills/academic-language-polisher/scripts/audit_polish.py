#!/usr/bin/env python3
"""Audit meaning-preserving academic polish against protected source content."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any


NUMBER_UNIT_RE = re.compile(
    r"(?<![\w.])[-+]?\d+(?:[.,]\d+)?(?:\s?(?:%|kg|mg|g|km|cm|mm|um|nm|"
    r"mL|uL|L|Pa|kPa|MPa|K|C|°C|Hz|kHz|MHz|GHz|s|ms|min|h|W|kW|V|mV|"
    r"A|mA|J|kJ|mol|mmol|rpm))?(?![\w.])",
    re.IGNORECASE,
)
CITATION_RE = re.compile(r"\[[0-9,;\-\s]+\]|\\cite[a-zA-Z]*\{[^}]+\}")
REFERENCE_RE = re.compile(
    r"\b(?:Fig(?:ure)?s?\.?|Tables?|Eqs?\.?|Equations?|Sections?)\s*"
    r"(?:\(?\d+[A-Za-z]?\)?|S\d+)|\\ref\{[^}]+\}|\\eqref\{[^}]+\}",
    re.IGNORECASE,
)
NEGATION_RE = re.compile(
    r"\b(?:not|no|never|neither|nor|none|without|cannot|can't|doesn't|"
    r"didn't|isn't|aren't|wasn't|weren't)\b",
    re.IGNORECASE,
)

HEDGES = {
    "may",
    "might",
    "could",
    "suggests",
    "suggest",
    "appears",
    "associated",
    "correlated",
    "potential",
    "possible",
    "approximately",
}
STRONG_CLAIMS = {
    "causes",
    "cause",
    "caused",
    "proves",
    "prove",
    "demonstrates",
    "demonstrate",
    "always",
    "never",
    "all",
    "none",
    "significantly",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_edit_log(path: Path | None, result: dict[str, Any]) -> list[dict[str, Any]]:
    if path and path.exists():
        text = path.read_text(encoding="utf-8-sig").strip()
        if not text:
            return []
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = [json.loads(line) for line in text.splitlines() if line.strip()]
        if isinstance(data, dict):
            data = data.get("edit_log", [])
        return [row for row in data if isinstance(row, dict)]
    rows = result.get("edit_log") or result.get("edits")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def find_vale(explicit: str | None) -> str | None:
    """Resolve Vale without making it a hard runtime dependency."""
    for candidate in (explicit, os.environ.get("VALE")):
        if not candidate:
            continue
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
        path = Path(candidate).expanduser()
        if path.is_file():
            return str(path.resolve())
    return shutil.which("vale")


def run_vale(revised: str, explicit: str | None) -> dict[str, Any]:
    """Run advisory Vale checks and preserve machine-readable findings."""
    executable = find_vale(explicit)
    if not executable:
        return {
            "status": "skipped",
            "reason": "vale_not_found",
            "handler": "install Vale or pass --vale /path/to/vale",
        }
    with tempfile.TemporaryDirectory(prefix="academic-polish-vale-") as temporary:
        root = Path(temporary)
        document = root / "revised.md"
        config = root / "vale.ini"
        document.write_text(revised, encoding="utf-8")
        config.write_text(
            "MinAlertLevel = suggestion\n"
            "\n"
            "[*]\n"
            "BasedOnStyles = Vale\n"
            "Vale.Spelling = NO\n",
            encoding="utf-8",
        )
        try:
            process = subprocess.run(
                [
                    executable,
                    f"--config={config}",
                    "--output=JSON",
                    str(document),
                ],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {
                "status": "degraded",
                "reason": f"{type(exc).__name__}: {exc}",
                "executable": executable,
            }
    try:
        payload = json.loads(process.stdout or "{}")
    except json.JSONDecodeError as exc:
        return {
            "status": "degraded",
            "reason": f"invalid_vale_json: {exc}",
            "return_code": process.returncode,
            "stderr": process.stderr[-1000:],
        }
    alerts: list[dict[str, Any]] = []
    for findings in payload.values() if isinstance(payload, dict) else []:
        if not isinstance(findings, list):
            continue
        for finding in findings:
            if not isinstance(finding, dict):
                continue
            alerts.append(
                {
                    "severity": finding.get("Severity"),
                    "message": finding.get("Message"),
                    "line": finding.get("Line"),
                    "span": finding.get("Span"),
                    "check": finding.get("Check"),
                }
            )
    return {
        "status": "completed",
        "advisory_only": True,
        "executable": executable,
        "return_code": process.returncode,
        "alert_count": len(alerts),
        "alerts": alerts[:200],
        "note": "Vale findings require semantic review and never authorize protected-token changes.",
    }


def token_counter(pattern: re.Pattern[str], text: str) -> Counter[str]:
    return Counter(
        re.sub(r"\s+", " ", value.strip().lower()) for value in pattern.findall(text)
    )


def word_counter(words: set[str], text: str) -> Counter[str]:
    return Counter(
        match.group(0).lower()
        for match in re.finditer(r"\b[a-zA-Z][a-zA-Z'-]*\b", text)
        if match.group(0).lower() in words
    )


def diff(left: Counter[str], right: Counter[str]) -> dict[str, dict[str, int]]:
    return {
        "removed": dict(sorted((left - right).items())),
        "added": dict(sorted((right - left).items())),
    }


def flatten_terms(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    if isinstance(value, dict):
        rows = []
        for source, preferred in value.items():
            if isinstance(preferred, str):
                rows.append({"source": source, "preferred": preferred})
        return rows
    return []


def audit(
    source: str,
    revised: str,
    edit_log: list[dict[str, Any]],
    result: dict[str, Any],
    glossary: list[dict[str, Any]],
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not source.strip():
        errors.append("source_text_empty")
    if not revised.strip():
        errors.append("revised_text_empty")
    if not edit_log:
        errors.append("edit_log_missing_or_empty")

    protected = {
        "numbers_and_units": diff(
            token_counter(NUMBER_UNIT_RE, source),
            token_counter(NUMBER_UNIT_RE, revised),
        ),
        "citations": diff(
            token_counter(CITATION_RE, source),
            token_counter(CITATION_RE, revised),
        ),
        "figure_table_equation_references": diff(
            token_counter(REFERENCE_RE, source),
            token_counter(REFERENCE_RE, revised),
        ),
        "negation": diff(
            token_counter(NEGATION_RE, source),
            token_counter(NEGATION_RE, revised),
        ),
    }
    for category, changes in protected.items():
        if changes["removed"] or changes["added"]:
            errors.append(f"protected_content_changed:{category}")

    hedge_changes = diff(word_counter(HEDGES, source), word_counter(HEDGES, revised))
    strong_changes = diff(
        word_counter(STRONG_CLAIMS, source),
        word_counter(STRONG_CLAIMS, revised),
    )
    if hedge_changes["removed"]:
        warnings.append("hedging_removed_review_claim_strength")
    if strong_changes["added"]:
        warnings.append("stronger_claim_language_added_review_meaning")

    for index, row in enumerate(edit_log):
        prefix = f"edit_log[{index}]"
        if not row.get("source"):
            errors.append(f"{prefix}:source_snippet_missing")
        if not row.get("revised"):
            errors.append(f"{prefix}:revised_snippet_missing")
        if not row.get("type") and not row.get("edit_type"):
            errors.append(f"{prefix}:edit_type_missing")
        if not row.get("reason") and not row.get("rationale"):
            errors.append(f"{prefix}:reason_missing")
        if not any(
            row.get(key) not in (None, "", [], {})
            for key in ("locator", "paragraph_id", "page", "sentence_id")
        ):
            warnings.append(f"{prefix}:locator_missing")

    glossary_violations: list[str] = []
    for row in glossary:
        source_term = str(row.get("source") or row.get("variant") or "").strip()
        preferred = str(
            row.get("preferred") or row.get("target") or row.get("replacement") or ""
        ).strip()
        if not source_term or not preferred:
            continue
        if re.search(re.escape(source_term), revised, re.IGNORECASE):
            if preferred.lower() != source_term.lower():
                glossary_violations.append(source_term)
    if glossary_violations:
        warnings.append(
            "glossary_variant_still_present:" + ",".join(sorted(set(glossary_violations)))
        )

    result_terms = result.get("terminology")
    if not result_terms:
        warnings.append("result_terminology_missing")
    if result.get("protected_content_checks") in (None, [], {}):
        warnings.append("result_protected_content_checks_missing")

    return {
        "status": "passed" if not errors else "failed",
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "source_characters": len(source),
            "revised_characters": len(revised),
            "edit_log_rows": len(edit_log),
            "glossary_terms": len(glossary),
            "protected_content": protected,
            "hedging_changes": hedge_changes,
            "claim_strength_changes": strong_changes,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--revised")
    parser.add_argument("--result", default="/app/output/result.json")
    parser.add_argument("--edit-log")
    parser.add_argument("--glossary")
    parser.add_argument(
        "--vale",
        help="Optional Vale executable or command; VALE is also honored.",
    )
    parser.add_argument("--out", default="/app/output/polish-audit.json")
    args = parser.parse_args()

    result_path = Path(args.result)
    if result_path.exists():
        result = load_json(result_path)
        if not isinstance(result, dict):
            raise SystemExit("result.json must contain a JSON object")
    else:
        result = {}

    revised_path = Path(args.revised) if args.revised else None
    revised = (
        revised_path.read_text(encoding="utf-8-sig")
        if revised_path
        else str(result.get("revised_text") or result.get("polished_text") or "")
    )
    source = Path(args.source).read_text(encoding="utf-8-sig")
    edit_log = load_edit_log(Path(args.edit_log) if args.edit_log else None, result)

    glossary: list[dict[str, Any]] = []
    if args.glossary:
        glossary.extend(flatten_terms(load_json(Path(args.glossary))))
    glossary.extend(flatten_terms(result.get("terminology")))

    report = audit(source, revised, edit_log, result, glossary)
    report["external_lints"] = {"vale": run_vale(revised, args.vale)}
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
