#!/usr/bin/env python3
"""Compile a LaTeX paper with bounded retries and record a reproducible build."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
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


def find_tectonic() -> str | None:
    configured = os.environ.get("TECTONIC", "").strip()
    if configured and Path(configured).is_file():
        return str(Path(configured).resolve())
    return shutil.which("tectonic")


def optional_command(command: str, arguments: list[str], cwd: Path) -> dict:
    executable = shutil.which(command)
    if not executable:
        return {
            "tool": command,
            "available": False,
            "exit_code": None,
            "stdout": "",
            "stderr": "",
        }
    try:
        result = subprocess.run(
            [executable, *arguments],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        return {
            "tool": command,
            "available": True,
            "exit_code": result.returncode,
            "stdout": result.stdout or "",
            "stderr": result.stderr or "",
        }
    except Exception as exc:
        return {
            "tool": command,
            "available": True,
            "exit_code": 1,
            "stdout": "",
            "stderr": f"{type(exc).__name__}: {exc}",
        }


def log_diagnostics(log_path: Path) -> dict:
    if not log_path.exists():
        return {
            "log_present": False,
            "undefined_citations": [],
            "undefined_references": [],
            "rerun_required": [],
            "overfull_boxes": [],
            "underfull_boxes": [],
            "missing_characters": [],
        }
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    undefined_citations: list[str] = []
    undefined_references: list[str] = []
    rerun_required: list[str] = []
    overfull_boxes: list[str] = []
    underfull_boxes: list[str] = []
    missing_characters: list[str] = []
    for line in lines:
        citation = re.search(r"Citation [`']([^']+)' .*undefined", line)
        if citation:
            undefined_citations.append(citation.group(1))
        reference = re.search(r"Reference [`']([^']+)' .*undefined", line)
        if reference:
            undefined_references.append(reference.group(1))
        if "Rerun to get" in line or "Label(s) may have changed" in line:
            rerun_required.append(line.strip())
        if "Overfull \\hbox" in line or "Overfull \\vbox" in line:
            overfull_boxes.append(line.strip())
        if "Underfull \\hbox" in line or "Underfull \\vbox" in line:
            underfull_boxes.append(line.strip())
        if "Missing character:" in line:
            missing_characters.append(line.strip())
    return {
        "log_present": True,
        "undefined_citations": sorted(set(undefined_citations)),
        "undefined_references": sorted(set(undefined_references)),
        "rerun_required": rerun_required[-10:],
        "overfull_boxes": overfull_boxes[-20:],
        "underfull_boxes": underfull_boxes[-20:],
        "missing_characters": missing_characters[-20:],
    }


def pdf_checks(pdf_path: Path) -> dict:
    checks = {
        "pdfinfo": optional_command("pdfinfo", [str(pdf_path)], pdf_path.parent),
        "pdffonts": optional_command("pdffonts", [str(pdf_path)], pdf_path.parent),
        "pdftotext": optional_command(
            "pdftotext", [str(pdf_path), "-"], pdf_path.parent
        ),
    }
    pages: int | None = None
    info = checks["pdfinfo"]
    if info["available"] and info["exit_code"] == 0:
        match = re.search(r"^Pages:\s+(\d+)", info["stdout"], re.MULTILINE)
        if match:
            pages = int(match.group(1))

    font_rows = []
    fonts = checks["pdffonts"]
    if fonts["available"] and fonts["exit_code"] == 0:
        for line in fonts["stdout"].splitlines():
            match = re.search(
                r"\s+(yes|no)\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$",
                line,
                re.IGNORECASE,
            )
            if match:
                font_rows.append(
                    {
                        "line": line.strip(),
                        "embedded": match.group(1).lower() == "yes",
                        "subset": match.group(2).lower() == "yes",
                        "unicode": match.group(3).lower() == "yes",
                    }
                )
    nonembedded = [row["line"] for row in font_rows if not row["embedded"]]

    text = checks["pdftotext"]
    text_value = text["stdout"] if text["available"] and text["exit_code"] == 0 else ""
    return {
        "pages": pages,
        "size_bytes": pdf_path.stat().st_size if pdf_path.exists() else None,
        "font_rows": len(font_rows),
        "nonembedded_fonts": nonembedded,
        "undefined_reference_markers": text_value.count("??"),
        "undefined_citation_markers": text_value.count("[?]"),
        "tools": {
            key: {
                "available": value["available"],
                "exit_code": value["exit_code"],
                "stderr_tail": value["stderr"][-1000:],
            }
            for key, value in checks.items()
        },
        "text_tail": text_value[-4000:],
    }


def source_needs_cjk(path: Path) -> bool:
    text = path.read_text(encoding="utf-8", errors="replace")
    return any(
        "\u3400" <= character <= "\u9fff" or "\u3040" <= character <= "\u30ff"
        for character in text
    )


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


def render_previews(pdf_path: Path, preview_dir: Path, limit: int = 8) -> tuple[list[str], int | None]:
    """Render up to `limit` real PDF pages, preserving a stable page-number order."""
    preview_dir.mkdir(parents=True, exist_ok=True)
    for module_name in ("pymupdf", "fitz"):
        try:
            module = __import__(module_name)
            document = module.open(pdf_path)
            try:
                page_count = len(document)
                paths = []
                for page_index in range(min(page_count, max(1, limit))):
                    preview_path = preview_dir / f"page-{page_index + 1:03d}.png"
                    pixmap = document[page_index].get_pixmap(
                        matrix=module.Matrix(150 / 72, 150 / 72),
                        alpha=False,
                    )
                    pixmap.save(preview_path)
                    paths.append(str(preview_path))
                return paths, page_count
            finally:
                document.close()
        except Exception:
            continue
    executable = shutil.which("pdftoppm")
    if executable:
        prefix = preview_dir / "page"
        record = run(
            [executable, "-png", "-r", "150", str(pdf_path), str(prefix)],
            pdf_path.parent,
            90,
        )
        if record["exit_code"] == 0:
            paths = sorted(str(path) for path in preview_dir.glob("page-*.png"))
            if paths:
                first = preview_dir / "page-001.png"
                generated_first = Path(paths[0])
                if generated_first != first and not first.exists():
                    shutil.copy2(generated_first, first)
                    paths.insert(0, str(first))
                return paths[: max(1, limit)], len(paths)
    first_preview = preview_dir / "page-001.png"
    rendered = render_preview(pdf_path, first_preview)
    return ([rendered] if rendered else []), (1 if rendered else None)


def extract_pdf_text(pdf_path: Path) -> str:
    for module_name in ("pymupdf", "fitz"):
        try:
            module = __import__(module_name)
            document = module.open(pdf_path)
            try:
                return "\n".join(document[index].get_text("text") for index in range(len(document)))
            finally:
                document.close()
        except Exception:
            continue
    record = optional_command("pdftotext", [str(pdf_path), "-"], pdf_path.parent)
    return record["stdout"] if record["available"] and record["exit_code"] == 0 else ""


def text_sha256(value: str) -> str | None:
    normalized = re.sub(r"\s+", " ", value).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest() if normalized else None



def file_sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_clean_rebuild(source: Path, main_name: str, engine: str, timeout: int) -> dict:
    """Rebuild a copied source tree from scratch and compare the PDF hash."""
    ignored = (
        "*.aux", "*.log", "*.pdf", "*.bbl", "*.blg", "*.fls",
        "*.fdb_latexmk", "*.out", "*.toc", "*.lof", "*.lot",
        "*.synctex.gz", "*.xdv", "*.bcf", "*.run.xml",
    )
    with tempfile.TemporaryDirectory(prefix="latex-clean-rebuild-") as temporary:
        project = Path(temporary) / "project"
        shutil.copytree(source, project, ignore=shutil.ignore_patterns(*ignored, "preview"))
        commands: list[dict] = []
        if engine in {"latexmk", "latexmk-xelatex"}:
            executable = shutil.which("latexmk")
            if executable:
                mode = ["-xelatex"] if engine == "latexmk-xelatex" else ["-pdf"]
                commands.append(
                    run(
                        [executable, *mode, "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", main_name],
                        project,
                        timeout,
                    )
                )
        elif engine == "tectonic":
            executable = find_tectonic()
            if executable:
                commands.append(
                    run(
                        [executable, "--keep-logs", "--reruns", "2", main_name],
                        project,
                        timeout,
                    )
                )
        else:
            executable = shutil.which(engine)
            if executable:
                common = [executable, "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", main_name]
                commands.append(run(common, project, timeout))
                main_path = project / main_name
                aux = project / f"{main_path.stem}.aux"
                if commands[-1]["exit_code"] == 0 and aux.exists():
                    aux_text = aux.read_text(encoding="utf-8", errors="replace")
                    if "\\bibdata" in aux_text and shutil.which("bibtex"):
                        commands.append(run(["bibtex", main_path.stem], project, timeout))
                    if "\\abx@aux@" in aux_text and shutil.which("biber"):
                        commands.append(run(["biber", main_path.stem], project, timeout))
                for _ in range(2):
                    if commands[-1]["exit_code"] != 0:
                        break
                    commands.append(run(common, project, timeout))
        pdf = project / f"{Path(main_name).stem}.pdf"
        log_path = project / f"{Path(main_name).stem}.log"
        return {
            "status": "success" if pdf.exists() and commands and all(command["exit_code"] == 0 for command in commands) else "failed",
            "pdf_sha256": file_sha256(pdf),
            "text_sha256": text_sha256(extract_pdf_text(pdf)) if pdf.exists() else None,
            "commands": commands,
            "diagnostics": log_diagnostics(log_path),
            "clean_output_dir": "temporary_directory_removed_after_check",
        }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True)
    parser.add_argument("--main", default="main.tex")
    parser.add_argument("--out-record", default="/app/output/latex-build.json")
    parser.add_argument(
        "--engine",
        choices=["auto", "latexmk", "latexmk-xelatex", "pdflatex", "xelatex", "lualatex", "tectonic"],
        default="auto",
    )
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument(
        "--artifact-dir",
        help="Optional directory for the final PDF and real first-page preview.",
    )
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
    if not os.environ.get("SOURCE_DATE_EPOCH"):
        os.environ["SOURCE_DATE_EPOCH"] = str(int(main_tex.stat().st_mtime))

    commands: list[dict] = []
    engine = args.engine
    latexmk = shutil.which("latexmk")
    pdflatex = shutil.which("pdflatex")
    xelatex = shutil.which("xelatex")
    lualatex = shutil.which("lualatex")
    tectonic = find_tectonic()
    compiler_probes = {
        name: {
            "path": path,
            "available": bool(path),
            "version": tool_version(name) if path else None,
        }
        for name, path in {
            "latexmk": latexmk,
            "pdflatex": pdflatex,
            "xelatex": xelatex,
            "lualatex": lualatex,
            "tectonic": tectonic,
        }.items()
    }
    if engine == "auto":
        if source_needs_cjk(main_tex) and latexmk and xelatex:
            engine = "latexmk-xelatex"
        elif latexmk:
            engine = "latexmk"
        elif xelatex:
            engine = "xelatex"
        elif lualatex:
            engine = "lualatex"
        elif pdflatex:
            engine = "pdflatex"
        elif tectonic:
            engine = "tectonic"
        else:
            engine = ""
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
    elif engine == "tectonic" and not tectonic:
        engine = ""
    if not engine:
        record = {
            "status": "failed",
            "reason": "no supported LaTeX compiler found",
            "first_error": None,
            "warnings": ["no_supported_latex_compiler"],
            "compiler_probes": compiler_probes,
            "attempted_engines": list(compiler_probes),
            "recommended_next_action": "Run in a runtime with TeX Live; compile with latexmk or xelatex and render page 1 to PNG.",
            "diagnostics": {
                "log_present": False,
                "undefined_citations": [],
                "undefined_references": [],
                "rerun_required": [],
                "overfull_boxes": [],
                "underfull_boxes": [],
                "missing_characters": [],
            },
            "pdf_checks": {
                "pages": None,
                "size_bytes": None,
                "font_rows": 0,
                "nonembedded_fonts": [],
                "undefined_reference_markers": None,
                "undefined_citation_markers": None,
                "tools": {},
                "text_tail": "",
            },
            "tools": {
                "latexmk": latexmk,
                "pdflatex": pdflatex,
                "xelatex": xelatex,
                "lualatex": lualatex,
                "tectonic": tectonic,
                "latexmk_version": tool_version("latexmk"),
                "pdflatex_version": tool_version("pdflatex"),
                "xelatex_version": tool_version("xelatex"),
                "lualatex_version": tool_version("lualatex"),
                "tectonic_version": tool_version(tectonic) if tectonic else None,
            },
            "compiler_probes": compiler_probes,
            "commands": [],
            "pdf_sha256": None,
            "clean_rebuild": {
                "status": "skipped",
                "reason": "no supported LaTeX compiler found",
                "primary_pdf_sha256": None,
                "pdf_sha256": None,
                "hash_matches": False,
            },
            "environment": {
                "PATH": os.environ.get("PATH", ""),
                "SOURCE_DATE_EPOCH": os.environ.get("SOURCE_DATE_EPOCH"),
                "TEXMFHOME": os.environ.get("TEXMFHOME"),
            },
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
    elif engine == "tectonic":
        commands.append(
            run(
                [tectonic, "--keep-logs", "--reruns", "2", args.main],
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

    preview_dir = source / "preview"
    rendered_previews, rendered_page_count = render_previews(pdf_path, preview_dir) if pdf_path.exists() else ([], None)
    rendered_preview = rendered_previews[0] if rendered_previews else None

    compiled = (
        pdf_path.exists()
        and bool(commands)
        and all(command["exit_code"] == 0 for command in commands)
    )
    diagnostics = log_diagnostics(log_path)
    checks = pdf_checks(pdf_path) if pdf_path.exists() else {
        "pages": None,
        "size_bytes": None,
        "font_rows": 0,
        "nonembedded_fonts": [],
        "undefined_reference_markers": None,
        "undefined_citation_markers": None,
        "tools": {},
        "text_tail": "",
    }
    if checks.get("pages") is None and rendered_page_count is not None:
        checks["pages"] = rendered_page_count
    clean_rebuild = (
        run_clean_rebuild(source, args.main, engine, max(60, min(args.timeout, 180)))
        if compiled and engine
        else {"status": "skipped", "reason": "first build did not produce a current PDF"}
    )
    primary_pdf_sha256 = file_sha256(pdf_path) if pdf_path.exists() else None
    primary_text_sha256 = text_sha256(extract_pdf_text(pdf_path)) if pdf_path.exists() else None
    clean_pdf_sha256 = clean_rebuild.get("pdf_sha256")
    clean_hash_matches = bool(primary_pdf_sha256 and clean_pdf_sha256 and primary_pdf_sha256 == clean_pdf_sha256)
    clean_text_hash_matches = bool(primary_text_sha256 and primary_text_sha256 == clean_rebuild.get("text_sha256"))

    warnings: list[str] = []
    if clean_rebuild.get("status") == "failed":
        warnings.append("clean_rebuild_failed")
    elif clean_rebuild.get("status") == "success" and not clean_hash_matches:
        warnings.append("clean_rebuild_hash_mismatch")
    if pdf_path.exists() and not rendered_preview:
        warnings.append("real_preview_unavailable")
    if diagnostics["undefined_citations"]:
        warnings.append("undefined_citations")
    if diagnostics["undefined_references"]:
        warnings.append("undefined_references")
    if diagnostics["rerun_required"]:
        warnings.append("rerun_required")
    if diagnostics["overfull_boxes"]:
        warnings.append("overfull_boxes")
    if diagnostics["missing_characters"]:
        warnings.append("missing_characters")
    if checks["nonembedded_fonts"]:
        warnings.append("nonembedded_fonts")
    if checks["undefined_reference_markers"]:
        warnings.append("undefined_reference_markers_in_pdf_text")
    if checks["undefined_citation_markers"]:
        warnings.append("undefined_citation_markers_in_pdf_text")
    unresolved = bool(
        diagnostics["undefined_citations"]
        or diagnostics["undefined_references"]
        or checks["undefined_reference_markers"]
        or checks["undefined_citation_markers"]
    )

    artifact_pdf = None
    artifact_preview = None
    artifact_previews: list[str] = []
    if args.artifact_dir and pdf_path.exists():
        artifact_root = Path(args.artifact_dir).resolve()
        artifact_root.mkdir(parents=True, exist_ok=True)
        artifact_pdf_path = artifact_root / "main.pdf"
        shutil.copy2(pdf_path, artifact_pdf_path)
        artifact_pdf = str(artifact_pdf_path)
        for preview_path in rendered_previews:
            artifact_preview_path = artifact_root / "preview" / Path(preview_path).name
            artifact_preview_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(preview_path, artifact_preview_path)
            artifact_previews.append(str(artifact_preview_path))
        if artifact_previews:
            artifact_preview = artifact_previews[0]
        log_candidate = source / f"{main_tex.stem}.log"
        if log_candidate.exists():
            shutil.copy2(log_candidate, artifact_root / "latex-build.log")

    record = {
        "status": (
            "success"
            if compiled and not unresolved
            else ("partial" if compiled else "failed")
        ),
        "engine": engine,
        "source_dir": str(source),
        "main_tex": str(main_tex),
        "pdf": str(pdf_path) if pdf_path.exists() else None,
        "preview": rendered_preview,
        "preview_files": rendered_previews,
        "artifact_pdf": artifact_pdf,
        "artifact_preview": artifact_preview,
        "artifact_preview_files": artifact_previews,
        "build_log": str(Path(args.artifact_dir).resolve() / "latex-build.log") if args.artifact_dir and (source / f"{main_tex.stem}.log").exists() else None,
        "first_error": first_error or None,
        "warnings": warnings,
        "diagnostics": diagnostics,
        "pdf_checks": checks,
        "tools": {
            "latexmk": latexmk,
            "pdflatex": pdflatex,
            "xelatex": xelatex,
            "lualatex": lualatex,
            "tectonic": tectonic,
            "bibtex": shutil.which("bibtex"),
            "biber": shutil.which("biber"),
            "latexmk_version": tool_version("latexmk"),
            "pdflatex_version": tool_version("pdflatex"),
            "xelatex_version": tool_version("xelatex"),
            "lualatex_version": tool_version("lualatex"),
            "tectonic_version": tool_version(tectonic) if tectonic else None,
        },
        "commands": commands,
        "pdf_sha256": primary_pdf_sha256,
        "text_sha256": primary_text_sha256,
        "clean_rebuild": {
            **clean_rebuild,
            "primary_pdf_sha256": primary_pdf_sha256,
            "hash_matches": clean_hash_matches,
            "text_hash_matches": clean_text_hash_matches,
        },
        "compiler_probes": compiler_probes,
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
    print(
        json.dumps(
            {
                key: record[key]
                for key in (
                    "status",
                    "engine",
                    "pdf",
                    "preview",
                    "artifact_pdf",
                    "artifact_preview",
                    "first_error",
                    "warnings",
                )
            },
            ensure_ascii=False,
        )
    )
    return 0 if record["status"] != "failed" or not args.fail_on_error else 1


if __name__ == "__main__":
    raise SystemExit(main())
