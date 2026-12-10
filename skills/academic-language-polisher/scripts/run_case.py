#!/usr/bin/env python3
"""Create a contract-safe result, extract evidence, and finalize artifacts.

The model still performs semantic refinement. This command is the deterministic
bootstrap so a failed model turn or optional dependency never leaves an empty
result.json.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def tail(text: str, limit: int = 4000) -> str:
    return text[-limit:] if text else ""


def run_command(command: list[str], timeout: int = 840) -> dict:
    try:
        completed = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return {
            "command": command,
            "returncode": completed.returncode,
            "stdout_tail": tail(completed.stdout),
            "stderr_tail": tail(completed.stderr),
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "command": command,
            "returncode": 124,
            "stdout_tail": tail(str(exc.stdout or "")),
            "stderr_tail": "command timed out",
            "timed_out": True,
        }


def minimal_emergency_result(case_path: Path, out: Path, reason: str) -> None:
    try:
        case = json.loads(case_path.read_text(encoding="utf-8"))
        case = case if isinstance(case, dict) else {}
    except Exception:
        case = {}
    out.mkdir(parents=True, exist_ok=True)
    result = {
        "case_id": str(case.get("case_id") or case.get("id") or "unknown"),
        "status": "partial",
        "status_reason": reason,
        "sources": [],
        "uncertainty": [{"issue": reason, "handling": "review input and rerun"}],
        "change_records": [],
    }
    (out / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", required=True)
    parser.add_argument("--case", default="/input/case.json", type=Path)
    parser.add_argument("--task", default="/input/task.md", type=Path)
    parser.add_argument("--work", default="/app/work", type=Path)
    parser.add_argument("--out", default="/app/output", type=Path)
    parser.add_argument("--timeout", default=840, type=int)
    args = parser.parse_args()

    skill = Path(__file__).resolve().parent.parent
    scripts = skill / "scripts"
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    result_path = args.out / "result.json"
    log: dict = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "profile": args.profile,
        "case": str(args.case),
        "task": str(args.task),
        "steps": [],
    }

    initializer = scripts / "init_result.py"
    if initializer.exists():
        init_command = [
            sys.executable,
            str(initializer),
            "--case", str(args.case),
            "--out", str(args.out),
        ]
        if args.task.exists():
            init_command.extend(["--task", str(args.task)])
        log["steps"].append(run_command(init_command))
    else:
        minimal_emergency_result(args.case, args.out, "init_result.py is unavailable")
        log["steps"].append({"command": [], "returncode": 1, "stderr_tail": "init_result.py missing"})

    finalizer = scripts / "case_finalizer.py"
    if finalizer.exists():
        finalize_command = [
            sys.executable,
            str(finalizer),
            "--profile", args.profile,
            "--case", str(args.case),
            "--task", str(args.task),
            "--work", str(args.work),
            "--out", str(args.out),
            "--evidence", str(args.work / "evidence"),
            "--preserve-status",
        ]
        log["steps"].append(run_command(finalize_command, timeout=max(30, args.timeout)))
    else:
        log["steps"].append({"command": [], "returncode": 1, "stderr_tail": "case_finalizer.py missing"})

    log["finished_at"] = datetime.now(timezone.utc).isoformat()
    log["result_exists"] = result_path.exists()
    (args.out / "run-command-log.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    if not result_path.exists():
        minimal_emergency_result(args.case, args.out, "bootstrap commands produced no result")
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except Exception:
        result = {}
    print(json.dumps({
        "status": result.get("status"),
        "case_id": result.get("case_id"),
        "result": str(result_path),
        "steps": [
            {"returncode": step.get("returncode"), "timed_out": step.get("timed_out")}
            for step in log["steps"]
        ],
    }, ensure_ascii=False, indent=2))
    # Preserve artifacts even when an optional enrichment failed.
    return 0 if result_path.exists() else 1


if __name__ == "__main__":
    raise SystemExit(main())
