#!/usr/bin/env python3
"""
Deterministic LaTeX, PDF Metadata, Rendered-Text, Density, TikZ & Cross-File Auditor (v4.0).

Executes Stage 1 mechanical, structural, typographic, metadata, readability-density,
TikZ coordinate extraction, author-script static hygiene, equation-count parity,
dead-weight, and standalone no-.bib compilation checks on an arXiv manuscript directory.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def strip_tex_comments(text: str) -> str:
    """Strip unescaped % comments line-by-line while preserving line numbers."""
    out_lines = []
    for line in text.splitlines():
        # Match first % not preceded by odd number of backslashes
        m = re.search(r"(?<!\\)(?:\\\\)*%", line)
        if m:
            # Keep everything up to the % (including any even backslashes before %)
            idx = line.find("%", m.start())
            out_lines.append(line[:idx])
        else:
            out_lines.append(line)
    return "\n".join(out_lines)


def clean_tex_markup(s: str) -> str:
    """Normalize simple LaTeX title/header markup to plain whitespace-collapsed text."""
    s = re.sub(r"\\\\(?:\s*\[[^\]]*\])?", " ", s)
    # Iteratively unwrap nested formatting commands like \textbf{... \large ...}
    for _ in range(3):
        s = re.sub(r"\\[a-zA-Z]+\*?\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\[a-zA-Z]+\*?", " ", s)
    s = s.replace("{", "").replace("}", "").replace("~", " ")
    s = s.replace("---", "—").replace("--", "–")
    return re.sub(r"\s+", " ", s).strip()


def find_line_number(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def extract_braced_arg(text: str, cmd_end_idx: int) -> str | None:
    """Extract balanced {...} starting at or right after cmd_end_idx."""
    i = cmd_end_idx
    while i < len(text) and text[i].isspace():
        i += 1
    if i >= len(text) or text[i] != "{":
        return None
    depth = 0
    start = i + 1
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            i += 2
            continue
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i]
        i += 1
    return None


def count_numbered_equations(body: str) -> int:
    """Estimate exact count of numbered equations in LaTeX body."""
    count = len(re.findall(r"\\begin\{equation\}", body))
    for env in ("align", "gather", "eqnarray", "flalign", "alignat"):
        for m in re.finditer(rf"\\begin\{{{env}\}}(.*?)\\end\{{{env}\}}", body, re.DOTALL):
            # Split lines by \\ (outside nested \begin{...}...\end{...})
            inner = m.group(1)
            rows = re.split(r"\\\\(?:\s*\[[^\]]*\])?", inner)
            for r in rows:
                r_s = r.strip()
                if not r_s:
                    continue
                if re.search(r"\\(?:nonumber|notag)\b", r_s):
                    continue
                count += 1
    return count


def extract_tikz_plot_coordinates(clean_tex: str) -> list[dict[str, Any]]:
    """Extract TikZ `plot coordinates { (x, y) ... }` datasets for Specialist 1 numerical audit."""
    plots: list[dict[str, Any]] = []
    for m in re.finditer(r"plot\s+coordinates\s*\{(.*?)\}", clean_tex, re.DOTALL):
        ln = find_line_number(clean_tex, m.start())
        pts = [
            (float(pm.group(1)), float(pm.group(2)))
            for pm in re.finditer(r"\(\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*\)", m.group(1))
        ]
        if pts:
            plots.append({"line": ln, "num_points": len(pts), "points": pts})
    return plots


def inspect_author_scripts(paper_dir: Path, author_scripts: list[str]) -> list[dict[str, Any]]:
    """Static hygiene scan of author verification scripts (never trusts or executes them in Stage 1)."""
    reports: list[dict[str, Any]] = []
    for rel in author_scripts:
        p = paper_dir / rel
        if not p.exists():
            continue
        src = p.read_text(errors="replace")
        lines = src.splitlines()
        assert_lines = [
            (i + 1, ln.strip())
            for i, ln in enumerate(lines)
            if re.match(r"^\s*assert\b", ln)
        ]
        # Detect suspiciously hard-coded multi-digit scientific/float targets inside assertions
        hardcoded_magic = [
            {"line": ln_no, "code": code}
            for ln_no, code in assert_lines
            if re.search(r"[-+]?\d+\.\d{4,}(?:e[-+]?\d+)?", code)
            and not re.search(r"1e-|10\*\*-|tol|eps", code.split("-")[0] if "-" in code else "")
        ]
        has_negative_param_test = bool(
            re.search(r"-\s*Z_max|zeta\s*=\s*-|z_neg|-\s*0\.5|neg\s*annulus", src, re.IGNORECASE)
        )
        fn_names = re.findall(r"^\s*def\s+([A-Za-z0-9_]+)\s*\(", src, re.MULTILINE)
        reports.append(
            {
                "script": rel,
                "lines": len(lines),
                "functions": fn_names,
                "assert_count": len(assert_lines),
                "hardcoded_magic_asserts": hardcoded_magic[:15],
                "mentions_negative_param_test": has_negative_param_test,
            }
        )
    return reports


def parse_bib_keys(bib_text: str) -> list[str]:
    return [
        m.group(2).strip()
        for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", bib_text)
        if m.group(1).lower() not in {"comment", "preamble", "string"}
    ]


def parse_bbl_keys(bbl_text: str) -> list[str]:
    keys = []
    for m in re.finditer(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", bbl_text):
        keys.append(m.group(1).strip())
    return keys


def parse_tex_log(log_text: str) -> dict[str, Any]:
    overfull_hbox = []
    underfull_hbox = []
    vbox_issues = []
    undef_refs = []
    undef_cites = []
    mult_labels = []
    pkg_warnings = []

    for line in log_text.splitlines():
        if "Overfull \\hbox" in line:
            m_pt = re.search(r"\(([0-9.]+)pt too wide\)", line)
            pts = float(m_pt.group(1)) if m_pt else None
            overfull_hbox.append({"line": line.strip(), "pt": pts})
        elif "Underfull \\hbox" in line:
            underfull_hbox.append(line.strip())
        elif "Overfull \\vbox" in line or "Underfull \\vbox" in line:
            vbox_issues.append(line.strip())
        elif "LaTeX Warning: Reference" in line and "undefined" in line:
            undef_refs.append(line.strip())
        elif "LaTeX Warning: Citation" in line and "undefined" in line:
            undef_cites.append(line.strip())
        elif "multiply defined" in line.lower() and "label" in line.lower():
            mult_labels.append(line.strip())
        elif "Warning:" in line and any(
            k in line for k in ("Package hyperref Warning", "LaTeX Font Warning", "LaTeX Warning")
        ):
            pkg_warnings.append(line.strip())

    return {
        "overfull_hbox": overfull_hbox,
        "underfull_hbox": underfull_hbox,
        "vbox_issues": vbox_issues,
        "undefined_references": undef_refs,
        "undefined_citations": undef_cites,
        "multiply_defined_labels": mult_labels,
        "package_or_font_warnings": pkg_warnings,
    }


def run_pdf_inspections(pdf_path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "exists": pdf_path.exists(),
        "pages": None,
        "title": "",
        "author": "",
        "rendered_theorems": [],
    }
    if not pdf_path.exists():
        return info

    if shutil.which("pdfinfo"):
        res = subprocess.run(["pdfinfo", str(pdf_path)], capture_output=True, text=True)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    k_clean = k.strip().lower()
                    if k_clean == "pages":
                        try:
                            info["pages"] = int(v.strip())
                        except ValueError:
                            pass
                    elif k_clean == "title":
                        info["title"] = v.strip()
                    elif k_clean == "author":
                        info["author"] = v.strip()

    if shutil.which("pdftotext"):
        res = subprocess.run(["pdftotext", str(pdf_path), "-"], capture_output=True, text=True)
        if res.returncode == 0:
            txt = res.stdout
            # Extract rendered Theorem / Lemma / Proposition / Hypothesis headers at line starts
            rendered = []
            for m in re.finditer(
                r"(?m)^\s*(Theorem|Lemma|Proposition|Corollary|Hypothesis|Definition)\s+([0-9]+(?:\.[0-9]+)*)",
                txt,
            ):
                rendered.append(f"{m.group(1)} {m.group(2)}")
            info["rendered_theorems"] = rendered
    return info


def run_standalone_bbl_compile(
    paper_dir: Path, main_tex_name: str, bbl_path: Path | None
) -> dict[str, Any]:
    """Test standalone compilation in an isolated temp dir with NO .bib file (simulating arXiv)."""
    result: dict[str, Any] = {
        "tested": False,
        "compiler": None,
        "exit_code": None,
        "log_summary": {},
        "pdf_inspection": {},
        "stderr_tail": "",
    }
    tectonic_bin = shutil.which("tectonic") or "/home/sysadmin/.local/bin/tectonic"
    pdflatex_bin = shutil.which("pdflatex")
    if not os.path.exists(tectonic_bin) and not pdflatex_bin:
        return result

    with tempfile.TemporaryDirectory(prefix="arxiv_audit_standalone_") as tmp:
        tmp_dir = Path(tmp)
        # Copy .tex, .bbl, figures/ancillary files, EXCLUDING .bib
        for item in paper_dir.iterdir():
            if item.name.startswith(".") or item.suffix == ".bib" or item.name.startswith("archive_"):
                continue
            if item.suffix in {".tar", ".gz", ".pdf", ".log", ".aux", ".out"}:
                continue
            dest = tmp_dir / item.name
            if item.is_dir():
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)

        if bbl_path and bbl_path.exists():
            stem = Path(main_tex_name).stem
            shutil.copy2(bbl_path, tmp_dir / f"{stem}.bbl")

        result["tested"] = True
        stem = Path(main_tex_name).stem
        if pdflatex_bin:
            result["compiler"] = "pdflatex"
            for _ in range(2):
                proc = subprocess.run(
                    [pdflatex_bin, "-interaction=nonstopmode", "-halt-on-error", main_tex_name],
                    cwd=tmp_dir,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
            result["exit_code"] = proc.returncode
            result["stderr_tail"] = (proc.stderr or proc.stdout)[-1000:]
        else:
            result["compiler"] = "tectonic"
            proc = subprocess.run(
                [tectonic_bin, "-X", "compile", "--keep-logs", "--keep-intermediates", main_tex_name],
                cwd=tmp_dir,
                capture_output=True,
                text=True,
                timeout=120,
            )
            result["exit_code"] = proc.returncode
            result["stderr_tail"] = (proc.stderr or proc.stdout)[-1000:]

        log_file = tmp_dir / f"{stem}.log"
        if log_file.exists():
            result["log_summary"] = parse_tex_log(log_file.read_text(errors="replace"))
        pdf_file = tmp_dir / f"{stem}.pdf"
        if pdf_file.exists():
            result["pdf_inspection"] = run_pdf_inspections(pdf_file)

    return result


def audit_tex_manuscript(
    paper_dir: Path,
    main_tex: Path,
    companion_md: Path | None = None,
    lean_file: Path | None = None,
    run_compile: bool = True,
) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []

    def add_finding(severity: str, category: str, location: str, message: str, fix: str) -> None:
        findings.append(
            {
                "severity": severity,
                "category": category,
                "location": location,
                "message": message,
                "fix": fix,
            }
        )

    raw_tex = main_tex.read_text(errors="replace")
    clean_tex = strip_tex_comments(raw_tex)
    lines_clean = clean_tex.splitlines()

    # 1. Draft comments / todo macros
    for idx, raw_line in enumerate(raw_tex.splitlines(), 1):
        if re.search(r"(?<!\\)%.*\b(TODO|FIXME|XXX|HACK)\b", raw_line, re.IGNORECASE):
            add_finding(
                "MINOR",
                "source_hygiene",
                f"{main_tex.name}:{idx}",
                f"Draft author comment left in source: `{raw_line.strip()[:80]}`",
                "Strip draft comments (e.g. via `arxiv_latex_cleaner`) prior to upload.",
            )
    for m in re.finditer(r"\\(todo|authnote|fixme)\b", clean_tex):
        ln = find_line_number(clean_tex, m.start())
        add_finding(
            "MAJOR",
            "source_hygiene",
            f"{main_tex.name}:{ln}",
            f"Draft macro `\\{m.group(1)}` present in active TeX body.",
            "Resolve and remove all draft macros.",
        )

    # 2. Preamble, suppression hacks, package load order & font portability
    doc_start = clean_tex.find("\\begin{document}")
    preamble = clean_tex[:doc_start] if doc_start != -1 else clean_tex
    body = clean_tex[doc_start:] if doc_start != -1 else clean_tex

    for hack in (
        r"\\hbadness\s*=",
        r"\\vbadness\s*=",
        r"\\hfuzz\s*=",
        r"\\vfuzz\s*=",
        r"\\emergencystretch",
        r"\\sloppy\b",
        r"\\tolerance\s*=\s*10000",
    ):
        for m in re.finditer(hack, clean_tex):
            ln = find_line_number(clean_tex, m.start())
            add_finding(
                "MAJOR",
                "typography_suppression",
                f"{main_tex.name}:{ln}",
                f"Box-overflow suppression hack `{m.group(0)}` detected.",
                "Remove suppression parameters and fix overfull lines via `align`/`split`/`\\path`/`\\allowbreak`.",
            )

    pkg_positions: list[tuple[int, str]] = []
    for m in re.finditer(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}", preamble):
        ln = find_line_number(preamble, m.start())
        for pkg in m.group(1).split(","):
            pkg_positions.append((ln, pkg.strip()))

    pkg_names = [p for _, p in pkg_positions]
    if "hyperref" in pkg_names:
        href_line = max(ln for ln, p in pkg_positions if p == "hyperref")
        late_allowed = {"hyperref", "cleveref", "autonum", "bookmark"}
        loaded_after = [(ln, p) for ln, p in pkg_positions if ln > href_line and p not in late_allowed]
        if loaded_after:
            after_str = ", ".join(f"{p} (l.{ln})" for ln, p in loaded_after)
            add_finding(
                "MINOR",
                "preamble_order",
                f"{main_tex.name}:{href_line}",
                f"`hyperref` is loaded before non-exception packages: {after_str}.",
                "Load `xurl` and `hyperref` last in the preamble (followed only by `cleveref` if used).",
            )

    if "microtype" in pkg_names and not any(p in pkg_names for p in ("lmodern", "fontspec", "newtxtext", "mathptmx")):
        add_finding(
            "MINOR",
            "font_portability",
            f"{main_tex.name}:preamble",
            "`microtype` is loaded without `lmodern` (or `iftex` font fallback), which fails on TeX Live installations lacking `cm-super`.",
            "Load `\\usepackage{lmodern}` before `microtype` for cross-machine portability.",
        )

    if "amsfonts" in pkg_names and "amssymb" in pkg_names:
        add_finding(
            "MINOR",
            "preamble_hygiene",
            f"{main_tex.name}:preamble",
            "`amsfonts` is redundant when `amssymb` is already loaded.",
            "Remove redundant `amsfonts`.",
        )

    if "booktabs" in pkg_names and "\\begin{tabular}" not in body:
        add_finding(
            "MINOR",
            "preamble_hygiene",
            f"{main_tex.name}:preamble",
            "`booktabs` is loaded in preamble, but zero `tabular` environments appear in the document.",
            "Remove unused `booktabs` or typeset intended tables.",
        )

    # Check \hypersetup pdftitle / pdfauthor
    has_pdftitle = bool(re.search(r"pdftitle\s*=\s*\{[^}]+\}", preamble))
    has_pdfauthor = bool(re.search(r"pdfauthor\s*=\s*\{[^}]+\}", preamble))
    if "hyperref" in pkg_names and (not has_pdftitle or not has_pdfauthor):
        add_finding(
            "MINOR",
            "pdf_metadata",
            f"{main_tex.name}:preamble",
            f"`\\hypersetup` is missing non-empty `pdftitle` ({has_pdftitle}) or `pdfauthor` ({has_pdfauthor}), leaving PDF metadata fields blank.",
            "Set `pdftitle={...}` and `pdfauthor={...}` inside `\\hypersetup{...}`.",
        )

    # 3. Title, Author block & Filename hygiene
    tex_title_raw = ""
    m_title = re.search(r"\\title(?:\[[^\]]*\])?", clean_tex)
    if m_title:
        tex_title_raw = extract_braced_arg(clean_tex, m_title.end()) or ""
    tex_title_clean = clean_tex_markup(tex_title_raw)

    m_author = re.search(r"\\author(?:\[[^\]]*\])?", clean_tex)
    author_raw = extract_braced_arg(clean_tex, m_author.end()) or "" if m_author else ""
    if re.search(r"(proof_harness|certified|audited|PhysicsProver|github\.com| AI |LLM)", author_raw, re.IGNORECASE):
        ln = find_line_number(clean_tex, m_author.start()) if m_author else 1
        add_finding(
            "CRITICAL",
            "arxiv_policy",
            f"{main_tex.name}:{ln}",
            f"`\\author` block contains tool advertisement / self-certification language: `{clean_tex_markup(author_raw)}`.",
            "Per arXiv policy, keep `\\author` strictly to human author names + affiliations; move tool disclosures to Acknowledgements without 'certified' claims.",
        )

    if re.search(r"pillar\s*1|pillar1|part\s*i\b", main_tex.name, re.IGNORECASE):
        add_finding(
            "MINOR",
            "naming_hygiene",
            main_tex.name,
            f"Source filename `{main_tex.name}` carries internal series label ('Pillar1'); standalone papers should use self-contained arXiv filenames (`main.tex` in upload bundle).",
            "Ensure arXiv upload bundle renames root TeX/BBL to `main.tex` / `main.bbl` and consider standalone naming for ancillary files.",
        )

    # Private path leaks & pipeline label leaks
    for pat, label in (
        (r"/(?:home|Users|tmp|var)/[A-Za-z0-9_./-]+", "Private local filesystem path leak"),
        (r"\bsysadmin\b", "Local username leak (`sysadmin`)"),
        (r"_check2\.tex\b", "Unbundled internal pipeline file reference (`_check2.tex`)"),
        (r"\\label\{[^}]*target[0-9]+[^}]*\}", "Internal pipeline label leak (`targetN`)"),
        (r"Referee Score\s*[0-9.]+", "Automated LLM self-grading score cited as validation"),
    ):
        for m in re.finditer(pat, clean_tex):
            ln = find_line_number(clean_tex, m.start())
            add_finding(
                "MAJOR",
                "provenance_leak",
                f"{main_tex.name}:{ln}",
                f"{label}: `{m.group(0)}`.",
                "Remove internal harness paths/labels/scores; ship self-contained ancillary files under `anc/`.",
            )

    # 4. Abstract Gate
    abstract_metrics: dict[str, Any] = {}
    m_abs = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", clean_tex, re.DOTALL)
    if not m_abs:
        add_finding(
            "CRITICAL",
            "abstract",
            main_tex.name,
            "No `\\begin{abstract}...\\end{abstract}` environment found.",
            "Add a self-contained plain-English abstract under 1,920 characters.",
        )
    else:
        abs_raw = m_abs.group(1).strip()
        abs_ln = find_line_number(clean_tex, m_abs.start())
        abs_collapsed = re.sub(r"\s+", " ", abs_raw)
        char_len = len(abs_collapsed)
        word_len = len(abs_collapsed.split())
        has_dollar = "$" in abs_raw or "\\(" in abs_raw or "\\[" in abs_raw
        has_list = bool(re.search(r"\\begin\{(itemize|enumerate)\}", abs_raw))
        has_cite_or_ref = bool(re.search(r"\\(cite|ref|eqref)\b", abs_raw))
        has_hardcoded_thm = bool(re.search(r"\b(Theorem|Lemma|Proposition)\s+[0-9]", abs_raw))
        abstract_metrics = {
            "char_count": char_len,
            "word_count": word_len,
            "has_math_delimiters": has_dollar,
            "has_lists": has_list,
            "has_cite_or_ref": has_cite_or_ref,
        }
        if char_len > 1920:
            add_finding(
                "CRITICAL",
                "abstract",
                f"{main_tex.name}:{abs_ln}",
                f"Abstract length is {char_len} characters, exceeding arXiv's hard 1,920-character metadata limit.",
                "Shorten abstract to <= 1,920 characters of plain prose.",
            )
        if has_dollar:
            add_finding(
                "MINOR",
                "abstract",
                f"{main_tex.name}:{abs_ln}",
                "Abstract contains TeX math delimiters (`$` / `\\(` / `\\[`), which degrade in external metadata feeds.",
                "Rewrite abstract in formula-free plain English.",
            )
        if has_list:
            add_finding(
                "MINOR",
                "abstract",
                f"{main_tex.name}:{abs_ln}",
                "Abstract contains `itemize`/`enumerate` list environments.",
                "Use continuous plain-prose paragraphs in the abstract.",
            )
        if has_cite_or_ref or has_hardcoded_thm:
            add_finding(
                "MINOR",
                "abstract",
                f"{main_tex.name}:{abs_ln}",
                "Abstract contains `\\cite`/`\\ref` commands or internal theorem numbers, making metadata non-self-contained.",
                "State results in self-contained prose without citation keys or theorem numbers.",
            )

    # 5. Promotional / Defensive Language Scanner
    promo_patterns = [
        (r"\bwe resolve this open problem\b", "MAJOR", "Overclaims unconditional resolution of an open problem"),
        (r"\bdecisive strengthening\b", "MINOR", "Promotional adjective ('decisive strengthening'); let mathematical statements speak for themselves"),
        (r"\bfrom first principles\b", "MINOR", "Promotional phrase ('from first principles'); state exact model/axioms instead"),
        (r"\bsomething far stronger\b", "MINOR", "Promotional phrase ('something far stronger')"),
        (r"\babsolute mathematical rigor\b", "MAJOR", "Overstates formal verification scope ('absolute mathematical rigor')"),
        (r"\bmachine-certified\b", "MINOR", "Prefer neutral 'machine-checked in Lean 4' with explicit scope caveats"),
        (r"\bwith strict mathematical scoping\b", "MINOR", "Defensive meta-commentary addressing an unseen reviewer"),
        (r"\bwithout overstating them as deep no-go\b", "MINOR", "Defensive meta-commentary addressing an unseen reviewer"),
    ]
    for pat, sev, desc in promo_patterns:
        for m in re.finditer(pat, clean_tex, re.IGNORECASE):
            ln = find_line_number(clean_tex, m.start())
            add_finding(sev, "tone_and_scope", f"{main_tex.name}:{ln}", f"{desc}: `{m.group(0)}`.", "Replace with neutral, precise technical phrasing.")

    # 6. Theorem/Proof counts, numbering consistency, Hypothesis order & Dead-Weight scan
    env_counts = {}
    for env in ("theorem", "lemma", "proposition", "corollary", "hypothesis", "definition", "proof", "figure", "table"):
        env_counts[env] = len(re.findall(rf"\\begin\{{{env}\}}", body))

    claim_envs = env_counts["theorem"] + env_counts["lemma"] + env_counts["proposition"] + env_counts["corollary"]
    if claim_envs > 0 and env_counts["proof"] == 0:
        add_finding(
            "CRITICAL",
            "missing_proofs",
            main_tex.name,
            f"Document declares {claim_envs} theorem/lemma/proposition environments but ZERO `\\begin{{proof}}` environments.",
            "Include complete proofs for all mathematical claims.",
        )

    # Check \newtheorem[section] vs hardcoded "Theorem N"
    section_numbered = bool(re.search(r"\\newtheorem\{theorem\}\{Theorem\}\[section\]", preamble))
    if section_numbered:
        for m in re.finditer(r"\bTheorem\s+([0-9]+)\b(?!\.[0-9])", body):
            ln = find_line_number(clean_tex, doc_start + m.start())
            add_finding(
                "CRITICAL",
                "numbering_mismatch",
                f"{main_tex.name}:{ln}",
                f"`\\newtheorem{{theorem}}{{Theorem}}[section]` renders section numbers (e.g. 2.1), but prose hardcodes `{m.group(0)}`.",
                "Use global numbering or reference theorems exclusively via `Theorem~\\ref{...}`.",
            )

    # Labels vs refs
    labels: dict[str, int] = {}
    for m in re.finditer(r"\\label\{([^}]+)\}", body):
        lbl = m.group(1).strip()
        ln = find_line_number(clean_tex, doc_start + m.start())
        if lbl in labels:
            add_finding("MAJOR", "labels", f"{main_tex.name}:{ln}", f"Duplicate label `{lbl}` (first at l.{labels[lbl]}).", "Ensure unique `\\label` keys.")
        labels[lbl] = ln

    referenced_labels: set[str] = set()
    for m in re.finditer(r"\\(?:ref|eqref|autoref|cref|Cref)\{([^}]+)\}", body):
        for k in m.group(1).split(","):
            k_clean = k.strip()
            referenced_labels.add(k_clean)
            if k_clean not in labels:
                ln = find_line_number(clean_tex, doc_start + m.start())
                add_finding("MAJOR", "undefined_ref", f"{main_tex.name}:{ln}", f"Reference to undefined label `{k_clean}`.", "Define matching `\\label` or fix typo.")

    # Check orphaned hypothesis/theorem/lemma labels (potential dead weight after refactor!)
    unused_claim_labels = [
        (lbl, ln)
        for lbl, ln in labels.items()
        if lbl not in referenced_labels and lbl.startswith(("hyp:", "thm:", "lem:", "prop:"))
    ]
    for lbl, ln in unused_claim_labels:
        add_finding(
            "MINOR",
            "unreferenced_claim_or_dead_weight",
            f"{main_tex.name}:{ln}",
            f"Label `{lbl}` is never referenced via `\\ref` anywhere in the text (check whether this hypothesis/theorem is dead weight after refactoring).",
            "Reference via `\\ref` where used, or cut dead-weight hypotheses/theorems that no longer serve downstream results.",
        )

    # Check named hypothesis tags like (H-eq), (H-UV), (H-Clausius), (\textup{H-Clausius}), (H-pos), (H-clock)
    hyp_tag_re = re.compile(
        r"\(\s*(?:\\text(?:up|rm|bf|it|normal)?\s*\{\s*)?(H-[A-Za-z0-9_-]+|A-[A-Za-z0-9_-]+)\s*\}?\s*\)"
    )
    hyp_tags_all: dict[str, list[int]] = {}
    for m in hyp_tag_re.finditer(body):
        tag = m.group(1)
        ln = find_line_number(clean_tex, doc_start + m.start())
        hyp_tags_all.setdefault(tag, []).append(ln)

    # Find which tags appear inside a \begin{hypothesis}...\end{hypothesis} block
    hyp_blocks = [
        (find_line_number(clean_tex, doc_start + m.start()), find_line_number(clean_tex, doc_start + m.end()), m.group(0))
        for m in re.finditer(r"\\begin\{hypothesis\}.*?\\end\{hypothesis\}", body, re.DOTALL)
    ]
    for tag, occ_lines in hyp_tags_all.items():
        if len(occ_lines) == 1:
            add_finding(
                "MAJOR",
                "orphan_hypothesis_tag",
                f"{main_tex.name}:{occ_lines[0]}",
                f"Hypothesis tag `({tag})` appears only ONCE in the entire manuscript (either named and never stated, or stated and never used!).",
                "Define every named hypothesis formally and verify it is genuinely used; remove unused tags.",
            )
        # If tag is defined inside a \begin{hypothesis} block, verify it isn't used in an earlier theorem before being stated
        def_lines = [
            s for s, e, blk in hyp_blocks
            if any(m.group(1) == tag for m in hyp_tag_re.finditer(blk))
        ]
        if def_lines:
            first_def = min(def_lines)
            # Ignore overview mentions in Section 1 before first \section of technical content (approx first theorem/definition)
            first_tech_m = re.search(r"\\begin\{(definition|hypothesis|theorem|lemma|proposition)\}", body)
            first_tech_ln = find_line_number(clean_tex, doc_start + first_tech_m.start()) if first_tech_m else 1
            premature = [ln for ln in occ_lines if first_tech_ln <= ln < first_def]
            if premature:
                add_finding(
                    "MINOR",
                    "hypothesis_order",
                    f"{main_tex.name}:{premature[0]}",
                    f"Hypothesis `({tag})` is invoked at line {premature[0]} before its `Hypothesis` environment at line {first_def}.",
                    "State every formal `Hypothesis` environment before the first technical statement that relies on it.",
                )

    # 7. Readability & Formula Density Metrics
    inline_formulas = re.findall(r"(?<!\\)\$[^$]+(?<!\\)\$|\\\(.*?\\\)", body, re.DOTALL)
    max_proof_para_chars = 0
    max_proof_para_formulas = 0
    max_proof_para_line = 1
    for m_prf in re.finditer(r"\\begin\{proof\}(.*?)\\end\{proof\}", body, re.DOTALL):
        prf_base = doc_start + m_prf.start()
        # Split proof into paragraphs by blank lines
        offset = 0
        for para in re.split(r"\n\s*\n", m_prf.group(1)):
            idx_in_prf = m_prf.group(1).find(para, offset)
            offset = idx_in_prf + len(para)
            p_chars = len(para.strip())
            p_forms = len(re.findall(r"(?<!\\)\$[^$]+(?<!\\)\$|\\\(.*?\\\)", para, re.DOTALL))
            if p_chars > max_proof_para_chars:
                max_proof_para_chars = p_chars
                max_proof_para_formulas = p_forms
                max_proof_para_line = find_line_number(clean_tex, prf_base + max(idx_in_prf, 0))

    if max_proof_para_chars > 2800 or max_proof_para_formulas > 45:
        add_finding(
            "MINOR",
            "readability_density",
            f"{main_tex.name}:{max_proof_para_line}",
            f"Dense wall-of-math proof paragraph ({max_proof_para_chars} chars, {max_proof_para_formulas} inline formulas in one unbroken paragraph).",
            "Break long proof paragraphs into numbered steps (`Step 1`, `Step 2`, ...) and displayed equations.",
        )

    if len(lines_clean) > 350 and env_counts["figure"] == 0:
        add_finding(
            "MINOR",
            "readability_density",
            main_tex.name,
            "Multi-section manuscript contains 0 figures illustrating geometry, regimes, or logical flow.",
            "Include at least one clear schematic or numerical plot to aid refereeing.",
        )

    # 8. Citations vs .bib and .bbl
    cited_keys: list[str] = []
    for m in re.finditer(r"\\cite[a-zA-Z*]*\s*(?:\[[^\]]*\])*\s*\{([^}]+)\}", body):
        for k in m.group(1).split(","):
            if k.strip():
                cited_keys.append(k.strip())
    cited_set = set(cited_keys)

    bib_files = list(paper_dir.glob(f"{main_tex.stem}.bib")) or list(paper_dir.glob("*.bib"))
    bbl_files = list(paper_dir.glob(f"{main_tex.stem}.bbl")) or list(paper_dir.glob("*.bbl"))
    bib_path = bib_files[0] if bib_files else None
    bbl_path = bbl_files[0] if bbl_files else None

    if len(cited_set) == 0:
        add_finding("CRITICAL", "citations", main_tex.name, "Zero `\\cite{...}` commands appear in the manuscript body.", "Cite all foundational literature via `\\cite`.")

    if not bbl_path or not bbl_path.exists():
        add_finding(
            "CRITICAL",
            "bbl_missing",
            str(paper_dir),
            f"Compiled `.bbl` file (`{main_tex.stem}.bbl`) is missing; arXiv AutoTeX does NOT run `bibtex`/`biber`.",
            "Generate and ship the matching `.bbl` file alongside the `.tex` source.",
        )
    else:
        bbl_keys = set(parse_bbl_keys(bbl_path.read_text(errors="replace")))
        missing_in_bbl = sorted(cited_set - bbl_keys)
        orphan_in_bbl = sorted(bbl_keys - cited_set)
        if missing_in_bbl:
            add_finding("CRITICAL", "citations", bbl_path.name, f"Cited keys missing from `.bbl`: {missing_in_bbl}.", "Regenerate `.bbl` with BibTeX.")
        if orphan_in_bbl:
            add_finding("MINOR", "citations", bbl_path.name, f"Uncited orphan `\\bibitem` entries in `.bbl`: {orphan_in_bbl}.", "Cite or remove orphaned bibliography entries.")

    if bib_path and bib_path.exists():
        bib_keys = set(parse_bib_keys(bib_path.read_text(errors="replace")))
        missing_in_bib = sorted(cited_set - bib_keys)
        orphan_in_bib = sorted(bib_keys - cited_set)
        if missing_in_bib:
            add_finding("MAJOR", "citations", bib_path.name, f"Cited keys missing from `.bib`: {missing_in_bib}.", "Add missing entries to `.bib`.")
        if orphan_in_bib:
            add_finding("MINOR", "citations", bib_path.name, f"Uncited orphan entries in `.bib`: {orphan_in_bib}.", "Remove unused `.bib` entries or cite them.")

    # 9. Standalone No-.bib Compile + PDF Metadata + Box Overflows
    compile_report: dict[str, Any] = {}
    if run_compile:
        compile_report = run_standalone_bbl_compile(paper_dir, main_tex.name, bbl_path)
        if compile_report.get("tested"):
            if compile_report.get("exit_code") != 0:
                add_finding(
                    "CRITICAL",
                    "standalone_compile",
                    main_tex.name,
                    f"Standalone compilation (with `.bib` absent, simulating arXiv) failed with exit code {compile_report['exit_code']}.",
                    "Fix LaTeX errors and ensure standalone `.tex` + `.bbl` compiles without `.bib`.",
                )
            log_sum = compile_report.get("log_summary", {})
            for ov in log_sum.get("overfull_hbox", []):
                pt_val = ov.get("pt")
                if pt_val is None or pt_val > 0.0:
                    add_finding(
                        "WARNINGS",
                        "overfull_hbox",
                        main_tex.name,
                        f"Overfull `\\hbox`: {ov['line']}",
                        "Break wide equation/table/bibliography entry or wrap identifiers in `\\path` / `\\allowbreak`.",
                    )
            for vb in log_sum.get("vbox_issues", []):
                add_finding("WARNINGS", "vbox", main_tex.name, f"Vertical box warning: {vb}", "Adjust float placement or page breaks.")
            for ur in log_sum.get("undefined_references", []):
                add_finding("CRITICAL", "undefined_ref", main_tex.name, ur, "Resolve all undefined cross-references.")
            for uc in log_sum.get("undefined_citations", []):
                add_finding("CRITICAL", "undefined_cite", main_tex.name, uc, "Resolve all undefined citations in `.bbl`.")

            pdf_info = compile_report.get("pdf_inspection", {})
            if pdf_info.get("exists"):
                if not pdf_info.get("title") or not pdf_info.get("author"):
                    add_finding(
                        "MINOR",
                        "pdf_metadata",
                        f"{main_tex.stem}.pdf",
                        f"Compiled PDF has empty metadata fields (`Title='{pdf_info.get('title')}'`, `Author='{pdf_info.get('author')}'`).",
                        "Populate `pdftitle` and `pdfauthor` inside `\\hypersetup`.",
                    )
                pages = pdf_info.get("pages") or 1
                formulas_per_page = round(len(inline_formulas) / max(pages, 1), 1)
                compile_report["inline_formulas_total"] = len(inline_formulas)
                compile_report["inline_formulas_per_page"] = formulas_per_page
                if formulas_per_page > 55:
                    add_finding(
                        "MINOR",
                        "readability_density",
                        main_tex.name,
                        f"Very high inline-formula density ({len(inline_formulas)} inline formulas across {pages} pages = {formulas_per_page}/page).",
                        "Move dense algebraic chains into displayed equations or streamlined notation.",
                    )

    # 10. Cross-file synchronization (.md, bundled audits/changelogs, and .lean title/theorem/equation parity)
    numbered_eq_count = count_numbered_equations(body)
    tikz_plots = extract_tikz_plot_coordinates(clean_tex)
    tikz_total_points = sum(p["num_points"] for p in tikz_plots)

    max_thm_lines = 0
    max_thm_formulas = 0
    max_thm_line = 1
    for m_thm in re.finditer(r"\\begin\{theorem\}(.*?)\\end\{theorem\}", body, re.DOTALL):
        t_lines = len(m_thm.group(0).splitlines())
        t_forms = len(re.findall(r"(?<!\\)\$[^$]+(?<!\\)\$|\\\(.*?\\\)", m_thm.group(1), re.DOTALL))
        if t_lines > max_thm_lines:
            max_thm_lines = t_lines
            max_thm_formulas = t_forms
            max_thm_line = find_line_number(clean_tex, doc_start + m_thm.start())

    if max_thm_lines > 65 and max_thm_formulas > 95:
        add_finding(
            "MINOR",
            "readability_density",
            f"{main_tex.name}:{max_thm_line}",
            f"Single monolithic `theorem` block spans {max_thm_lines} lines with {max_thm_formulas} inline formulas.",
            "Consider splitting into 2–3 focused theorems/lemmas so referees can verify each claim independently.",
        )

    if companion_md and companion_md.exists():
        md_text = companion_md.read_text(errors="replace")
        if re.search(r"Referee Score\s*[0-9.]+", md_text, re.IGNORECASE):
            add_finding(
                "MAJOR",
                "cross_file_sync",
                companion_md.name,
                "Companion `.md` contains automated `Referee Score` badge.",
                "Remove self-assigned automated referee scores from companion files.",
            )
        # Check if .md mentions Theorem numbers higher than .tex's theorem count
        md_thm_nums = {int(m.group(1)) for m in re.finditer(r"\bTheorem\s+([0-9]+)\b", md_text)}
        if md_thm_nums and env_counts["theorem"] > 0 and max(md_thm_nums) > env_counts["theorem"]:
            add_finding(
                "MAJOR",
                "cross_file_sync",
                companion_md.name,
                f"Companion `.md` references up to `Theorem {max(md_thm_nums)}`, whereas `{main_tex.name}` has only {env_counts['theorem']} theorems.",
                "Synchronize companion `.md` with the current `.tex` manuscript.",
            )
        # Check if .md states an exact count of numbered equations that contradicts .tex
        for m_eq in re.finditer(r"\b([0-9]+)\s+numbered\s+equations\b", md_text, re.IGNORECASE):
            claimed_eqs = int(m_eq.group(1))
            if numbered_eq_count > 0 and claimed_eqs != numbered_eq_count:
                add_finding(
                    "MINOR",
                    "cross_file_sync",
                    companion_md.name,
                    f"Companion `.md` claims `{claimed_eqs} numbered equations`, whereas `{main_tex.name}` contains `{numbered_eq_count}` numbered equations.",
                    "Update the companion `.md` equation count to match the compiled manuscript.",
                )

    bundled_companion_docs: list[dict[str, Any]] = []
    for doc_p in sorted(paper_dir.glob("*.md")):
        if companion_md and doc_p.resolve() == companion_md.resolve():
            continue
        doc_txt = doc_p.read_text(errors="replace")
        self_zero = bool(
            re.search(r"CRITICAL.*\|\s*0\s*\|", doc_txt)
            and re.search(r"READY FOR SUBMISSION", doc_txt, re.IGNORECASE)
        )
        bundled_companion_docs.append(
            {
                "file": doc_p.name,
                "lines": len(doc_txt.splitlines()),
                "claims_zero_findings_ready": self_zero,
            }
        )

    if lean_file and lean_file.exists() and tex_title_clean:
        lean_head = "\n".join(lean_file.read_text(errors="replace").splitlines()[:25])
        # Extract quoted title in Lean header if present
        m_q = re.search(r'"([^"]{15,})"', lean_head, re.DOTALL)
        if m_q:
            lean_title = re.sub(r"\s+", " ", m_q.group(1)).strip()
            # Compare normalized prefix/words
            if lean_title.lower() != tex_title_clean.lower():
                add_finding(
                    "MINOR",
                    "cross_file_sync",
                    f"{lean_file.name}:header",
                    f"Lean header title (`{lean_title}`) does not match `.tex` title (`{tex_title_clean}`).",
                    "Synchronize the manuscript title in the Lean file header comment.",
                )

    severity_counts = {
        s: sum(1 for f in findings if f["severity"] == s)
        for s in ("CRITICAL", "MAJOR", "MINOR", "WARNINGS")
    }

    author_scripts = sorted(
        str(p.relative_to(paper_dir))
        for p in list(paper_dir.glob("*.py")) + list((paper_dir / "anc").glob("*.py"))
        if p.is_file()
    )
    author_script_scan = inspect_author_scripts(paper_dir, author_scripts)

    return {
        "main_tex": str(main_tex),
        "lean_file": str(lean_file) if lean_file else None,
        "author_scripts_do_not_trust": author_scripts,
        "author_script_static_scan": author_script_scan,
        "bundled_companion_docs": bundled_companion_docs,
        "title": tex_title_clean,
        "abstract_metrics": abstract_metrics,
        "environment_counts": env_counts,
        "numbered_equations_count": numbered_eq_count,
        "tikz_plots_summary": {
            "num_curves": len(tikz_plots),
            "total_points": tikz_total_points,
            "curves": tikz_plots,
        },
        "cited_keys_count": len(cited_set),
        "max_theorem_block": {
            "lines": max_thm_lines,
            "inline_formulas": max_thm_formulas,
            "line": max_thm_line,
        },
        "max_proof_paragraph": {
            "chars": max_proof_para_chars,
            "inline_formulas": max_proof_para_formulas,
            "line": max_proof_para_line,
        },
        "standalone_compile": compile_report,
        "severity_counts": severity_counts,
        "findings": findings,
    }


def resolve_associated_lean_file(paper_dir: Path, main_tex: Path, explicit_lean: str | None = None) -> Path | None:
    if explicit_lean:
        cand = Path(explicit_lean)
        return cand if cand.is_absolute() else (paper_dir / cand).resolve()
    raw_tex = strip_tex_comments(main_tex.read_text(errors="replace"))
    for m in re.finditer(r"([A-Za-z0-9_./-]+\.lean)\b", raw_tex):
        rel = m.group(1).replace("\\_", "_")
        for candidate in (paper_dir / rel, paper_dir / Path(rel).name, paper_dir / "anc" / Path(rel).name):
            if candidate.exists():
                return candidate.resolve()
    lean_cands = sorted(list(paper_dir.glob("*.lean")) + list((paper_dir / "anc").glob("*.lean")))
    return lean_cands[0].resolve() if lean_cands else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic LaTeX & PDF structural auditor.")
    parser.add_argument("paper_dir", type=Path, help="Directory containing the manuscript.")
    parser.add_argument("--main-tex", type=str, default=None, help="Main .tex filename.")
    parser.add_argument("--lean-file", type=str, default=None, help="Associated .lean file (auto-detected from .tex if omitted).")
    parser.add_argument("--no-compile", action="store_true", help="Skip standalone compilation check.")
    parser.add_argument("--json-out", type=Path, default=None, help="Write JSON report to path.")
    args = parser.parse_args()

    paper_dir = args.paper_dir.resolve()
    if args.main_tex:
        main_tex = paper_dir / args.main_tex
    else:
        texs = sorted(paper_dir.glob("*.tex"))
        if not texs:
            print(f"ERROR: No .tex file found in {paper_dir}", file=sys.stderr)
            sys.exit(2)
        main_tex = texs[0]

    md_cand = paper_dir / f"{main_tex.stem}.md"
    lean_file = resolve_associated_lean_file(paper_dir, main_tex, args.lean_file)

    report = audit_tex_manuscript(
        paper_dir=paper_dir,
        main_tex=main_tex,
        companion_md=md_cand if md_cand.exists() else None,
        lean_file=lean_file,
        run_compile=not args.no_compile,
    )

    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=2))

    print(f"=== TeX Structural Audit: {main_tex.name} ===")
    print(f"Title: {report['title']}")
    print(f"Severity Counts: {report['severity_counts']}")
    for f in report["findings"]:
        print(f"  [{f['severity']}] ({f['category']}) {f['location']}: {f['message']}")


if __name__ == "__main__":
    main()
