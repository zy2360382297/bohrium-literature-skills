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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True)
    parser.add_argument("--main", default="main.tex")
    parser.add_argument("--out-record", default="/app/output/latex-build.json")
    parser.add_argument("--engine", choices=["auto", "latexmk", "pdflatex"], default="auto")
    parser.add_argument("--timeout", type=int, default=120)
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
    if engine == "auto":
        engine = "latexmk" if latexmk else ("pdflatex" if pdflatex else "")
    if not engine:
        record = {
            "status": "failed",
            "reason": "no supported LaTeX compiler found",
            "tools": {
                "latexmk": latexmk,
                "pdflatex": pdflatex,
                "latexmk_version": tool_version("latexmk"),
                "pdflatex_version": tool_version("pdflatex"),
            },
            "commands": [],
        }
        Path(args.out_record).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_record).write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(record, ensure_ascii=False))
        return 1

    if engine == "latexmk":
        commands.append(
            run(
                [
                    latexmk,
                    "-pdf",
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
            pdflatex or "pdflatex",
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
    preview_ok = False
    if pdf_path.exists():
        try:
            import pymupdf  # type: ignore

            doc = pymupdf.open(pdf_path)
            if len(doc):
                preview_path.parent.mkdir(parents=True, exist_ok=True)
                pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(150 / 72, 150 / 72), alpha=False)
                pix.save(preview_path)
                preview_ok = True
            doc.close()
        except Exception:
            try:
                import fitz  # type: ignore

                doc = fitz.open(pdf_path)
                if len(doc):
                    preview_path.parent.mkdir(parents=True, exist_ok=True)
                    pix = doc[0].get_pixmap(matrix=fitz.Matrix(150 / 72, 150 / 72), alpha=False)
                    pix.save(preview_path)
                    preview_ok = True
                doc.close()
            except Exception:
                preview_ok = False

    success = pdf_path.exists() and commands and commands[-1]["exit_code"] == 0
    record = {
        "status": "success" if success else "failed",
        "engine": engine,
        "source_dir": str(source),
        "main_tex": str(main_tex),
        "pdf": str(pdf_path) if pdf_path.exists() else None,
        "preview": str(preview_path) if preview_ok else None,
        "first_error": first_error or None,
        "tools": {
            "latexmk": latexmk,
            "pdflatex": pdflatex,
            "bibtex": shutil.which("bibtex"),
            "biber": shutil.which("biber"),
            "latexmk_version": tool_version("latexmk"),
            "pdflatex_version": tool_version("pdflatex"),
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
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
