#!/usr/bin/env python3
"""
Unified Stage-1 Deterministic Pre-Flight Runner for arXiv Auditor v4.0.

Accepts a manuscript directory, a `.tex` file, or a `.tar` / `.tar.gz` / `.zip` bundle,
and executes all deterministic mechanical, typographic, bibliography, TikZ coordinate,
author-script static hygiene, packaging, and Lean 4 portability/axiom checks
non-destructively before LLM mathematical review begins.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from lean_audit import audit_lean_file  # noqa: E402
from tex_structural_audit import (  # noqa: E402
    audit_tex_manuscript,
    resolve_associated_lean_file,
)


ARXIV_FILENAME_RE = re.compile(r"^[a-zA-Z0-9_.-]+$")


def find_venv_bin(tool_name: str) -> str | None:
    venv_cand = REPO_ROOT / ".venv" / "bin" / tool_name
    if venv_cand.exists():
        return str(venv_cand)
    return shutil.which(tool_name)


def auto_detect_main_tex(paper_dir: Path, explicit_main: str | None = None) -> Path:
    if explicit_main:
        cand = Path(explicit_main)
        res = cand if cand.is_absolute() else (paper_dir / cand)
        if not res.exists():
            raise FileNotFoundError(f"Explicit --main-tex not found: {res}")
        return res.resolve()

    tex_files = sorted(
        p for p in paper_dir.glob("*.tex")
        if not p.name.endswith("_check2.tex")
    )
    if not tex_files:
        # Search 1 level deep in case archive extracted a wrapper folder
        sub_tex = sorted(paper_dir.glob("*/*.tex"))
        if sub_tex:
            return sub_tex[0].resolve()
        raise FileNotFoundError(f"No .tex files found in {paper_dir}")

    if (paper_dir / "main.tex").exists():
        return (paper_dir / "main.tex").resolve()

    with_docclass = [
        p for p in tex_files
        if "\\documentclass" in p.read_text(errors="replace")
    ]
    return (with_docclass[0] if with_docclass else tex_files[0]).resolve()


def run_paper_preflight(paper_dir: Path, main_tex: Path, offline: bool = False) -> dict[str, Any]:
    bin_path = find_venv_bin("paper-preflight")
    if not bin_path:
        return {"ran": False, "reason": "paper-preflight binary not found"}

    cmd = [
        bin_path,
        "check",
        str(paper_dir),
        "--main",
        str(main_tex),
        "--format",
        "json",
        "--details",
        "--fail-on",
        "never",
    ]
    if offline:
        cmd.append("--offline")

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        if not offline:
            cmd.append("--offline")
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        else:
            return {"ran": False, "reason": "paper-preflight timed out"}

    stdout = proc.stdout.strip()
    parsed: Any = None
    if stdout:
        try:
            parsed = json.loads(stdout)
        except json.JSONDecodeError:
            parsed = {"raw_stdout": stdout[:4000]}

    findings_out: list[dict[str, Any]] = []
    if isinstance(parsed, dict):
        raw_items = parsed.get("findings") or parsed.get("issues") or parsed.get("results") or []
        if isinstance(raw_items, list):
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                sev_raw = str(item.get("severity", "info")).lower()
                if sev_raw in {"error", "critical"}:
                    sev = "MAJOR"
                elif sev_raw == "warning":
                    sev = "MINOR"
                else:
                    sev = "WARNINGS"
                findings_out.append(
                    {
                        "severity": sev,
                        "category": f"bibliography:{item.get('rule', item.get('code', 'ref'))}",
                        "location": str(item.get("key") or item.get("location") or main_tex.name),
                        "message": str(item.get("message") or item.get("summary") or item),
                        "fix": str(item.get("fix") or item.get("suggestion") or "Verify bibliographic metadata against publisher DOI / arXiv record."),
                    }
                )

    return {
        "ran": True,
        "exit_code": proc.returncode,
        "offline": offline,
        "findings_count": len(findings_out),
        "findings": findings_out,
        "raw": parsed,
    }


def run_packaging_dry_run(
    paper_dir: Path, main_tex: Path, lean_file: Path | None
) -> dict[str, Any]:
    """Run arxiv_latex_cleaner + filename/ancillary packaging checks in an isolated temp dir."""
    findings: list[dict[str, Any]] = []
    cleaner_bin = find_venv_bin("arxiv_latex_cleaner")
    arXivIt_script = REPO_ROOT / "vendor" / "arXivIt" / "arXivIt.py"
    python_bin = find_venv_bin("python3") or sys.executable

    cleaner_ran = False
    cleaner_exit = None
    arxivit_ran = False
    arxivit_exit = None
    bundle_bytes = 0

    with tempfile.TemporaryDirectory(prefix="arxiv_pkg_dryrun_") as tmp:
        stage_dir = Path(tmp) / "manuscript"
        stage_dir.mkdir(parents=True, exist_ok=True)

        # Stage relevant manuscript files without touching user's directory
        stem = main_tex.stem
        shutil.copy2(main_tex, stage_dir / main_tex.name)
        bbl_cand = paper_dir / f"{stem}.bbl"
        if bbl_cand.exists():
            shutil.copy2(bbl_cand, stage_dir / bbl_cand.name)

        # Copy figure subdirectories / image files referenced in main_tex
        tex_src = main_tex.read_text(errors="replace")
        for item in paper_dir.iterdir():
            if item.name.startswith(".") or item.name.startswith("archive_"):
                continue
            if item.name in {main_tex.name, f"{stem}.bbl"}:
                continue
            if item.is_file() and item.suffix.lower() in {".png", ".jpg", ".jpeg", ".eps", ".sty", ".cls"}:
                if item.stem in tex_src or item.name in tex_src:
                    shutil.copy2(item, stage_dir / item.name)
            elif item.is_dir() and item.name in {"figures", "figs", "img", "anc"}:
                shutil.copytree(item, stage_dir / item.name)

        # Check anc/ structure if ancillary Lean or Python files exist
        anc_dir = stage_dir / "anc"
        if lean_file and lean_file.exists() and not (anc_dir / lean_file.name).exists():
            anc_dir.mkdir(exist_ok=True)
            shutil.copy2(lean_file, anc_dir / lean_file.name)
            tc = lean_file.parent / "lean-toolchain"
            if tc.exists():
                shutil.copy2(tc, anc_dir / "lean-toolchain")

        # Validate arXiv filename regex on staged files
        for root, _, files in os.walk(stage_dir):
            for fname in files:
                if not ARXIV_FILENAME_RE.match(fname):
                    findings.append(
                        {
                            "severity": "MAJOR",
                            "category": "arxiv_packaging",
                            "location": fname,
                            "message": f"Filename `{fname}` violates arXiv's strict `[a-zA-Z0-9_.-]+` naming rule.",
                            "fix": "Rename file using only ASCII alphanumerics, underscores, dots, and hyphens.",
                        }
                    )

        if cleaner_bin:
            c_proc = subprocess.run(
                [cleaner_bin, str(stage_dir)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            cleaner_ran = True
            cleaner_exit = c_proc.returncode
            cleaned_dir = Path(f"{stage_dir}_arXiv")
            if c_proc.returncode == 0 and cleaned_dir.exists():
                # Test arXivIt on a normalized copy with main.tex / main.bbl
                norm_dir = Path(tmp) / "norm_arxiv"
                shutil.copytree(cleaned_dir, norm_dir)
                # Ensure .bbl is present in norm_dir (arxiv_latex_cleaner keeps .bbl, copy if stripped)
                if bbl_cand.exists() and not (norm_dir / bbl_cand.name).exists():
                    shutil.copy2(bbl_cand, norm_dir / bbl_cand.name)
                if (norm_dir / main_tex.name).exists() and main_tex.name != "main.tex":
                    (norm_dir / main_tex.name).rename(norm_dir / "main.tex")
                if (norm_dir / f"{stem}.bbl").exists() and stem != "main":
                    (norm_dir / f"{stem}.bbl").rename(norm_dir / "main.bbl")
                if (norm_dir / "main.tex").exists() and stem != "main":
                    mt = (norm_dir / "main.tex").read_text(errors="replace")
                    mt = mt.replace(f"{stem}.bbl", "main.bbl").replace(f"\\bibliography{{{stem}}}", "\\bibliography{main}")
                    (norm_dir / "main.tex").write_text(mt)
                # Move anc/ aside during arXivIt (which only knows TeX + figures) and include in final tar size
                anc_tmp = Path(tmp) / "anc_hold"
                if (norm_dir / "anc").exists():
                    shutil.move(str(norm_dir / "anc"), str(anc_tmp))
                if arXivIt_script.exists() and (norm_dir / "main.tex").exists():
                    a_proc = subprocess.run(
                        [python_bin, str(arXivIt_script), str(norm_dir)],
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
                    arxivit_ran = True
                    arxivit_exit = a_proc.returncode
                    out_tar = Path(f"{norm_dir}_arxiv.tar.gz")
                    if out_tar.exists():
                        bundle_bytes = out_tar.stat().st_size
                        if anc_tmp.exists():
                            bundle_bytes += sum(f.stat().st_size for f in anc_tmp.rglob("*") if f.is_file())
                        if bundle_bytes > 50 * 1024 * 1024:
                            findings.append(
                                {
                                    "severity": "CRITICAL",
                                    "category": "arxiv_packaging",
                                    "location": out_tar.name,
                                    "message": f"Packaged `.tar.gz` exceeds arXiv's 50 MB limit ({bundle_bytes / (1024*1024):.1f} MB).",
                                    "fix": "Downsample figures (`arxiv_latex_cleaner --resize_images`) and exclude build artifacts.",
                                }
                            )

    return {
        "arxiv_latex_cleaner_ran": cleaner_ran,
        "arxiv_latex_cleaner_exit": cleaner_exit,
        "arxivit_ran": arxivit_ran,
        "arxivit_exit": arxivit_exit,
        "packaged_tar_gz_bytes": bundle_bytes,
        "findings": findings,
    }


def render_markdown_summary(report: dict[str, Any]) -> str:
    counts = report["total_severity_counts"]
    tex_rep = report["tex_audit"]
    lean_rep = report.get("lean_audit")
    bib_rep = report.get("bibliography_preflight", {})
    pkg_rep = report.get("packaging_dry_run", {})

    lines = [
        f"# Stage 1 Deterministic Pre-Flight Summary: `{Path(tex_rep['main_tex']).name}`",
        "",
        f"- **Detected Title**: {tex_rep.get('title') or '(empty)'}",
        f"- **Compiled Standalone (No `.bib`)**: `{tex_rep.get('standalone_compile', {}).get('exit_code') == 0}` "
        f"(compiler: `{tex_rep.get('standalone_compile', {}).get('compiler')}`, "
        f"pages: `{tex_rep.get('standalone_compile', {}).get('pdf_inspection', {}).get('pages')}`)",
        f"- **Abstract Metrics**: `{tex_rep.get('abstract_metrics', {}).get('char_count', 0)}` chars / "
        f"`{tex_rep.get('abstract_metrics', {}).get('word_count', 0)}` words "
        f"(math delimiters: `{tex_rep.get('abstract_metrics', {}).get('has_math_delimiters')}`)",
        f"- **Environment Counts**: `{tex_rep.get('environment_counts')}` | **Numbered Equations**: `{tex_rep.get('numbered_equations_count', 0)}`",
        f"- **TikZ Plot Coordinates Extracted**: `{tex_rep.get('tikz_plots_summary', {}).get('num_curves', 0)}` curves / `{tex_rep.get('tikz_plots_summary', {}).get('total_points', 0)}` plotted points",
        f"- **Inline Formula Density**: `{tex_rep.get('standalone_compile', {}).get('inline_formulas_per_page', 'N/A')}` formulas/page "
        f"(max proof paragraph: `{tex_rep.get('max_proof_paragraph', {}).get('chars', 0)}` chars at line `{tex_rep.get('max_proof_paragraph', {}).get('line')}`; "
        f"max theorem block: `{tex_rep.get('max_theorem_block', {}).get('lines', 0)}` lines / `{tex_rep.get('max_theorem_block', {}).get('inline_formulas', 0)}` inline formulas)",
        f"- **Packaged Dry-Run Size**: `{pkg_rep.get('packaged_tar_gz_bytes', 0)}` bytes",
    ]
    if lean_rep:
        ci = lean_rep.get("compile_info", {})
        lines.append(
            f"- **Ancillary Lean 4 (`{Path(lean_rep['lean_file']).name}`)**: "
            f"exit `{ci.get('exit_code')}`, `{ci.get('public_theorem_count')}` public theorems "
            f"(`{ci.get('axiom_free_count')}` axiom-free, `{ci.get('standard_axioms_only_count')}` std-axioms, "
            f"toolchain file: `{lean_rep.get('has_toolchain_file')}`)"
        )

    bundled_docs = tex_rep.get("bundled_companion_docs") or []
    if bundled_docs:
        lines.append(f"- **Bundled Companion Markdown Docs**: `{bundled_docs}`")

    author_scripts = tex_rep.get("author_scripts_do_not_trust") or []
    if author_scripts:
        lines.extend(
            [
                "",
                "> [!CAUTION]",
                f"> **Cold-Room Isolation Directive**: Author verification script(s) detected (`{author_scripts}`). "
                "Downstream Stage 2 Specialists 1–3 **MUST NOT** treat author scripts as ground truth; "
                "write independent scratch scripts directly from the `.tex` definitions and equations. "
                "Specialist 4 audits author scripts separately in isolation.",
            ]
        )
        for s_rep in tex_rep.get("author_script_static_scan") or []:
            lines.append(
                f"  - Static scan `{s_rep['script']}`: {s_rep['lines']} lines, {s_rep['assert_count']} asserts, "
                f"{len(s_rep['hardcoded_magic_asserts'])} hard-coded float assert(s), "
                f"negative-parameter test detected: `{s_rep['mentions_negative_param_test']}`."
            )

    lines.extend(
        [
            "",
            "## Aggregated Deterministic Severity Counts",
            "",
            f"- **CRITICAL**: `{counts['CRITICAL']}`",
            f"- **MAJOR**: `{counts['MAJOR']}`",
            f"- **MINOR**: `{counts['MINOR']}`",
            f"- **WARNINGS**: `{counts['WARNINGS']}`",
            "",
            "## Deterministic Findings",
            "",
        ]
    )

    all_findings = report["all_findings"]
    if not all_findings:
        lines.append("_No deterministic findings detected._")
    else:
        for f in all_findings:
            lines.append(
                f"- **[{f['severity']}]** (`{f['category']}`) `{f['location']}`: {f['message']}  \n"
                f"  *Fix*: {f['fix']}"
            )
    lines.append("")
    return "\n".join(lines)


def run_preflight(
    target: Path,
    main_tex_arg: str | None = None,
    lean_file_arg: str | None = None,
    offline_bib: bool = False,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    temp_extract_ctx = None
    try:
        resolved = target.resolve()
        if resolved.is_file() and (
            resolved.name.endswith((".tar", ".tar.gz", ".tgz", ".zip"))
        ):
            temp_extract_ctx = tempfile.TemporaryDirectory(prefix="arxiv_bundle_unpack_")
            unpack_root = Path(temp_extract_ctx.name)
            if resolved.name.endswith(".zip"):
                with zipfile.ZipFile(resolved, "r") as zf:
                    zf.extractall(unpack_root)
            else:
                with tarfile.open(resolved, "r:*") as tf:
                    if sys.version_info >= (3, 12):
                        tf.extractall(unpack_root, filter="data")
                    else:
                        tf.extractall(unpack_root)
            # If archive extracted a single top-level directory, step into it
            entries = [p for p in unpack_root.iterdir() if not p.name.startswith(".")]
            paper_dir = entries[0] if len(entries) == 1 and entries[0].is_dir() else unpack_root
            main_tex = auto_detect_main_tex(paper_dir, main_tex_arg)
            paper_dir = main_tex.parent
        elif resolved.is_file() and resolved.suffix == ".tex":
            paper_dir = resolved.parent
            main_tex = resolved
        else:
            paper_dir = resolved
            main_tex = auto_detect_main_tex(paper_dir, main_tex_arg)
            paper_dir = main_tex.parent

        lean_file = resolve_associated_lean_file(paper_dir, main_tex, lean_file_arg)
        companion_md = paper_dir / f"{main_tex.stem}.md"

        tex_report = audit_tex_manuscript(
            paper_dir=paper_dir,
            main_tex=main_tex,
            companion_md=companion_md if companion_md.exists() else None,
            lean_file=lean_file,
            run_compile=True,
        )

        lean_report = None
        if lean_file and lean_file.exists():
            lean_report = audit_lean_file(
                lean_path=lean_file,
                paper_dir=paper_dir,
                main_tex=main_tex,
            )

        bib_report = run_paper_preflight(paper_dir, main_tex, offline=offline_bib)
        pkg_report = run_packaging_dry_run(paper_dir, main_tex, lean_file)

        all_findings: list[dict[str, Any]] = []
        all_findings.extend(tex_report.get("findings", []))
        if lean_report:
            all_findings.extend(lean_report.get("findings", []))
        all_findings.extend(bib_report.get("findings", []))
        all_findings.extend(pkg_report.get("findings", []))

        sev_order = {"CRITICAL": 0, "MAJOR": 1, "MINOR": 2, "WARNINGS": 3}
        all_findings.sort(key=lambda x: sev_order.get(x["severity"], 9))

        total_counts = {
            s: sum(1 for f in all_findings if f["severity"] == s)
            for s in ("CRITICAL", "MAJOR", "MINOR", "WARNINGS")
        }

        combined = {
            "target": str(target.resolve()),
            "paper_dir": str(paper_dir),
            "total_severity_counts": total_counts,
            "tex_audit": tex_report,
            "lean_audit": lean_report,
            "bibliography_preflight": {
                "ran": bib_report.get("ran"),
                "exit_code": bib_report.get("exit_code"),
                "offline": bib_report.get("offline"),
                "findings_count": bib_report.get("findings_count", 0),
            },
            "packaging_dry_run": pkg_report,
            "all_findings": all_findings,
        }

        if out_dir:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "preflight_report.json").write_text(json.dumps(combined, indent=2))
            (out_dir / "preflight_summary.md").write_text(render_markdown_summary(combined))

        return combined
    finally:
        if temp_extract_ctx is not None:
            temp_extract_ctx.cleanup()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Stage-1 deterministic arXiv pre-flight checks.")
    parser.add_argument("target", type=Path, help="Manuscript directory, .tex file, or .tar/.tar.gz/.zip bundle.")
    parser.add_argument("--main-tex", type=str, default=None, help="Explicit main .tex filename.")
    parser.add_argument("--lean-file", type=str, default=None, help="Explicit ancillary .lean filename.")
    parser.add_argument("--offline-bib", action="store_true", help="Run paper-preflight in offline cache mode.")
    parser.add_argument("--out-dir", type=Path, default=None, help="Directory to write preflight_report.json & preflight_summary.md.")
    args = parser.parse_args()

    report = run_preflight(
        target=args.target,
        main_tex_arg=args.main_tex,
        lean_file_arg=args.lean_file,
        offline_bib=args.offline_bib,
        out_dir=args.out_dir,
    )
    print(render_markdown_summary(report))


if __name__ == "__main__":
    main()
