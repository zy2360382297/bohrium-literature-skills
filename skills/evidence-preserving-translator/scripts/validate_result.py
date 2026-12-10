#!/usr/bin/env python3
"""Validate a Skill result against its live contract, evidence, and safety limits."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from audit_translation import audit_translation_result


SECRET_RE = re.compile(
    r"\b(?:asp_[A-Za-z0-9]{12,}|gh[pousr]_[A-Za-z0-9_]{20,}|"
    r"github_pat_[A-Za-z0-9_]{20,})\b"
)
NUMBER_RE = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?![\w.])")
CITATION_RE = re.compile(r"\[[0-9,;\-\s]+\]|\\cite\w*\{[^}]+\}")
UNIT_RE = re.compile(
    r"(?<![A-Za-z])("
    r"kg|mg|µg|ng|km|cm|mm|µm|nm|mL|µL|Pa|kPa|MPa|GPa|"
    r"K|°C|°F|Hz|kHz|MHz|GHz|eV|keV|MeV|GeV|mol|mmol|µmol|"
    r"h|min|s|ms|µs|ns|W|kW|MW|V|mV|A|mA|J|kJ|MJ|"
    r"L|dL|cGy|Gy|mSv|Bq|rpm|%"
    r")(?![A-Za-z])"
)
LOCATOR_KEYS = {
    "source_id",
    "source_ids",
    "source",
    "page",
    "paragraph_id",
    "locator",
    "evidence",
    "evidence_map",
    "provenance",
}

PROFILE_FIELDS = {
    "parsing": [
        "document_metadata",
        "sections",
        "tables",
        "figures",
        "formulas",
        "references",
        "sources",
        "uncertainty",
    ],
    "translation": [
        "translations",
        "glossary",
        "quality_checks",
        "sources",
        "uncertainty",
    ],
    "notes": [
        "paper_card",
        "section_notes",
        "knowledge_notes",
        "evidence_map",
        "uncertainty",
    ],
    "nanopublication": [
        "nanopublications",
        "sources",
        "uncertainty",
    ],
    "graph": [
        "nodes",
        "edges",
        "queries",
        "alias_decisions",
        "conflicts",
        "sources",
        "uncertainty",
    ],
    "polish": [
        "revised_text",
        "edit_log",
        "protected_content_checks",
        "terminology",
        "uncertainty",
    ],
    "citation": [
        "references",
        "citation_map",
        "duplicates",
        "metadata_checks",
        "claim_support_checks",
        "uncertainty",
    ],
    "related": [
        "comparison_matrix",
        "research_gap",
        "contributions",
        "claim_evidence_map",
        "uncertainty",
    ],
    "methods": [
        "parameter_table",
        "reproducibility_checklist",
        "missing_information",
        "limitations",
        "uncertainty",
    ],
    "latex": [
        "source_files",
        "compiled_pdf",
        "build_commands",
        "source_map",
        "uncertainty",
    ],
    "generic": [],
}

EVIDENCE_CONTAINERS = {
    "parsing": {"claims", "sections", "tables", "figures", "formulas", "footnotes", "references"},
    "translation": {"translations"},
    "notes": {"section_notes", "knowledge_notes", "evidence_map"},
    "nanopublication": {"nanopublications"},
    "graph": {"nodes", "edges", "queries"},
    "polish": {"edit_log"},
    "citation": {"references", "citation_map", "claim_support_checks"},
    "related": {"comparison_matrix", "contributions", "claim_evidence_map"},
    "methods": {"parameter_table", "baselines", "reproducibility_checklist", "limitations"},
    "latex": {"source_map"},
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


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


def expected_fields(contract: Any) -> list[str]:
    if contract is None:
        return []
    if isinstance(contract, list):
        result: list[str] = []
        for item in contract:
            if isinstance(item, str):
                result.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("field") or item.get("key")
                if name:
                    result.append(str(name))
        return result
    if isinstance(contract, dict):
        for key in (
            "required",
            "required_fields",
            "fields",
            "properties",
            "outputs",
            "schema",
        ):
            value = contract.get(key)
            if isinstance(value, list):
                names = []
                for item in value:
                    if isinstance(item, str):
                        names.append(item)
                    elif isinstance(item, dict):
                        name = item.get("name") or item.get("field") or item.get("key")
                        if name:
                            names.append(str(name))
                if names:
                    return names
            if isinstance(value, dict):
                if "properties" in value and isinstance(value["properties"], dict):
                    return list(value["properties"])
                return list(value)
        if "properties" in contract and isinstance(contract["properties"], dict):
            return list(contract["properties"])
        return list(contract)
    return []


def find_forbidden_strings(value: Any, path: str = "$") -> list[str]:
    findings: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            findings.extend(find_forbidden_strings(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            findings.extend(find_forbidden_strings(child, f"{path}[{index}]"))
    elif isinstance(value, str) and SECRET_RE.search(value):
        findings.append(path)
    return findings


def has_locator(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    has_source = any(
        item.get(key) not in (None, "", [], {})
        for key in ("source_id", "source_ids")
    )
    has_position = any(
        item.get(key) not in (None, "", [], {})
        for key in ("page", "paragraph_id", "locator")
    )
    if has_source and has_position:
        return True
    for key in ("evidence", "evidence_map", "provenance"):
        nested = item.get(key)
        if isinstance(nested, list) and any(has_locator(entry) for entry in nested):
            return True
        if isinstance(nested, dict) and has_locator(nested):
            return True
    return False


def multiset(pattern: re.Pattern[str], text: str) -> list[str]:
    return sorted(value.replace(" ", "") for value in pattern.findall(text))


def validate_translation_rows(rows: Any, errors: list[str], warnings: list[str], allow_incomplete: bool = False) -> None:
    if not isinstance(rows, list) or not rows:
        errors.append("translation_rows_missing_or_empty")
        return
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"translation_row_not_object:{index}")
            continue
        source = str(row.get("source_text", row.get("source", "")))
        target = str(row.get("translation", row.get("target", "")))
        if not source or not target:
            (warnings if allow_incomplete else errors).append(f"translation_row_incomplete:{index}")
            continue
        if multiset(NUMBER_RE, source) != multiset(NUMBER_RE, target):
            errors.append(f"numeric_token_mismatch:{index}")
        if multiset(CITATION_RE, source) != multiset(CITATION_RE, target):
            errors.append(f"citation_token_mismatch:{index}")
        if multiset(UNIT_RE, source) != multiset(UNIT_RE, target):
            errors.append(f"unit_token_mismatch:{index}")


def validate_profile(profile: str, result: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    for field in PROFILE_FIELDS[profile]:
        if field not in result:
            warnings.append(f"recommended_field_missing:{field}")

    for field in EVIDENCE_CONTAINERS.get(profile, set()):
        value = result.get(field)
        if value is None:
            continue
        items = value if isinstance(value, list) else [value]
        unsourced = [
            f"{field}[{index}]"
            for index, item in enumerate(items)
            if isinstance(item, dict) and not has_locator(item)
        ]
        if unsourced:
            errors.append("unsourced_evidence_missing:" + ",".join(unsourced))

    if profile == "translation":
        validate_translation_rows(result.get("translations"), errors, warnings, allow_incomplete=str(result.get("status") or "") != "success")
        glossary = result.get("glossary")
        if not isinstance(glossary, list) or not glossary:
            warnings.append("translation_glossary_missing_or_empty")
        audit = audit_translation_result(result)
        summary = audit.get("summary", {})
        if summary.get("rows_with_errors", 0):
            errors.append(f"translation_hard_audit_errors:{summary['rows_with_errors']}")
        if summary.get("locator_ratio", 0) < 1:
            errors.append("translation_locator_coverage_below_1")
        if summary.get("glossary_conflicts"):
            errors.append("translation_glossary_conflicts")
        if result.get("status") == "success" and audit.get("state") != "success":
            errors.append("translation_success_status_disagrees_with_audit:" + ",".join(audit.get("missing", [])))
    elif profile == "notes":
        if not isinstance(result.get("section_notes"), list) or not result.get("section_notes"):
            errors.append("notes_section_notes_missing_or_empty")
    elif profile == "graph":
        queries = result.get("queries")
        if not isinstance(queries, list) or len(queries) < 3:
            errors.append("graph_query_count_below_3")
        edges = result.get("edges")
        if isinstance(edges, list):
            node_ids = {
                node.get("node_id") or node.get("id")
                for node in result.get("nodes", [])
                if isinstance(node, dict)
            }
            for index, edge in enumerate(edges):
                if not isinstance(edge, dict):
                    errors.append(f"graph_edge_not_object:{index}")
                    continue
                if edge.get("source") not in node_ids or edge.get("target") not in node_ids:
                    errors.append(f"graph_dangling_edge:{index}")
            edge_ids = [
                edge.get("edge_id") or edge.get("id")
                for edge in edges
                if isinstance(edge, dict)
            ]
            if len(edge_ids) != len(set(edge_ids)):
                errors.append("graph_duplicate_edge_ids")
        node_ids = [
            node.get("node_id") or node.get("id")
            for node in result.get("nodes", [])
            if isinstance(node, dict)
        ]
        if len(node_ids) != len(set(node_ids)):
            errors.append("graph_duplicate_node_ids")
        if isinstance(queries, list):
            for index, query in enumerate(queries):
                if isinstance(query, dict) and query.get("status") not in {
                    "success",
                    "no_result",
                    "unable",
                }:
                    warnings.append(f"graph_query_status_unclassified:{index}")
    elif profile == "nanopublication":
        rows = result.get("nanopublications")
        if not isinstance(rows, list) or not rows:
            errors.append("nanopublications_missing_or_empty")
        elif isinstance(rows, list):
            local_ids = []
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    errors.append(f"nanopublication_not_object:{index}")
                    continue
                local_id = row.get("local_id")
                if not local_id:
                    errors.append(f"nanopublication_local_id_missing:{index}")
                else:
                    local_ids.append(local_id)
                assertion = row.get("assertion")
                if not isinstance(assertion, dict) or not all(
                    assertion.get(key)
                    for key in ("subject", "predicate", "object")
                ):
                    errors.append(f"nanopublication_assertion_incomplete:{index}")
                if not has_locator(row.get("evidence")) and not has_locator(row):
                    errors.append(f"nanopublication_evidence_missing:{index}")
            if len(local_ids) != len(set(local_ids)):
                errors.append("nanopublication_duplicate_local_ids")
    elif profile == "polish":
        if not str(result.get("revised_text") or "").strip():
            errors.append("polish_revised_text_missing")
        if not isinstance(result.get("edit_log"), list) or not result.get("edit_log"):
            errors.append("polish_edit_log_missing_or_empty")
    elif profile == "related":
        for field in ("research_gap", "contributions", "claim_evidence_map"):
            if not result.get(field):
                errors.append(f"related_field_missing_or_empty:{field}")
    elif profile == "methods":
        if not isinstance(result.get("parameter_table"), list) or not result.get("parameter_table"):
            errors.append("methods_parameter_table_missing_or_empty")
        if not isinstance(result.get("missing_information"), list):
            errors.append("methods_missing_information_must_be_list")
    elif profile == "latex" and result.get("status") == "success":
        pdf = result.get("compiled_pdf")
        if not pdf:
            errors.append("latex_success_requires_compiled_pdf")
    elif profile == "citation":
        map_rows = result.get("citation_map")
        if isinstance(map_rows, list):
            for index, row in enumerate(map_rows):
                if isinstance(row, dict) and not row.get("support"):
                    warnings.append(f"citation_support_unclassified:{index}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--result", default="/app/output/result.json")
    parser.add_argument("--skill-root", default=".")
    parser.add_argument("--profile", choices=sorted(PROFILE_FIELDS), default="generic")
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--report",
        help="Write the machine-readable validation report to this path.",
    )
    args = parser.parse_args()

    errors: list[str] = []
    warnings: list[str] = []
    case_path = Path(args.case)
    result_path = Path(args.result)
    skill_root = Path(args.skill_root)

    if not case_path.exists():
        errors.append(f"case_not_found:{case_path}")
        case_data: Any = {}
    else:
        try:
            case_data = load_json(case_path)
        except Exception as exc:
            errors.append(f"case_json_invalid:{type(exc).__name__}:{exc}")
            case_data = {}

    if not result_path.exists():
        errors.append(f"result_not_found:{result_path}")
        result_data: Any = {}
    else:
        try:
            result_data = load_json(result_path)
        except Exception as exc:
            errors.append(f"result_json_invalid:{type(exc).__name__}:{exc}")
            result_data = {}
        if not isinstance(result_data, dict):
            errors.append("result_must_be_json_object")
            result_data = {}

    expected_case_id = ""
    if isinstance(case_data, dict):
        nested_case = case_data.get("case", {})
        expected_case_id = str(
            case_data.get("case_id")
            or case_data.get("caseId")
            or case_data.get("lesson_id")
            or case_data.get("id")
            or (nested_case.get("id", "") if isinstance(nested_case, dict) else "")
        )
    if expected_case_id and str(result_data.get("case_id", "")) != expected_case_id:
        errors.append(
            f"case_id_mismatch:expected={expected_case_id}:actual={result_data.get('case_id')}"
        )
    if not result_data.get("case_id"):
        errors.append("missing_case_id")
    if result_data.get("status") not in {"success", "partial", "unable", "failed"}:
        errors.append("status_must_be_success_partial_unable_or_failed")
    if not isinstance(result_data.get("sources"), list):
        errors.append("sources_must_be_a_list")
    elif result_data.get("status") == "success" and not result_data.get("sources"):
        errors.append("successful_result_requires_sources")
    for index, source in enumerate(result_data.get("sources", [])):
        if not isinstance(source, dict):
            errors.append(f"source_not_object:{index}")
        elif not source.get("source_id"):
            errors.append(f"source_id_missing:{index}")
    if "uncertainty" not in result_data:
        errors.append("missing_uncertainty")
    elif not isinstance(result_data.get("uncertainty"), list):
        errors.append("uncertainty_must_be_a_list")
    if "change_records" not in result_data:
        errors.append("missing_change_records")
    elif not isinstance(result_data.get("change_records"), list):
        errors.append("change_records_must_be_a_list")

    contract = find_contract(case_data)
    fields = expected_fields(contract)
    missing = [name for name in fields if name not in result_data]
    if missing:
        errors.append("missing_output_contract_fields:" + ",".join(missing))

    forbidden = find_forbidden_strings(result_data)
    if forbidden:
        errors.append("credential_like_value_in_result:" + ",".join(forbidden))

    validate_profile(args.profile, result_data, errors, warnings)

    if skill_root.exists():
        text_files = [
            path
            for path in skill_root.rglob("*")
            if path.is_file()
            and path.suffix.lower()
            in {".md", ".txt", ".py", ".yaml", ".yml", ".json", ".csv"}
        ]
        total = sum(path.stat().st_size for path in text_files)
        oversized = [str(path) for path in text_files if path.stat().st_size > 500_000]
        symlinks = [str(path) for path in skill_root.rglob("*") if path.is_symlink()]
        if len(text_files) > 50:
            errors.append(f"too_many_text_files:{len(text_files)}")
        if total > 2_000_000:
            errors.append(f"text_files_over_2MB:{total}")
        if oversized:
            errors.append("text_file_over_500KB:" + ",".join(oversized))
        if symlinks:
            errors.append("symlinks_not_allowed:" + ",".join(symlinks))

    report = {
        "status": "passed" if not errors else "failed",
        "profile": args.profile,
        "case_path": str(case_path),
        "result_path": str(result_path),
        "errors": errors,
        "warnings": warnings,
        "expected_contract_fields": fields,
        "result_status": result_data.get("status"),
    }
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"validation={report['status']} profile={args.profile}")
        for error in errors:
            print(f"ERROR {error}")
        for warning in warnings:
            print(f"WARN {warning}")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
