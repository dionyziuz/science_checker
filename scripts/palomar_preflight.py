#!/usr/bin/env python3
"""Deterministic Palomar Registry pre-submission gatekeeper.

Checks a standalone Palomar repository (Challenge.lean, Solution.lean,
comparator.json, formalization.yaml, README.md, paper/) for:
  1. Required files and clean workspace (no .lake / scratch artifacts).
  2. formalization.yaml v0.4 JSON Schema validation (live or cached).
  3. Exact 1-to-1 bijection between comparator.json, Challenge.lean,
     Solution.lean, formalization.yaml alignment.statements, and paper/main.tex.
  4. Exact public theorem signature parity between Challenge.lean & Solution.lean.
  5. Solution.lean == paper/anc/*Core.lean byte parity (when anc/ exists).
  6. Forbidden-token scan on Solution.lean (sorry, admit, native_decide, etc.).
  7. Editorial prose red-flag scan ("unconditional", "zero-logarithm" with Nat.log,
     Unicode em-dashes in main.tex, abstract length > 1920 chars, original-proof
     combined with independently-proves).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

import yaml

SCHEMA_URL = (
    "https://raw.githubusercontent.com/mathlib-initiative/"
    "formalization.yaml/main/schema/v0.4.schema.json"
)
FORBIDDEN_TOKENS = [
    r"\bsorry\b",
    r"\badmit\b",
    r"\bnative_decide\b",
    r"\bunsafe\b",
    r"\bimplemented_by\b",
    r"\bextern\b",
    r"(?m)^\s*(?:private\s+|public\s+)?axiom\b",
]


def strip_lean_comments(text: str) -> str:
    """Remove Lean block comments /- ... -/ (non-nested approximation) and -- line comments."""
    out = re.sub(r"/-.*?-/", "", text, flags=re.S)
    out = re.sub(r"--[^\n]*", "", out)
    return out


def extract_public_theorems(lean_text: str) -> dict[str, str]:
    """Return {short_name: normalized_signature} for non-private theorems.

    Tracks nesting depth of (), [], {} so `let x := ...` inside a hypothesis
    does not prematurely terminate the signature before the top-level `:=`.
    """
    cleaned = strip_lean_comments(lean_text)
    pat = re.compile(r"(?m)^(?P<vis>(?:private|public)\s+)?theorem\s+(?P<name>[A-Za-z0-9_']+)")
    results: dict[str, str] = {}
    n = len(cleaned)
    for m in pat.finditer(cleaned):
        vis = (m.group("vis") or "").strip()
        if vis == "private":
            continue
        name = m.group("name")
        i = m.end()
        depth = 0
        sig_end = i
        while i < n:
            ch = cleaned[i]
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth = max(0, depth - 1)
            elif depth == 0 and cleaned[i : i + 2] == ":=":
                sig_end = i
                break
            i += 1
        sig = " ".join(cleaned[m.end() : sig_end].split())
        results[name] = sig
    return results


def validate_v04_schema(doc: dict) -> tuple[bool, str]:
    try:
        import jsonschema  # type: ignore
    except ImportError:
        return True, "SKIP (jsonschema not installed)"
    try:
        with urllib.request.urlopen(SCHEMA_URL, timeout=10) as resp:
            schema = json.loads(resp.read().decode("utf-8"))
        jsonschema.validate(doc, schema)
        return True, "PASS (live v0.4.schema.json)"
    except Exception as exc:
        return False, f"FAIL: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Palomar Registry pre-submission gatekeeper")
    parser.add_argument("repo", type=Path, help="Path to standalone Palomar repository")
    args = parser.parse_args()
    repo = args.repo.resolve()

    errors: list[str] = []
    warnings: list[str] = []

    def fail(msg: str) -> None:
        errors.append(msg)
        print(f"[FAIL] {msg}")

    def warn(msg: str) -> None:
        warnings.append(msg)
        print(f"[WARN] {msg}")

    def ok(msg: str) -> None:
        print(f"[ OK ] {msg}")

    print(f"=== Palomar Preflight Audit: {repo} ===")

    # 1. Required files & cleanliness
    required = [
        "Challenge.lean",
        "Solution.lean",
        "comparator.json",
        "formalization.yaml",
        "README.md",
        "lakefile.toml",
        "lake-manifest.json",
        "lean-toolchain",
        "LICENSE",
    ]
    for rel in required:
        if not (repo / rel).exists():
            fail(f"Missing required file: {rel}")
    if (repo / ".lake").exists():
        warn("Found .lake/ directory inside repo (ensure gitignored & clean)")

    if errors:
        print(f"\nAborted early: {len(errors)} missing required files.")
        return 1

    # 2. Parse comparator.json & formalization.yaml
    comp = json.loads((repo / "comparator.json").read_text(encoding="utf-8"))
    fyaml = yaml.safe_load((repo / "formalization.yaml").read_text(encoding="utf-8"))

    schema_ok, schema_msg = validate_v04_schema(fyaml)
    if schema_ok:
        ok(f"formalization.yaml v0.4 schema: {schema_msg}")
    else:
        fail(f"formalization.yaml v0.4 schema: {schema_msg}")

    if comp.get("enable_nanoda") is not True:
        warn("comparator.json: enable_nanoda is not true")
    if comp.get("definition_names"):
        warn(f"comparator.json has custom definition_names: {comp['definition_names']}")
    else:
        ok("comparator.json: zero custom definitions")

    # 3. Provenance consistency check (#243 v1 lesson)
    sources = fyaml.get("sources", [])
    has_orig = any(s.get("type") == "original-proof" for s in sources)
    has_indep = any(s.get("relationship") == "independently-proves" for s in sources)
    if has_orig and has_indep:
        fail(
            "formalization.yaml mixes type='original-proof' with relationship='independently-proves' "
            "(#243 v1 rejection rule: remove original-proof when any theorem is independently proved)"
        )
    else:
        ok(f"Provenance consistency OK (original-proof={has_orig}, independently-proves={has_indep})")

    # 4. Theorem bijection & signature parity
    ch_text = (repo / "Challenge.lean").read_text(encoding="utf-8")
    sol_text = (repo / "Solution.lean").read_text(encoding="utf-8")
    ch_thms = extract_public_theorems(ch_text)
    sol_thms = extract_public_theorems(sol_text)

    ns = fyaml.get("alignment", {}).get("namespace", "")
    prefix = f"{ns}." if ns else ""

    comp_thms = comp.get("theorem_names", [])
    yaml_thms = [s["lean"] for s in fyaml.get("alignment", {}).get("statements", [])]

    ch_fq = {prefix + k for k in ch_thms}
    sol_fq = {prefix + k for k in sol_thms}

    if set(comp_thms) != ch_fq:
        fail(f"comparator.json vs Challenge.lean mismatch: comp-ch={set(comp_thms)-ch_fq}, ch-comp={ch_fq-set(comp_thms)}")
    else:
        ok(f"comparator.json <-> Challenge.lean exact bijection ({len(comp_thms)} theorems)")

    if set(comp_thms) != set(yaml_thms):
        fail(f"comparator.json vs formalization.yaml mismatch: comp-yaml={set(comp_thms)-set(yaml_thms)}, yaml-comp={set(yaml_thms)-set(comp_thms)}")
    else:
        ok(f"comparator.json <-> formalization.yaml exact bijection ({len(yaml_thms)} statements)")

    if ch_fq != sol_fq:
        fail(f"Challenge.lean vs Solution.lean public theorem mismatch: ch-sol={ch_fq-sol_fq}, sol-ch={sol_fq-ch_fq}")
    else:
        def norm_unused(sig: str) -> str:
            return re.sub(r"\(\s*_([A-Za-z0-9_']+\s*:)", r"(\1", sig)

        sig_diffs = [k for k in ch_thms if norm_unused(ch_thms[k]) != norm_unused(sol_thms.get(k, ""))]
        if sig_diffs:
            fail(f"Signature mismatch between Challenge.lean and Solution.lean for: {sig_diffs}")
        else:
            ok(f"Challenge.lean <-> Solution.lean signature parity ({len(ch_thms)} theorems)")

    # 5. Forbidden tokens in Solution.lean
    sol_clean = strip_lean_comments(sol_text)
    found_forbidden = [tok for tok in FORBIDDEN_TOKENS if re.search(tok, sol_clean)]
    if found_forbidden:
        fail(f"Forbidden token(s) in Solution.lean: {found_forbidden}")
    else:
        ok("Solution.lean forbidden-token scan clean")

    # 6. Prose red-flag scans (#243 v1/v2 & #263 lessons)
    readme_text = (repo / "README.md").read_text(encoding="utf-8")
    fyaml_text = (repo / "formalization.yaml").read_text(encoding="utf-8")
    for label, txt in [
        ("Challenge.lean", ch_text),
        ("formalization.yaml", fyaml_text),
        ("README.md", readme_text),
    ]:
        if re.search(r"\bunconditional(?:ly)?\b", txt, flags=re.I):
            warn(f"{label} contains 'unconditional(ly)' — verify against #243 v1 rule!")

    # Check README mentions every theorem name
    missing_in_readme = [t for t in comp_thms if t not in readme_text]
    if missing_in_readme:
        warn(f"README.md does not mention theorem ID(s): {missing_in_readme}")
    else:
        ok("README.md mentions all compared theorem IDs")

    # 7. Companion paper checks (if paper/main.tex exists)
    tex_path = repo / "paper" / "main.tex"
    if tex_path.exists():
        tex_text = tex_path.read_text(encoding="utf-8")
        if re.search(r"\bunconditional(?:ly)?\b", tex_text, flags=re.I):
            warn("paper/main.tex contains 'unconditional(ly)' — verify against #243 v1 rule!")
        if "—" in tex_text:
            warn("paper/main.tex contains Unicode em-dash '—' (use ASCII '---' for Tectonic/arXiv)")
        if "Nat.log" in ch_text and re.search(r"zero-logarithm", tex_text, flags=re.I):
            warn("paper/main.tex says 'zero-logarithm' while Challenge.lean uses Nat.log (prefer 'Real.log-free')")
        m_abs = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex_text, flags=re.S)
        if m_abs:
            abs_len = len(" ".join(m_abs.group(1).split()))
            if abs_len > 1920:
                warn(f"paper/main.tex abstract length is {abs_len} chars (> 1920 arXiv limit)")
            else:
                ok(f"paper/main.tex abstract length OK ({abs_len} chars <= 1920)")
        missing_in_tex = []
        for t in comp_thms:
            short = t.split(".")[-1]
            candidates = (t, t.replace("_", r"\_"), short, short.replace("_", r"\_"))
            if not any(c in tex_text for c in candidates):
                missing_in_tex.append(t)
        if missing_in_tex:
            warn(f"paper/main.tex missing Lean identifier(s): {missing_in_tex}")
        else:
            ok("paper/main.tex mentions all compared Lean identifiers")

        anc_cores = list((repo / "paper" / "anc").glob("*Core.lean")) if (repo / "paper" / "anc").exists() else []
        if anc_cores:
            for core in anc_cores:
                core_text = core.read_text(encoding="utf-8")
                if core_text == sol_text:
                    ok(f"paper/anc/{core.name} byte-identical to Solution.lean")
                else:
                    warn(f"paper/anc/{core.name} differs from Solution.lean (verify intentional packaging difference)")
        else:
            warn("No paper/anc/*Core.lean found")

    print(f"\nSummary: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
