#!/usr/bin/env python3
"""Create a minimal contract-complete result without semantic placeholders."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any


CONTRACT_KEYS = {
    "output_contract",
    "outputcontract",
    "contract_fields",
    "required_fields",
    "output_fields",
}


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def find_contract(mapping: dict[str, Any], depth: int = 0) -> dict[str, Any] | list:
    if depth > 4:
        return {}
    for key, value in mapping.items():
        if str(key).lower() in CONTRACT_KEYS and isinstance(value, (dict, list)):
            return value
    for key in ("case", "input", "task", "contract", "metadata", "config"):
        value = mapping.get(key)
        if isinstance(value, dict):
            found = find_contract(value, depth + 1)
            if found:
                return found
    return {}


def contract_from_task(text: str) -> dict[str, Any] | list:
    for match in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S):
        try:
            value = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            found = find_contract(value)
            if found:
                return found
    return {}


def normalize_contract(contract: dict[str, Any] | list) -> dict[str, Any]:
    if isinstance(contract, list):
        return {
            str(item): None
            for item in contract
            if isinstance(item, (str, int, float))
        }
    result: dict[str, Any] = {}
    for key, spec in contract.items():
        if key in {"case_id", "status", "status_reason", "uncertainty",
                   "change_records", "sources"}:
            continue
        result[str(key)] = spec
    return result


def default_for(spec: Any) -> Any:
    if isinstance(spec, dict):
        if "properties" in spec:
            return {
                str(key): default_for(child)
                for key, child in (spec.get("properties") or {}).items()
            }
        if "fields" in spec:
            return default_for(spec["fields"])
        value_type = str(spec.get("type", "")).lower()
        if value_type in {"array", "list"}:
            return []
        if value_type in {"object", "dict", "mapping"}:
            return {}
        if value_type in {"string", "text"}:
            return ""
        if value_type in {"number", "integer", "float", "boolean", "bool"}:
            return None
        return {}
    if isinstance(spec, list):
        return []
    value_type = str(spec).strip().lower()
    if value_type in {"array", "list"}:
        return []
    if value_type in {"object", "dict", "mapping"}:
        return {}
    if value_type in {"string", "text"}:
        return ""
    if value_type in {"number", "integer", "float", "boolean", "bool"}:
        return None
    return None


def atomic_write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--task", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--status", default="partial")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    result_path = args.out / "result.json"
    if result_path.exists() and not args.force:
        print(json.dumps({"status": "preserved", "result": str(result_path)}))
        return 0

    case = load_json(args.case)
    contract = find_contract(case)
    if not contract and args.task and args.task.exists():
        contract = contract_from_task(
            args.task.read_text(encoding="utf-8", errors="replace")
        )
    normalized = normalize_contract(contract)

    result: dict[str, Any] = {
        "case_id": str(
            case.get("case_id")
            or case.get("id")
            or case.get("caseId")
            or "unknown"
        ),
        "status": args.status,
        "status_reason": "minimal contract baseline; semantic work pending",
        "uncertainty": [],
        "change_records": [],
        "sources": [],
    }
    if contract:
        result["output_contract"] = contract
    for key, spec in normalized.items():
        result.setdefault(key, default_for(spec))

    atomic_write(result_path, result)
    print(
        json.dumps(
            {
                "status": "created",
                "result": str(result_path),
                "contract_fields": len(normalized),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
