#!/usr/bin/env python3
"""Inventory reproducible methods facts from supplied configs, logs, and code."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


TEXT_SUFFIXES = {
    ".txt", ".md", ".rst", ".json", ".jsonl", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".conf", ".csv", ".tsv", ".log", ".py", ".r", ".jl",
    ".m", ".sh", ".ps1", ".bat", ".tex", ".ipynb",
}
SENSITIVE_KEY_RE = re.compile(
    r"(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)",
    re.IGNORECASE,
)
ASSIGNMENT_RE = re.compile(
    r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.\-]{1,80})\s*[:=]\s*"
    r"(\"[^\"]*\"|'[^']*'|[^#\s,;]+)"
)
FLAG_RE = re.compile(r"(?<!\w)(--[A-Za-z0-9][A-Za-z0-9_.\-]*)(?:[ =])([^\s,;]+)")
COMMAND_RE = re.compile(
    r"^\s*(?:\$\s*)?((?:python(?:3)?|pip(?:3)?|conda|micromamba|mamba|"
    r"git|docker|apptainer|singularity|sbatch|qsub|bsub|bash|sh|"
    r"Rscript|julia|jupyter|latexmk|pdflatex|xelatex|lualatex)\b.*)$",
    re.IGNORECASE,
)
KEY_FAMILY_RE = re.compile(
    r"(?:seed|epoch|step|batch|learning[_-]?rate|lr|weight[_-]?decay|"
    r"optimizer|scheduler|temperature|pressure|cpu|gpu|memory|thread|"
    r"precision|dtype|dataset|split|fold|metric|threshold|timeout)$",
    re.IGNORECASE,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def iter_path_strings(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in {
                "path", "file", "filename", "material", "artifact",
                "manifest", "config", "log", "code",
            } and isinstance(child, str):
                yield child
            yield from iter_path_strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_path_strings(child)


def discover_inputs(case_path: Path, case_data: Any, output: Path) -> list[Path]:
    roots = [case_path.parent]
    declared: list[Path] = []
    for item in iter_path_strings(case_data):
        path = Path(item)
        if not path.is_absolute():
            path = case_path.parent / path
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            declared.append(path)

    found: dict[Path, None] = {}
    for path in declared:
        found[path.resolve()] = None
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            resolved = path.resolve()
            try:
                resolved.relative_to(output.resolve())
                continue
            except ValueError:
                pass
            if resolved.name in {"case.json", "task.md"}:
                continue
            found[resolved] = None
    return sorted(found, key=lambda path: str(path).lower())


def clean_scalar(value: Any) -> Any:
    if isinstance(value, bool) or isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        value = value.strip().strip("'\"")
        return value[:2000]
    return value


def flatten_json(value: Any, prefix: str = "$") -> Iterable[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}"
            if SENSITIVE_KEY_RE.search(str(key)):
                continue
            if isinstance(child, (dict, list)):
                yield from flatten_json(child, path)
            else:
                yield path, clean_scalar(child)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            path = f"{prefix}[{index}]"
            if isinstance(child, (dict, list)):
                yield from flatten_json(child, path)
            else:
                yield path, clean_scalar(child)


def scan_json(path: Path, text: str) -> list[dict[str, Any]]:
    try:
        if path.suffix.lower() == ".jsonl":
            values = [
                json.loads(line)
                for line in text.splitlines()
                if line.strip()
            ]
        else:
            values = [json.loads(text)]
    except Exception:
        return []
    rows: list[dict[str, Any]] = []
    for value in values:
        for json_path, scalar in flatten_json(value):
            key = json_path.rsplit(".", 1)[-1].split("[", 1)[0]
            if not KEY_FAMILY_RE.search(key) and not path.name.lower().endswith(
                (".json", ".jsonl", ".yaml", ".yml", ".toml")
            ):
                continue
            rows.append(
                {
                    "name": key,
                    "value": scalar,
                    "source": str(path),
                    "locator": json_path,
                    "unit": None,
                }
            )
    return rows


def scan_text(path: Path, text: str) -> tuple[list[dict], list[dict]]:
    parameters: list[dict[str, Any]] = []
    commands: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.rstrip()
        assignment = ASSIGNMENT_RE.match(line)
        if assignment and not SENSITIVE_KEY_RE.search(assignment.group(1)):
            key, value = assignment.group(1), clean_scalar(assignment.group(2))
            marker = (str(path), str(key), line_number)
            if marker not in seen:
                seen.add(marker)
                parameters.append(
                    {
                        "name": key,
                        "value": value,
                        "source": str(path),
                        "locator": f"line {line_number}",
                        "unit": None,
                    }
                )
        for key, value in FLAG_RE.findall(line):
            if SENSITIVE_KEY_RE.search(key):
                continue
            marker = (str(path), key, line_number)
            if marker not in seen:
                seen.add(marker)
                parameters.append(
                    {
                        "name": key,
                        "value": clean_scalar(value),
                        "source": str(path),
                        "locator": f"line {line_number}",
                        "unit": None,
                    }
                )
        command = COMMAND_RE.match(line)
        if command:
            commands.append(
                {
                    "command": command.group(1).strip(),
                    "source": str(path),
                    "locator": f"line {line_number}",
                }
            )
    return parameters, commands


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--out", default="/app/work/methods-inventory.json")
    args = parser.parse_args()

    case_path = Path(args.case)
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        case_data = json.loads(case_path.read_text(encoding="utf-8"))
    except Exception as exc:
        case_data = {}
        case_error = f"{type(exc).__name__}: {exc}"
    else:
        case_error = None

    inputs = discover_inputs(case_path, case_data, output)
    parameters: list[dict[str, Any]] = []
    commands: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    warnings: list[str] = []
    for path in inputs:
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = raw.decode("utf-8-sig")
            except Exception as exc:
                warnings.append(f"{path}: unreadable UTF-8 text: {type(exc).__name__}: {exc}")
                continue
        except Exception as exc:
            warnings.append(f"{path}: {type(exc).__name__}: {exc}")
            continue
        files.append(
            {
                "path": str(path),
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
            }
        )
        parameters.extend(scan_json(path, text))
        text_parameters, text_commands = scan_text(path, text)
        parameters.extend(text_parameters)
        commands.extend(text_commands)

    unique_parameters: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in parameters:
        key = (str(item.get("name")), str(item.get("value")), str(item.get("locator")))
        unique_parameters[key] = item
    unique_commands: dict[tuple[str, str], dict[str, Any]] = {}
    for item in commands:
        key = (str(item.get("command")), str(item.get("locator")))
        unique_commands[key] = item

    result = {
        "schema_version": "methods-inventory/v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "success" if inputs and not warnings else ("partial" if inputs else "unable"),
        "case_path": str(case_path),
        "case_error": case_error,
        "files": files,
        "parameters": sorted(
            unique_parameters.values(),
            key=lambda item: (str(item.get("source")), str(item.get("locator"))),
        ),
        "commands": sorted(
            unique_commands.values(),
            key=lambda item: (str(item.get("source")), str(item.get("locator"))),
        ),
        "warnings": warnings,
        "missing_information": [
            "Confirm each parameter and command against the original task and cited source.",
            "Do not infer values that are absent from the supplied files.",
        ],
    }
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": result["status"],
                "files": len(files),
                "parameters": len(result["parameters"]),
                "commands": len(result["commands"]),
                "out": str(output),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
