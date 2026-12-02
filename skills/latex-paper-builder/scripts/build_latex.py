#!/usr/bin/env python3
"""Compile a LaTeX paper with bounded retries and record a reproducible build."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def tool_version(command: str, args: list[str] | None = None) -> str | None:
    executable = shutil.which(command)
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable] + (args or ["--version"]),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        text = (result.stdout or result.stderr).strip().splitlines()
        return text[0] if text else executable
    except Exception:
        return executable


def run(command: list[str], cwd: Path, timeout: int) -> dict:
    started = datetime.now(timezone.utc)
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return {
            "command": command,
            "started_at": started.isoformat(),
            "exit_code": result.returncode,
            "stdout_tail": (result.stdout or "")[-12000:],
            "stderr_tail": (result.stderr or "")[-12000:],
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "command": command,
            "started_at": started.isoformat(),
            "exit_code": 124,
            "stdout_tail": (exc.stdout or "")[-12000:] if isinstance(exc.stdout, str) else "",
            "stderr_tail": "timeout",
        }
    except Exception as exc:
        return {
            "command": command,
            "started_at": started.isoformat(),
            "exit_code": 1,
            "stdout_tail": "",
            "stderr_tail": f"{type(exc).__name__}: {exc}",
        }


def render_preview(pdf_path: Path, preview_path: Path) -> str | None:
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    for module_name in ("pymupdf", "fitz"):
        try:
            module = __import__(module_name)
            document = module.open(pdf_path)
            try:
                if len(document):
                    pixmap = document[0].get_pixmap(
                        matrix=module.Matrix(150 / 72, 150 / 72),
                        alpha=False,
                    )
                    pixmap.save(preview_path)
                    return str(preview_path)
            finally:
                document.close()
        except Exception:
            continue
    executable = shutil.which("pdftoppm")
    if executable:
        record = run(
            [
                executable,
                "-f",
                "1",
                "-singlefile",
                "-png",
                "-r",
                "150",
                str(pdf_path),
                str(preview_path.with_suffix("")),
            ],
            pdf_path.parent,
            60,
        )
        if record["exit_code"] == 0 and preview_path.exists():
            return str(preview_path)
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True)
    parser.add_argument("--main", default="main.tex")
    parser.add_argument("--out-record", default="/app/output/latex-build.json")
    parser.add_argument(
        "--engine",
        choices=["auto", "latexmk", "latexmk-xelatex", "pdflatex", "xelatex", "lualatex"],
        default="auto",
    )
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument(
        "--fail-on-error",
        action="store_true",
        help="Return nonzero when the build does not produce a current PDF.",
    )
    args = parser.parse_args()

    source = Path(args.source_dir).resolve()
    main_tex = source / args.main
    if not main_tex.exists():
        print(f"ERROR: main TeX file not found: {main_tex}", file=sys.stderr)
        return 2

    commands: list[dict] = []
    engine = args.engine
    latexmk = shutil.which("latexmk")
    pdflatex = shutil.which("pdflatex")
    xelatex = shutil.which("xelatex")
    lualatex = shutil.which("lualatex")
    if engine == "auto":
        engine = (
            "latexmk"
            if latexmk
            else ("xelatex" if xelatex else ("lualatex" if lualatex else ("pdflatex" if pdflatex else "")))
        )
    elif engine == "latexmk" and not latexmk:
        engine = ""
    elif engine == "latexmk-xelatex" and not (latexmk and xelatex):
        engine = ""
    elif engine == "pdflatex" and not pdflatex:
        engine = ""
    elif engine == "xelatex" and not xelatex:
        engine = ""
    elif engine == "lualatex" and not lualatex:
        engine = ""
    if not engine:
        record = {
            "status": "failed",
            "reason": "no supported LaTeX compiler found",
            "tools": {
                "latexmk": latexmk,
                "pdflatex": pdflatex,
                "xelatex": xelatex,
                "lualatex": lualatex,
                "latexmk_version": tool_version("latexmk"),
                "pdflatex_version": tool_version("pdflatex"),
                "xelatex_version": tool_version("xelatex"),
                "lualatex_version": tool_version("lualatex"),
            },
            "commands": [],
        }
        Path(args.out_record).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_record).write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(record, ensure_ascii=False))
        return 1 if args.fail_on_error else 0

    direct_engine = {
        "pdflatex": pdflatex,
        "xelatex": xelatex,
        "lualatex": lualatex,
    }.get(engine)
    if engine in {"latexmk", "latexmk-xelatex"}:
        latexmk_mode = ["-xelatex"] if engine == "latexmk-xelatex" else ["-pdf"]
        commands.append(
            run(
                [
                    latexmk,
                    *latexmk_mode,
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "-file-line-error",
                    args.main,
                ],
                source,
                args.timeout,
            )
        )
    else:
        common = [
            direct_engine or engine,
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-file-line-error",
            args.main,
        ]
        commands.append(run(common, source, args.timeout))
        stem = main_tex.stem
        aux = source / f"{stem}.aux"
        if commands[-1]["exit_code"] == 0 and aux.exists():
            aux_text = aux.read_text(encoding="utf-8", errors="replace")
            if "\\bibdata" in aux_text and shutil.which("bibtex"):
                commands.append(run(["bibtex", stem], source, args.timeout))
            if "\\abx@aux@" in aux_text and shutil.which("biber"):
                commands.append(run(["biber", stem], source, args.timeout))
        for _ in range(2):
            if commands[-1]["exit_code"] != 0:
                break
            commands.append(run(common, source, args.timeout))

    pdf_path = source / f"{main_tex.stem}.pdf"
    first_error = ""
    log_path = source / f"{main_tex.stem}.log"
    if log_path.exists():
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        for index, line in enumerate(lines):
            if line.startswith("!") or "LaTeX Error:" in line:
                first_error = "\n".join(lines[index : index + 8])
                break

    preview_path = source / "preview" / "page-001.png"
    rendered_preview = render_preview(pdf_path, preview_path) if pdf_path.exists() else None

    success = (
        pdf_path.exists()
        and bool(commands)
        and all(command["exit_code"] == 0 for command in commands)
    )
    record = {
        "status": "success" if success else "failed",
        "engine": engine,
        "source_dir": str(source),
        "main_tex": str(main_tex),
        "pdf": str(pdf_path) if pdf_path.exists() else None,
        "preview": rendered_preview,
        "first_error": first_error or None,
        "tools": {
            "latexmk": latexmk,
            "pdflatex": pdflatex,
            "xelatex": xelatex,
            "lualatex": lualatex,
            "bibtex": shutil.which("bibtex"),
            "biber": shutil.which("biber"),
            "latexmk_version": tool_version("latexmk"),
            "pdflatex_version": tool_version("pdflatex"),
            "xelatex_version": tool_version("xelatex"),
            "lualatex_version": tool_version("lualatex"),
        },
        "commands": commands,
        "environment": {
            "PATH": os.environ.get("PATH", ""),
            "SOURCE_DATE_EPOCH": os.environ.get("SOURCE_DATE_EPOCH"),
            "TEXMFHOME": os.environ.get("TEXMFHOME"),
        },
    }
    out_record = Path(args.out_record)
    out_record.parent.mkdir(parents=True, exist_ok=True)
    out_record.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: record[k] for k in ("status", "engine", "pdf", "preview", "first_error")}, ensure_ascii=False))
    return 0 if success or not args.fail_on_error else 1


if __name__ == "__main__":
    raise SystemExit(main())
