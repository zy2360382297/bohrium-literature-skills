#!/usr/bin/env python3
"""Inventory six reproducible-methods elements from supplied materials."""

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
REFERENCE_PATH_RE = re.compile(
    r"(?:^|[\\/_.-])(?:refs?|references?|bibliography|citation)(?:[\\/_.-]|$)|参考文献",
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
    r"(?:seed|epoch|step|batch|learning[_-]?rate|lr|weight[_-]decay|"
    r"optimizer|scheduler|temperature|pressure|cpu|gpu|memory|thread|"
    r"precision|dtype|dataset|split|fold|metric|threshold|timeout)$",
    re.IGNORECASE,
)
CATEGORY_PATTERNS = {
    "workflow": re.compile(
        r"\b(?:method|procedure|pipeline|workflow|algorithm|step|process|model)\b|" +
        "方法|流程|步骤|算法|模型",
        re.I,
    ),
    "experiment_setup": re.compile(
        r"\b(?:experiment|trial|sample|cohort|participant|condition|treatment|protocol|setup|design)\b|" +
        "实验|试验|样本|队列|受试者|条件|处理|协议|方案|设计|设置",
        re.I,
    ),
    "data_and_splits": re.compile(
        r"\b(?:dataset|data set|corpus|benchmark|training|validation|test set|split|fold|partition)\b|" +
        "数据集|语料库|基准|训练|验证|测试集|划分|折|分组",
        re.I,
    ),
    "baselines_and_metrics": re.compile(
        r"\b(?:baseline|control|compared (?:with|to)|metric|accuracy|f1|auc|precision|recall|bleu|rouge|rmse|mae|loss)\b|" +
        "基线|对照|指标|准确率|精确率|召回率|损失",
        re.I,
    ),
    "environment_reproducibility": re.compile(
        r"\b(?:seed|random|hardware|gpu|cpu|version|python|cuda|cudnn|framework|environment|command|reproduc|deterministic)\b|" +
        "随机种子|种子|硬件|版本|环境|命令|复现|确定性",
        re.I,
    ),
    "limitations_and_validation": re.compile(
        r"\b(?:limitation|future work|bias|assumption|constraint|not tested|generaliz|validity|threat)\b|" +
        "局限|不足|未来工作|偏差|假设|约束|未测试|泛化|有效性|威胁",
        re.I,
    ),
}
METRIC_RE = re.compile(
    r"\b(accuracy|precision|recall|f1(?:-score)?|auc|roc-auc|bleu|rouge(?:-[lL])?|meteor|rmse|mae|mse|loss)\b"
    r"(?:\s*(?:=|:|of|was|were|is|reached|achieved|score(?:d)?))?"
    r"\s*([-+]?\d+(?:\.\d+)?\s*%?)",
    re.I,
)
PROSE_PARAMETER_LABEL = (
    r"(?P<name>(?:random[ _-]?seed|seed|learning[ _-]?rate|batch[ _-]?size|"
    r"weight[ _-]?decay|dropout(?:[ _-]?rate)?|temperature|pressure|"
    r"flow[ _-]?rate|concentration|pH|sample[ _-]?size|"
    r"training[ _-]?size|folds?|repetitions?|epochs?|steps?|iterations?|"
    r"threshold|cutoff|precision|timeout))"
)
PROSE_NUMBER = (
    r"(?P<value>[-+]?\d+(?:\.\d+)?\s*(?:%|K|degC|C|MPa|kPa|Pa|mL|L|mg|g|kg|"
    r"um|nm|ms|s|min|h|hours?|days?|Hz|kHz|MHz|V|mA|A)?)"
)
PROSE_PARAMETER_PATTERNS = (
    re.compile(
        PROSE_PARAMETER_LABEL
        + r"\s+(?:was|were|is|are)\s+(?:set|fixed|held|configured)\s+"
        + r"(?:to|at)\s+" + PROSE_NUMBER,
        re.I,
    ),
    re.compile(
        PROSE_PARAMETER_LABEL
        + r"\s+(?:was|were|is|are|=|:)\s+" + PROSE_NUMBER,
        re.I,
    ),
    re.compile(
        PROSE_PARAMETER_LABEL + r"\s+(?:of|at)\s+" + PROSE_NUMBER,
        re.I,
    ),
    re.compile(
        r"\b(?:trained|run|executed|iterated)\s+for\s+"
        r"(?P<value>[-+]?\d+(?:\.\d+)?)\s+"
        r"(?P<name>epochs?|steps?|iterations?)\b",
        re.I,
    ),
)
PROSE_TEMPERATURE_RE = re.compile(
    r"\b(?:heated|incubated|cooled|annealed|held)\s+at\s+"
    r"(?P<value>[-+]?\d+(?:\.\d+)?)\s*(?P<unit>K|degC|C)\b",
    re.I,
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
            if key.lower() in {"path", "file", "filename", "material", "artifact", "manifest", "config", "log", "code"} and isinstance(child, str):
                yield child
            yield from iter_path_strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_path_strings(child)


def discover_inputs(case_path: Path, case_data: Any, output: Path) -> list[Path]:
    declared: dict[Path, None] = {}
    for item in iter_path_strings(case_data):
        path = Path(item)
        if not path.is_absolute():
            path = case_path.parent / path
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            declared[path.resolve()] = None
    for path in case_path.parent.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        resolved = path.resolve()
        try:
            resolved.relative_to(output.parent.resolve())
            continue
        except ValueError:
            pass
        if resolved.name in {"case.json", "task.md"}:
            continue
        declared[resolved] = None
    return sorted(set(declared), key=lambda path: str(path).lower())


def clean_scalar(value: Any) -> Any:
    if isinstance(value, bool) or isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        return value.strip().strip("'\"" )[:2000]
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


def line_number(text: str, offset: int) -> int:
    return text[: max(0, offset)].count("\n") + 1


def section_at(text: str, offset: int) -> str:
    headings = list(re.finditer(r"(?m)^\s{0,3}(?:#{1,6}\s+.+|(?:\d+(?:\.\d+)*)[.)]?\s+[A-Z\u4e00-\u9fff][^\n]{0,100})$", text[:offset]))
    return headings[-1].group(0).strip("# ").strip() if headings else ""


def is_reference_like(path: Path, text: str) -> bool:
    source = str(path).replace("\\", "/")
    if REFERENCE_PATH_RE.search(source):
        return True
    value = text.strip()
    if re.match(r"^(?:references?|bibliography)\s*$", value, re.IGNORECASE):
        return True
    if re.match(r"^\[\d+\]\s+", value):
        return True
    if re.search(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b", value):
        return True
    if re.search(r"\bet al\.", value, re.IGNORECASE) and re.search(r"\b(?:19|20)\d{2}\b", value):
        return True
    return False


def sentence_rows(path: Path, text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cursor = 0
    for line_match in re.finditer(r"(?m)^.+(?:\n|$)", text):
        line = line_match.group(0).strip()
        if not line or line.startswith(("#", "%", "//")):
            cursor += len(line_match.group(0))
            continue
        for match in re.finditer(r"[^.!?。！？]+(?:[.!?。！？]+|$)", line):
            quote = match.group(0).strip()
            if len(quote) < 18:
                continue
            offset = line_match.start() + match.start()
            rows.append(
                {
                    "text": quote,
                    "source": str(path.resolve()),
                    "locator": f"line {line_number(text, offset)}",
                    "line": line_number(text, offset),
                    "section": section_at(text, offset),
                    "source_quote": quote,
                }
            )
        cursor += len(line_match.group(0))
    return rows


def scan_json(path: Path, text: str) -> list[dict[str, Any]]:
    try:
        values = [json.loads(line) for line in text.splitlines() if line.strip()] if path.suffix.lower() == ".jsonl" else [json.loads(text)]
    except Exception:
        return []
    rows: list[dict[str, Any]] = []
    for value in values:
        for json_path, scalar in flatten_json(value):
            key = json_path.rsplit(".", 1)[-1].split("[", 1)[0]
            if not KEY_FAMILY_RE.search(key) and not path.name.lower().endswith((".json", ".jsonl", ".yaml", ".yml", ".toml")):
                continue
            rows.append({"name": key, "value": scalar, "source": str(path.resolve()), "locator": json_path, "unit": None, "source_quote": f"{json_path}={scalar}"})
    return rows


def split_parameter_value(value: Any) -> tuple[Any, str | None]:
    text = str(clean_scalar(value) or "").strip()
    match = re.match(
        r"^([-+]?\d+(?:\.\d+)?)\s*([A-Za-z%?]+(?:\s+[A-Za-z]+)?)$",
        text,
    )
    if match:
        return match.group(1), match.group(2).strip()
    return clean_scalar(value), None


def scan_text(path: Path, text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    parameters: list[dict[str, Any]] = []
    commands: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for line_number_value, line in enumerate(text.splitlines(), start=1):
        if is_reference_like(path, line):
            continue
        assignment = ASSIGNMENT_RE.match(line)
        if assignment and not SENSITIVE_KEY_RE.search(assignment.group(1)):
            key, value = assignment.group(1), clean_scalar(assignment.group(2))
            marker = (str(path), str(key), str(line_number_value))
            if marker not in seen:
                seen.add(marker)
                parameters.append({"name": key, "value": value, "source": str(path.resolve()), "locator": f"line {line_number_value}", "unit": None, "source_quote": line.strip()})
        for key, value in FLAG_RE.findall(line):
            if SENSITIVE_KEY_RE.search(key):
                continue
            marker = (str(path), key, str(line_number_value))
            if marker not in seen:
                seen.add(marker)
                parameters.append({"name": key, "value": clean_scalar(value), "source": str(path.resolve()), "locator": f"line {line_number_value}", "unit": None, "source_quote": line.strip()})
        prose_matches: list[tuple[str, str, str, str]] = []
        for pattern in PROSE_PARAMETER_PATTERNS:
            for match in pattern.finditer(line):
                prose_matches.append(
                    (
                        match.group("name"),
                        match.group("value"),
                        "reported_only",
                        "verbatim_prose_report",
                    )
                )
        for match in PROSE_TEMPERATURE_RE.finditer(line):
            prose_matches.append(
                (
                    "temperature",
                    f"{match.group('value')} {match.group('unit')}",
                    "inferred_from_source",
                    "verbatim_condition_with_inferred_label",
                )
            )
        for name, raw_value, status, evidence_kind in prose_matches:
            normalized_name = re.sub(r"[ _-]+", " ", name).strip()
            if not normalized_name or SENSITIVE_KEY_RE.search(normalized_name):
                continue
            value, unit = split_parameter_value(raw_value)
            marker = (str(path), normalized_name.casefold(), str(line_number_value))
            if marker in seen:
                continue
            seen.add(marker)
            parameters.append(
                {
                    "name": normalized_name,
                    "value": value,
                    "unit": unit,
                    "source": str(path.resolve()),
                    "locator": f"line {line_number_value}",
                    "source_quote": line.strip(),
                    "status": status,
                    "verification": "verbatim_source_quote",
                    "evidence_type": evidence_kind,
                }
            )
        command = COMMAND_RE.match(line)
        if command:
            commands.append({"command": command.group(1).strip(), "source": str(path.resolve()), "locator": f"line {line_number_value}"})
    return parameters, commands


def classify_evidence(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    sections: dict[str, list[dict[str, Any]]] = {name: [] for name in CATEGORY_PATTERNS}
    for row in rows:
        for category, pattern in CATEGORY_PATTERNS.items():
            if pattern.search(row["text"]):
                sections[category].append({**row, "category": category, "evidence_type": "direct_quote"})
    for category in sections:
        unique: dict[tuple[str, str], dict[str, Any]] = {}
        for row in sections[category]:
            unique[(str(row["source"]), str(row["locator"]))] = row
        sections[category] = list(unique.values())[:16]
    return sections


def normalized_parameter(name: str) -> str:
    value = re.sub(r"^--", "", str(name)).casefold()
    return re.sub(r"[^a-z0-9]+", "_", value).strip("_")


def parameter_conflicts(parameters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in parameters:
        groups.setdefault(normalized_parameter(str(row.get("name") or "")), []).append(row)
    conflicts: list[dict[str, Any]] = []
    for name, rows in groups.items():
        values = {str(row.get("value")) for row in rows}
        if len(values) > 1:
            conflicts.append({"parameter": name, "values": [{"value": row.get("value"), "source": row.get("source"), "locator": row.get("locator"), "quote": row.get("source_quote")} for row in rows], "resolution": "needs_confirm"})
    return conflicts


def metric_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for row in rows:
        for match in METRIC_RE.finditer(row["text"]):
            output.append({"metric": match.group(1), "value": match.group(2), "source": row["source"], "locator": row["locator"], "source_quote": row["text"], "verification": "exact_source_substring"})
    return output


def build_markdown(sections: dict[str, list[dict[str, Any]]], parameters: list[dict[str, Any]], conflicts: list[dict[str, Any]]) -> str:
    headings = {
        "workflow": "Method Workflow",
        "experiment_setup": "Experimental Setup",
        "data_and_splits": "Data and Splits",
        "baselines_and_metrics": "Baselines and Metrics",
        "environment_reproducibility": "Environment and Reproducibility",
        "limitations_and_validation": "Limitations and Validation",
    }
    lines = ["# Methods and Experiments"]
    for category, heading in headings.items():
        lines.append(f"\n## {heading}\n")
        rows = sections.get(category, [])
        if rows:
            for row in rows[:8]:
                lines.append(f"- {row['text']} ({Path(row['source']).name}:{row['locator']}; quote: `{row['source_quote']}`)")
        else:
            lines.append("- Not reported in the supplied materials; `needs_confirm`.")
    lines.append("\n## Parameters\n")
    if parameters:
        lines.extend(f"- `{row['name']}` = `{row['value']}` ({Path(row['source']).name}:{row['locator']})" for row in parameters[:100])
    else:
        lines.append("- No explicit parameter assignment was found; `needs_confirm`.")
    if conflicts:
        lines.append("\n## Conflicts requiring author confirmation\n")
        lines.extend(f"- `{row['parameter']}`: " + "; ".join(f"{item['value']} at {Path(item['source']).name}:{item['locator']}" for item in row["values"]) for row in conflicts)
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--blocks", help="Optional JSONL of extracted evidence blocks")
    parser.add_argument("--out", default="/app/work/methods-inventory.json")
    args = parser.parse_args()

    case_path, output = Path(args.case), Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        case_data = json.loads(case_path.read_text(encoding="utf-8"))
        case_error = None
    except Exception as exc:
        case_data = {}
        case_error = f"{type(exc).__name__}: {exc}"

    inputs = discover_inputs(case_path, case_data, output)
    parameters: list[dict[str, Any]] = []
    commands: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    warnings: list[str] = []
    for path in inputs:
        if is_reference_like(path, ""):
            continue
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except Exception as exc:
            warnings.append(f"{path}: {type(exc).__name__}: {exc}")
            continue
        files.append({"path": str(path), "sha256": sha256(path), "bytes": path.stat().st_size})
        parameters.extend(scan_json(path, text))
        text_parameters, text_commands = scan_text(path, text)
        parameters.extend(text_parameters)
        commands.extend(text_commands)
        evidence_rows.extend(
            row
            for row in sentence_rows(path, text)
            if not is_reference_like(path, row["text"])
        )

    block_count = 0
    if args.blocks:
        block_path = Path(args.blocks)
        if block_path.exists():
            files.append({"path": str(block_path.resolve()), "sha256": sha256(block_path), "bytes": block_path.stat().st_size})
            for line_number_value, line in enumerate(block_path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
                if not line.strip():
                    continue
                try:
                    block = json.loads(line)
                except Exception:
                    warnings.append(f"{block_path}: invalid JSONL at line {line_number_value}")
                    continue
                text_value = str(block.get("text") or "").strip()
                if len(text_value) < 18:
                    continue
                source_value = str(block.get("source_file") or block.get("path") or block.get("source_id") or "evidence-source")
                if is_reference_like(Path(source_value), text_value):
                    continue
                block_count += 1
                locator_parts = []
                if block.get("page") is not None:
                    locator_parts.append(f"page {block.get('page')}")
                if block.get("paragraph_id"):
                    locator_parts.append(f"paragraph {block.get('paragraph_id')}")
                if block.get("block_id"):
                    locator_parts.append(f"block {block.get('block_id')}")
                locator_value = "; ".join(locator_parts) or f"evidence line {line_number_value}"
                evidence_rows.append({
                    "text": text_value,
                    "source": source_value,
                    "locator": locator_value,
                    "line": block.get("line"),
                    "section": str(block.get("section") or ""),
                    "source_quote": text_value,
                })
                text_parameters, text_commands = scan_text(Path(source_value), text_value)
                parameters.extend(text_parameters)
                commands.extend(text_commands)

    unique_parameters: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in parameters:
        unique_parameters[(str(item.get("name")), str(item.get("value")), str(item.get("locator")))] = item
    parameters = sorted(unique_parameters.values(), key=lambda item: (str(item.get("source")), str(item.get("locator"))))
    unique_commands: dict[tuple[str, str], dict[str, Any]] = {}
    for item in commands:
        unique_commands[(str(item.get("command")), str(item.get("locator")))] = item
    commands = sorted(unique_commands.values(), key=lambda item: (str(item.get("source")), str(item.get("locator"))))
    sections = classify_evidence(evidence_rows)
    conflicts = parameter_conflicts(parameters)
    metrics = metric_rows(evidence_rows)
    missing = [category for category, rows in sections.items() if not rows]
    for category in missing:
        sections[category] = [{"text": "Not reported in supplied materials.", "source": "material_gap", "locator": "not_reported", "section": "", "source_quote": "", "category": category, "status": "needs_confirm"}]

    markdown = build_markdown(sections, parameters, conflicts)
    completeness = {category: bool(rows) and rows[0].get("locator") != "not_reported" for category, rows in sections.items()}
    result = {
        "schema_version": "methods-inventory/v2",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "success" if (inputs or block_count) and all(completeness.values()) and not warnings else ("partial" if (inputs or block_count) else "unable"),
        "case_path": str(case_path),
        "case_error": case_error,
        "files": files,
        "method_sections": sections,
        "section_completeness": completeness,
        "parameters": parameters,
        "commands": commands,
        "metrics": metrics,
        "conflicts": conflicts,
        "facts": [row for row in parameters + metrics if row.get("source_quote")],
        "needs_confirm": [{"item": category, "reason": "No direct source evidence was found."} for category in missing],
        "warnings": warnings,
        "missing_information": [f"No direct evidence for required section: {category}." for category in missing],
        "chapter_markdown": markdown,
    }
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output.parent / "methods-brief.md").write_text(markdown, encoding="utf-8", newline="\n")
    print(json.dumps({"status": result["status"], "files": len(files), "parameters": len(parameters), "commands": len(commands), "sections_complete": sum(completeness.values()), "conflicts": len(conflicts), "out": str(output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
