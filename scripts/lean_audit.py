#!/usr/bin/env python3
"""
Deterministic Lean 4 Compilation, Multi-Toolchain Portability, Axiom-Footprint,
Anti-Triviality & TeX-Bijection Auditor (v3.0).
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


STANDARD_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}

GRAND_PHYSICS_KEYWORDS = (
    "connes",
    "cocycle",
    "casini",
    "galante",
    "myers",
    "speranza",
    "hadamard",
    "pole_uncancelled",
    "uv_finite",
    "boost_energy_invariance",
    "modular_obstruction",
    "relocation",
    "einselection",
)


def strip_lean_comments(text: str) -> str:
    """Strip /- ... -/ block comments and -- line comments while preserving newlines."""
    # Strip nested-free /- ... -/ blocks preserving newline counts
    def repl_block(m: re.Match[str]) -> str:
        return "\n" * m.group(0).count("\n")

    s = re.sub(r"/-.*?-/", repl_block, text, flags=re.DOTALL)
    out = []
    for line in s.splitlines():
        idx = line.find("--")
        out.append(line[:idx] if idx != -1 else line)
    return "\n".join(out)


def extract_public_theorems(clean_lean: str) -> list[dict[str, Any]]:
    """Extract public theorem/lemma names, line numbers, namespaces, signatures, and short bodies."""
    lines = clean_lean.splitlines()
    ns_stack: list[str] = []
    decls: list[dict[str, Any]] = []

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        m_ns = re.match(r"^namespace\s+([A-Za-z0-9_.]+)", line)
        if m_ns:
            ns_stack.append(m_ns.group(1))
            i += 1
            continue
        m_end = re.match(r"^end\s+([A-Za-z0-9_.]+)", line)
        if m_end and ns_stack and ns_stack[-1] == m_end.group(1):
            ns_stack.pop()
            i += 1
            continue

        m_decl = re.match(r"^(private\s+)?(theorem|lemma)\s+([A-Za-z0-9_']+)\b", line)
        if m_decl:
            is_priv = bool(m_decl.group(1))
            kind = m_decl.group(2)
            name = m_decl.group(3)
            start_ln = i + 1
            # Collect until next top-level command
            chunk_lines = [lines[i]]
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if re.match(
                    r"^(?:private\s+)?(?:theorem|lemma|def|abbrev|structure|class|inductive|instance|namespace|end|section)\b",
                    nxt,
                ):
                    break
                chunk_lines.append(lines[j])
                j += 1
            chunk = "\n".join(chunk_lines)
            qual = ".".join(ns_stack + [name]) if ns_stack else name
            if not is_priv:
                decls.append(
                    {
                        "kind": kind,
                        "name": name,
                        "qualified_name": qual,
                        "line": start_ln,
                        "chunk": chunk,
                    }
                )
            i = j
            continue
        i += 1

    return decls


def extract_macro_braced_args(tex: str, macro_names: tuple[str, ...]) -> list[str]:
    """Extract balanced {...} arguments for any of `\\<macro>{...}`."""
    results: list[str] = []
    pat = re.compile(r"\\(?:" + "|".join(re.escape(m) for m in macro_names) + r")\s*\{")
    for m in pat.finditer(tex):
        i = m.end()
        depth = 1
        start = i
        while i < len(tex) and depth > 0:
            if tex[i] == "\\" and i + 1 < len(tex):
                i += 2
                continue
            if tex[i] == "{":
                depth += 1
            elif tex[i] == "}":
                depth -= 1
                if depth == 0:
                    results.append(tex[start:i])
                    break
            i += 1
    return results


def normalize_tex_identifier(s: str) -> str:
    s = s.replace("\\allowbreak", "").replace("\\_", "_")
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"\s+", "", s)


def find_lean_binary() -> str | None:
    cand = shutil.which("lean")
    if cand:
        return cand
    elan_lean = Path.home() / ".elan" / "bin" / "lean"
    if elan_lean.exists():
        return str(elan_lean)
    return None


def audit_lean_file(
    lean_path: Path,
    paper_dir: Path | None = None,
    main_tex: Path | None = None,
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

    raw_lean = lean_path.read_text(errors="replace")
    clean_lean = strip_lean_comments(raw_lean)
    lines_clean = clean_lean.splitlines()

    # 1. Toolchain file presence check
    search_dirs = [lean_path.parent]
    if paper_dir:
        search_dirs.extend([paper_dir, paper_dir / "anc"])
    toolchain_files = [d / "lean-toolchain" for d in search_dirs if (d / "lean-toolchain").exists()]
    has_toolchain_file = len(toolchain_files) > 0
    toolchain_str = toolchain_files[0].read_text().strip() if has_toolchain_file else None
    if not has_toolchain_file:
        add_finding(
            "MINOR",
            "lean_portability",
            lean_path.name,
            "No `lean-toolchain` file shipped alongside the ancillary `.lean` file; compile reproducibility is tied to an unpinned version.",
            "Ship an `anc/lean-toolchain` file specifying the exact Lean version (e.g. `leanprover/lean4:v4.34.1`).",
        )

    # 2. Forbidden / dangerous tokens & redundant `import Init`
    imports_mathlib = False
    for idx, ln_txt in enumerate(lines_clean, 1):
        stripped = ln_txt.strip()
        if re.match(r"^import\s+Init\b", stripped):
            add_finding(
                "MINOR",
                "lean_portability",
                f"{lean_path.name}:{idx}",
                "Redundant `import Init` header: `Init` is imported automatically unless `prelude` is set, and explicit `import Init` breaks external verification harnesses that prepend headers.",
                "Remove redundant `import Init`.",
            )
        if re.match(r"^import\s+Mathlib\b", stripped):
            imports_mathlib = True
        for bad_tok, sev, msg in (
            (r"\bsorry\b", "CRITICAL", "`sorry` placeholder present in Lean proof"),
            (r"\badmit\b", "CRITICAL", "`admit` placeholder present in Lean proof"),
            (r"^axiom\s+", "CRITICAL", "Custom `axiom` declaration present in Lean file"),
            (r"^constant\s+", "CRITICAL", "Unproved `constant` declaration present in Lean file"),
            (r"\bnative_decide\b", "MAJOR", "`native_decide` trusts unverified native code evaluation instead of kernel reduction"),
        ):
            if re.search(bad_tok, stripped):
                add_finding(sev, "lean_soundness", f"{lean_path.name}:{idx}", msg, "Replace with a complete kernel-checked proof.")

    # 3. Cross-toolchain beta-redex fragility check (`congrArg (fun ... => ...)` + `rw [...] at h`)
    for idx in range(len(lines_clean)):
        ln_txt = lines_clean[idx]
        # Match untyped `have h := congrArg (fun ... => ...) ...`
        m_ca = re.search(r"\bhave\s+([A-Za-z0-9_']+)\s*:=\s*congrArg\s*\(\s*fun\b", ln_txt)
        if m_ca:
            hyp_name = m_ca.group(1)
            # Check next 3 lines for `rw [...] at hyp_name` without intervening `dsimp`
            window = "\n".join(lines_clean[idx + 1 : min(idx + 4, len(lines_clean))])
            has_dsimp = bool(re.search(rf"\bdsimp\b.*\bat\b.*\b{re.escape(hyp_name)}\b", window))
            has_rw_at = bool(re.search(rf"\brw\s*\[.*?\]\s*at\s+{re.escape(hyp_name)}\b", window, re.DOTALL))
            if has_rw_at and not has_dsimp:
                add_finding(
                    "MAJOR",
                    "lean_portability",
                    f"{lean_path.name}:{idx + 1}",
                    f"Untyped `have {hyp_name} := congrArg (fun ...)` followed immediately by `rw [...] at {hyp_name}` retains an unreduced beta-redex and fails to compile on Lean 4.27 / 4.30.",
                    f"State the beta-reduced type explicitly (`have {hyp_name} : <Type> := congrArg ...`) or insert `dsimp only at {hyp_name}` before `rw`.",
                )

    # 4. Extract public declarations & anti-triviality / grandstanding-name check
    decls = extract_public_theorems(clean_lean)
    trivial_int_theorems = []
    for d in decls:
        chunk = d["chunk"]
        name_low = d["name"].lower()
        # Split signature vs proof at `:=`
        parts = chunk.split(":=", 1)
        sig = parts[0]
        body = parts[1] if len(parts) > 1 else ""
        body_lines = [l.strip() for l in body.splitlines() if l.strip() and l.strip() != "by"]

        # Check hypothesis smuggling: `(h : something_zero = 0)` on Int/Nat proving `* = 0`
        if re.search(r"\(\s*[A-Za-z0-9_']+\s*:\s*[A-Za-z0-9_']*exp[A-Za-z0-9_']*\s*=\s*0\s*\)", sig):
            add_finding(
                "CRITICAL",
                "lean_tautology",
                f"{lean_path.name}:{d['line']}",
                f"Theorem `{d['name']}` smuggles an analytical fact (e.g. `1 - exp(0) = 0`) as an unconstrained hypothesis over an integer variable.",
                "Remove tautological integer placeholders or formalize the actual algebraic/analytical structure.",
            )

        # Check purely Int/Nat 1-2 line arithmetic with grand physics names
        uses_only_int_nat = not bool(
            re.search(r"\b(ZSqrt2|SymTensor4|StarAlg|Real|Complex|Matrix|Module)\b", sig)
        )
        is_tiny_tactic = len(body_lines) <= 2 and all(
            re.match(r"^(rfl|decide|omega|linarith|ring|rw\b|exact\b)", bl) for bl in body_lines
        )
        if uses_only_int_nat and is_tiny_tactic:
            trivial_int_theorems.append(d["name"])
            for kw in GRAND_PHYSICS_KEYWORDS:
                if kw in name_low:
                    add_finding(
                        "MINOR",
                        "lean_scope_honesty",
                        f"{lean_path.name}:{d['line']}",
                        f"Elementary 1-line arithmetic theorem `{d['name']}` carries a grand physics/analytical name matching `{kw}`.",
                        "Use modest, descriptive algebraic names (e.g. `exponent_diff_identity`) so theorem names do not borrow weight from unformalized physics.",
                    )
                    break

    # 5. Live Lean compilation + `#print axioms` audit + prepended-header check
    lean_bin = find_lean_binary()
    compile_info: dict[str, Any] = {
        "lean_binary": lean_bin,
        "lean_version": None,
        "exit_code": None,
        "prepended_header_exit_code": None,
        "public_theorem_count": len(decls),
        "axiom_free_count": 0,
        "standard_axioms_only_count": 0,
        "unauthorized_axioms": {},
    }

    if lean_bin:
        ver_proc = subprocess.run([lean_bin, "--version"], capture_output=True, text=True)
        compile_info["lean_version"] = ver_proc.stdout.strip().splitlines()[0] if ver_proc.stdout else ""

        # Direct compile with -DwarningAsError=true
        c_proc = subprocess.run(
            [lean_bin, "-DwarningAsError=true", str(lean_path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        compile_info["exit_code"] = c_proc.returncode
        if c_proc.returncode != 0:
            err_snip = (c_proc.stdout + "\n" + c_proc.stderr).strip()[:800]
            add_finding(
                "CRITICAL",
                "lean_compile",
                lean_path.name,
                f"`lean -DwarningAsError=true` failed (exit {c_proc.returncode}): {err_snip}",
                "Fix all Lean compilation errors and warnings.",
            )
        else:
            # Test prepended-header service compatibility + harvest `#print axioms`
            with tempfile.TemporaryDirectory(prefix="lean_audit_") as tmp:
                tmp_path = Path(tmp) / lean_path.name
                # Test prepended header if no `import` is needed
                prepended_src = "def __arxiv_auditor_header_probe : Nat := 0\n" + raw_lean
                tmp_prep = Path(tmp) / f"prep_{lean_path.name}"
                tmp_prep.write_text(prepended_src)
                p_proc = subprocess.run([lean_bin, str(tmp_prep)], capture_output=True, text=True, timeout=60)
                compile_info["prepended_header_exit_code"] = p_proc.returncode

                # Axiom harvest
                ax_lines = ["\n-- Automated Axiom Footprint Harvest"]
                for d in decls:
                    ax_lines.append(f"#print axioms {d['qualified_name']}")
                tmp_path.write_text(raw_lean + "\n" + "\n".join(ax_lines) + "\n")
                ax_proc = subprocess.run([lean_bin, str(tmp_path)], capture_output=True, text=True, timeout=120)
                out_ax = ax_proc.stdout + "\n" + ax_proc.stderr
                for line in out_ax.splitlines():
                    m_no = re.match(r"^'([^']+)' does not depend on any axioms", line.strip())
                    if m_no:
                        compile_info["axiom_free_count"] += 1
                        continue
                    m_dep = re.match(r"^'([^']+)' depends on axioms: \[([^\]]+)\]", line.strip())
                    if m_dep:
                        tname = m_dep.group(1)
                        axs = {a.strip() for a in m_dep.group(2).split(",") if a.strip()}
                        bad = axs - STANDARD_AXIOMS
                        if bad:
                            compile_info["unauthorized_axioms"][tname] = sorted(bad)
                            add_finding(
                                "CRITICAL",
                                "lean_axioms",
                                lean_path.name,
                                f"Theorem `{tname}` depends on non-standard or sorry axioms: {sorted(bad)}.",
                                "Eliminate `sorryAx` and all custom axioms.",
                            )
                        else:
                            compile_info["standard_axioms_only_count"] += 1

    # 6. Cross-check against `.tex` `\texttt{...}` / `\leanid{...}` Lean declarations & stale parameters
    if main_tex and main_tex.exists():
        tex_raw = main_tex.read_text(errors="replace")
        custom_tt_macros = [
            m.group(1)
            for m in re.finditer(r"\\newcommand\{\\([A-Za-z]+)\}\[1\]\{\\texttt\{#1\}\}", tex_raw)
        ]
        macro_tuple = tuple(dict.fromkeys(["texttt", "leanid"] + custom_tt_macros))

        decl_names_all: set[str] = set()
        for d in decls:
            parts = d["qualified_name"].split(".")
            for k in range(len(parts)):
                decl_names_all.add(".".join(parts[k:]))

        other_decl_names = {
            m.group(2)
            for m in re.finditer(
                r"(?m)^\s*(?:private\s+)?(def|abbrev|structure|inductive|class)\s+([A-Za-z0-9_']+)\b",
                clean_lean,
            )
        }
        known_lean_symbols = (
            decl_names_all
            | other_decl_names
            | STANDARD_AXIOMS
            | {"ext", "mk", "rfl", "sorryAx", "Lean.ofReduceBool", "Lean.trustCompiler"}
        )

        tex_lean_refs: set[str] = set()
        for raw_arg in extract_macro_braced_args(tex_raw, macro_tuple):
            s = normalize_tex_identifier(raw_arg)
            if not s or "/" in s or " " in raw_arg.replace("\\allowbreak", ""):
                continue
            if "." in s and s.endswith((".lean", ".tex", ".bbl", ".bib", ".py", ".tar", ".gz", ".md")):
                continue
            if ("_" in s or "." in s or s in decl_names_all) and re.match(r"^[A-Za-z0-9_.']+$", s):
                tex_lean_refs.add(s)

        missing_in_lean = sorted(
            r for r in tex_lean_refs
            if r not in known_lean_symbols and r.split(".")[-1] not in known_lean_symbols
        )
        if missing_in_lean:
            add_finding(
                "MAJOR",
                "tex_lean_mismatch",
                main_tex.name,
                f"`.tex` cites Lean identifier(s) via `\\texttt`/`\\leanid` that do not exist in `{lean_path.name}`: {missing_in_lean}.",
                "Synchronize `.tex` Lean correspondence table and inline `\\texttt` references with actual `.lean` declarations.",
            )

        tex_norm = normalize_tex_identifier(tex_raw)
        unmentioned = [
            d["name"]
            for d in decls
            if d["name"] not in tex_norm and d["qualified_name"].split(".", 1)[-1] not in tex_norm
        ]
        if unmentioned:
            add_finding(
                "MINOR",
                "tex_lean_mismatch",
                lean_path.name,
                f"Public Lean theorem(s) in `{lean_path.name}` not listed in `.tex` correspondence table: {unmentioned}.",
                "Ensure 1-to-1 correspondence between public theorems in `.lean` and the scope table in `.tex`, or mark internal helpers `private`.",
            )

        for d in decls:
            sig_part = d["chunk"].split(":=", 1)[0]
            if ("dB_ell" in sig_part or "dK_loc" in sig_part) and ("K_{\\mathrm{loc}}" not in tex_raw and "B_\\ell" not in tex_raw):
                add_finding(
                    "MINOR",
                    "stale_lean_statement",
                    f"{lean_path.name}:{d['line']}",
                    f"Theorem `{d['name']}` carries stale variable names (`dB_ell` / `dK_loc`) from an earlier manuscript version not present in `{main_tex.name}`.",
                    "Update the Lean theorem parameters and statement to match the current manuscript equations.",
                )

        if not imports_mathlib and re.search(r"\b(certifies|machine-certified)\s+(Theorem|Lemma|Proposition)\b", tex_raw, re.IGNORECASE):
            add_finding(
                "MAJOR",
                "lean_scope_overclaim",
                main_tex.name,
                "`.tex` states that the Lean file 'certifies Theorem/Lemma ...' even though the Lean file imports no `Mathlib` analysis/calculus and checks only discrete algebra.",
                "State candidly that the Lean file checks discrete algebraic subclaims only, not analytic/QFT theorems.",
            )

    severity_counts = {
        s: sum(1 for f in findings if f["severity"] == s)
        for s in ("CRITICAL", "MAJOR", "MINOR", "WARNINGS")
    }

    return {
        "lean_file": str(lean_path),
        "has_toolchain_file": has_toolchain_file,
        "toolchain": toolchain_str,
        "imports_mathlib": imports_mathlib,
        "compile_info": compile_info,
        "trivial_int_theorems": trivial_int_theorems,
        "severity_counts": severity_counts,
        "findings": findings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic Lean 4 portability & scope auditor.")
    parser.add_argument("lean_file", type=Path, help="Path to ancillary .lean file.")
    parser.add_argument("--paper-dir", type=Path, default=None, help="Manuscript directory.")
    parser.add_argument("--main-tex", type=Path, default=None, help="Main .tex path for cross-check.")
    parser.add_argument("--json-out", type=Path, default=None, help="Write JSON report to path.")
    args = parser.parse_args()

    lean_path = args.lean_file.resolve()
    report = audit_lean_file(
        lean_path=lean_path,
        paper_dir=args.paper_dir.resolve() if args.paper_dir else None,
        main_tex=args.main_tex.resolve() if args.main_tex else None,
    )

    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=2))

    print(f"=== Lean 4 Audit: {lean_path.name} ===")
    print(f"Public Theorems: {report['compile_info']['public_theorem_count']} "
          f"(axiom-free: {report['compile_info']['axiom_free_count']}, "
          f"std-axioms: {report['compile_info']['standard_axioms_only_count']})")
    print(f"Severity Counts: {report['severity_counts']}")
    for f in report["findings"]:
        print(f"  [{f['severity']}] ({f['category']}) {f['location']}: {f['message']}")


if __name__ == "__main__":
    main()
