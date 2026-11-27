#!/usr/bin/env python3
"""Validate a Skill result against the live case contract and safety limits."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SECRET_RE = re.compile(r"\basp_[A-Za-z0-9]{12,}\b")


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--result", default="/app/output/result.json")
    parser.add_argument("--skill-root", default=".")
    parser.add_argument("--json", action="store_true")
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
        expected_case_id = str(
            case_data.get("case_id")
            or case_data.get("caseId")
            or case_data.get("lesson_id")
            or case_data.get("id")
            or case_data.get("case", {}).get("id", "")
            if isinstance(case_data.get("case", {}), dict)
            else ""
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
    if "uncertainty" not in result_data:
        errors.append("missing_uncertainty")
    if "change_records" not in result_data:
        warnings.append("missing_change_records")

    contract = find_contract(case_data)
    fields = expected_fields(contract)
    missing = [name for name in fields if name not in result_data]
    if missing:
        errors.append("missing_output_contract_fields:" + ",".join(missing))

    forbidden = find_forbidden_strings(result_data)
    if forbidden:
        errors.append("credential_like_value_in_result:" + ",".join(forbidden))

    if skill_root.exists():
        text_files = [
            path
            for path in skill_root.rglob("*")
            if path.is_file() and path.suffix.lower() in {".md", ".txt", ".py", ".yaml", ".yml", ".json", ".csv"}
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
        "errors": errors,
        "warnings": warnings,
        "expected_contract_fields": fields,
        "result_status": result_data.get("status"),
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"validation={report['status']}")
        for error in errors:
            print(f"ERROR {error}")
        for warning in warnings:
            print(f"WARN {warning}")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
