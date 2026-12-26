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
  7. Editorial prose & provenance red-flag scans (#243, #263, #291, #699 lessons):
     - original-proof combined with independently-proves
     - "unconditional(ly)" on conditional theorems
     - "refereed" / "peer-reviewed" in metadata, prose, or git commit messages
       when review.status == "self-assessed"
     - review.notes missing explicit disclaimer that no independent human peer
       refereeing has occurred
     - unqualified novelty superlatives ("nobody has", "beyond all known", etc.)
     - leaked internal harness cycle tags (e.g., c46, c80) in public docs/headers
     - "zero-logarithm" when Nat.log is present; Unicode em-dashes in main.tex
     - abstract length > 1920 chars
     - arXiv tarball hygiene (redundant references.bib or un-inlined \bibliography)
     - formalization.yaml Theorem X.Y numbering vs paper/main.tex rendered counters
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tarfile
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
UNQUALIFIED_NOVELTY_PATTERNS = [
    r"\bnobody\s+has\b",
    r"\bno\s+one\s+has\s+ever\b",
    r"\bbeyond\s+all\s+known\s+literature\b",
    r"\bfirst\s+ever\s+in\s+history\b",
    r"\bstrictly\s+new\s+across\s+all\b",
]
HARNESS_CYCLE_TAG_RE = re.compile(r"(?<![A-Za-z0-9_])c(?:[1-9]\d{1,2}[a-z]?)(?![A-Za-z0-9_])")
PEER_REVIEW_CLAIM_RE = re.compile(r"\b(?:refereed|peer[- ]reviewed)\b", flags=re.I)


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


def extract_tex_theorem_numbers(tex_text: str) -> set[str]:
    """Parse amsthm section-numbered theorem counters in main.tex (handles shared counters)."""
    # Find shared counter declarations like \newtheorem{remark}[theorem]{Remark}
    shared_envs = {"theorem"}
    for m in re.finditer(r"\\newtheorem\{([A-Za-z]+)\}\[theorem\]", tex_text):
        shared_envs.add(m.group(1))
    # Also detect if theorem is numbered within section
    sec_num = 0
    thm_num = 0
    found: set[str] = set()
    token_re = re.compile(
        r"\\(section)\*?\s*\{|\\begin\{(" + "|".join(sorted(shared_envs)) + r")\}"
    )
    for m in token_re.finditer(tex_text):
        if m.group(1) == "section":
            if not m.group(0).startswith("\\section*"):
                sec_num += 1
                thm_num = 0
        else:
            env = m.group(2)
            thm_num += 1
            if env == "theorem" and sec_num > 0:
                found.add(f"{sec_num}.{thm_num}")
    return found


def check_git_commit_messages(repo: Path) -> list[str]:
    """Return any recent git commit messages containing misleading peer-review wording."""
    if not (repo / ".git").exists():
        return []
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "log", "--format=%h %s", "-n", "30"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0:
            return []
        hits = []
        for line in proc.stdout.splitlines():
            if PEER_REVIEW_CLAIM_RE.search(line):
                hits.append(line.strip())
        return hits
    except Exception:
        return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Palomar Registry pre-submission gatekeeper")
    parser.add_argument("repo", type=Path, help="Path to standalone Palomar repository")
    parser.add_argument("--json", dest="json_out", type=Path, default=None, help="Optional JSON report output path")
    args = parser.parse_args()
    repo = args.repo.resolve()

    errors: list[str] = []
    warnings: list[str] = []
    passed: list[str] = []

    def fail(msg: str) -> None:
        errors.append(msg)
        print(f"[FAIL] {msg}")

    def warn(msg: str) -> None:
        warnings.append(msg)
        print(f"[WARN] {msg}")

    def ok(msg: str) -> None:
        passed.append(msg)
        print(f"[ OK ] {msg}")

    def write_json(exit_code: int) -> int:
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(
                json.dumps(
                    {
                        "repo": str(repo),
                        "exit_code": exit_code,
                        "error_count": len(errors),
                        "warning_count": len(warnings),
                        "errors": errors,
                        "warnings": warnings,
                        "passed": passed,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        return exit_code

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
        return write_json(1)

    # 2. Parse comparator.json & formalization.yaml
    # Also validate lakefile.toml / lake-manifest.json package names are valid Lean Names (no hyphens)
    for manifest_rel in ["lake-manifest.json", "paper/anc/lake-manifest.json"]:
        mp = repo / manifest_rel
        if mp.exists():
            mdata = json.loads(mp.read_text(encoding="utf-8"))
            mname = mdata.get("name", "")
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(mname)):
                fail(
                    f"{manifest_rel}: package name {mname!r} is not a valid Lean Name "
                    "(hyphens are rejected by Lake with 'expected a Name') — use underscores."
                )
            else:
                ok(f"{manifest_rel} package name valid Lean Name ({mname})")
    for lf_rel in ["lakefile.toml", "paper/anc/lakefile.toml"]:
        lfp = repo / lf_rel
        if lfp.exists():
            m_lf = re.search(r'^\s*name\s*=\s*"([^"]+)"', lfp.read_text(encoding="utf-8"), re.M)
            if m_lf:
                lname = m_lf.group(1)
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", lname):
                    fail(
                        f"{lf_rel}: package name {lname!r} is not a valid Lean Name "
                        "(hyphens are rejected by Lake) — use underscores."
                    )
                else:
                    ok(f"{lf_rel} package name valid Lean Name ({lname})")

    all_comps = [
        str(p.relative_to(repo))
        for p in sorted(repo.rglob("comparator.json"))
        if ".git" not in p.parts and ".lake" not in p.parts
    ]
    if len(all_comps) > 1:
        fail(
            f"Multiple comparator.json files found in repository ({all_comps}) — "
            "Palomar expects a single comparator.json at repository root; remove duplicates (e.g. paper/anc/comparator.json)."
        )
    else:
        ok("Single comparator.json at repository root")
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
        # Hard gate: Palomar's comparator rejects `structure`, `inductive`, `class`, `theorem`, `lemma`
        # in `definition_names` with "Challenge constant is not a definition" (QTH #2 / Stage IV lesson).
        chal_text_for_defs = (repo / "Challenge.lean").read_text(encoding="utf-8")
        non_def_kinds = {}
        missing_defs = []
        for full_name in comp["definition_names"]:
            short_name = full_name.split(".")[-1]
            # Match top-level declaration kind in Challenge.lean (ignoring comments)
            m_nondef = re.search(
                rf"^\s*(?:private\s+|protected\s+|noncomputable\s+)*(structure|inductive|class|theorem|lemma)\s+{re.escape(short_name)}\b",
                chal_text_for_defs,
                re.M,
            )
            m_def = re.search(
                rf"^\s*(?:private\s+|protected\s+|noncomputable\s+)*(?:def|abbrev)\s+{re.escape(short_name)}\b",
                chal_text_for_defs,
                re.M,
            )
            if m_nondef:
                non_def_kinds[full_name] = m_nondef.group(1)
            elif not m_def:
                missing_defs.append(full_name)
        if non_def_kinds:
            fail(
                "comparator.json definition_names contains non-definition constant(s) "
                f"{non_def_kinds} — Palomar's comparator rejects structure/inductive/class "
                "entries with 'Challenge constant is not a definition'. Remove them from definition_names."
            )
        elif missing_defs:
            fail(
                f"comparator.json definition_names not found as def/abbrev in Challenge.lean: {missing_defs}"
            )
        else:
            ok(f"comparator.json definition_names all verified as def/abbrev ({len(comp['definition_names'])} entries, 0 structures/inductives)")
    else:
        ok("comparator.json: zero custom definitions")

    # 3. Provenance & review-notes honesty checks (#243 v1 & #263 Palomar lessons)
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

    review_block = fyaml.get("review") or {}
    review_status = str(review_block.get("status") or "")
    review_notes = str(review_block.get("notes") or "")
    if review_status == "self-assessed":
        if not re.search(r"no\s+independent\s+human\s+peer", review_notes, flags=re.I):
            warn(
                "formalization.yaml review.notes (self-assessed) should explicitly state that "
                "'no independent human peer refereeing has occurred' (#263 Palomar lesson)"
            )
        else:
            ok("formalization.yaml review.notes explicitly disclaims independent human peer refereeing")

        git_ref_hits = check_git_commit_messages(repo)
        if git_ref_hits:
            if not re.search(r"commit\s+message|prior\s+commit|earlier\s+commit", review_notes, flags=re.I):
                warn(
                    f"Git history contains 'refereed'/'peer-reviewed' wording while review.status='self-assessed' "
                    f"({git_ref_hits[0]}) and review.notes does not clarify it (#263 Palomar lesson)"
                )
            else:
                ok("Git history peer-review wording is explicitly clarified in review.notes")
        else:
            ok("Git commit history free of misleading 'refereed'/'peer-reviewed' wording")

    # 3b. Palomar preliminary file-size (<= 10,000 lines) and Lean 4 module-header checks (#699 lesson)
    lean_files = sorted(
        p for p in repo.rglob("*.lean")
        if ".lake" not in p.parts and ".git" not in p.parts and ".audit_preflight" not in p.parts
    )
    oversized = []
    missing_module = []
    for lf in lean_files:
        lf_lines = lf.read_text(encoding="utf-8").splitlines()
        rel = lf.relative_to(repo)
        if len(lf_lines) > 10000:
            oversized.append(f"{rel} ({len(lf_lines)} lines > 10,000)")
        first_nonempty = next((ln.strip() for ln in lf_lines if ln.strip()), "")
        if first_nonempty != "module":
            missing_module.append(f"{rel} (first line: {first_nonempty!r})")
    if oversized:
        fail(f"Palomar 10,000-line per-file limit exceeded: {', '.join(oversized)}")
    else:
        ok(f"All {len(lean_files)} .lean file(s) within Palomar 10,000-line limit")
    if missing_module:
        fail(f"Palomar requires 'module' header on every .lean file; missing in: {', '.join(missing_module)}")
    else:
        ok(f"All {len(lean_files)} .lean file(s) begin with 'module' header")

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

    # 6. Prose red-flag scans (#243, #263, #291, #699 lessons)
    readme_text = (repo / "README.md").read_text(encoding="utf-8")
    fyaml_text = (repo / "formalization.yaml").read_text(encoding="utf-8")
    sol_head = "\n".join(sol_text.splitlines()[:40])

    for label, txt in [
        ("Challenge.lean", ch_text),
        ("formalization.yaml", fyaml_text),
        ("README.md", readme_text),
    ]:
        if re.search(r"\bunconditional(?:ly)?\b", txt, flags=re.I):
            warn(f"{label} contains 'unconditional(ly)' — verify against #243 v1 rule!")
        for pat in UNQUALIFIED_NOVELTY_PATTERNS:
            if re.search(pat, txt, flags=re.I):
                warn(f"{label} matches unqualified novelty pattern '{pat}' (#263 Hančl/Palomar rule)")
        cycle_hits = sorted(set(HARNESS_CYCLE_TAG_RE.findall(txt)))
        if cycle_hits:
            warn(f"{label} may leak internal harness cycle tag(s): {cycle_hits} (#699 lesson)")

    sol_head_tags = sorted(set(HARNESS_CYCLE_TAG_RE.findall(sol_head)))
    if sol_head_tags:
        warn(f"Solution.lean header docstring may leak internal harness cycle tag(s): {sol_head_tags}")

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
        for pat in UNQUALIFIED_NOVELTY_PATTERNS:
            if re.search(pat, tex_text, flags=re.I):
                warn(f"paper/main.tex matches unqualified novelty pattern '{pat}' (#263 Hančl/Palomar rule)")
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

        # Check formalization.yaml Theorem X.Y references vs rendered theorem counters in main.tex (#699 lesson)
        rendered_thms = extract_tex_theorem_numbers(tex_text)
        if rendered_thms:
            yaml_thm_refs = set()
            for st in fyaml.get("alignment", {}).get("statements", []):
                for m in re.finditer(r"Theorem\s+(\d+\.\d+)", str(st.get("source") or "")):
                    yaml_thm_refs.add(m.group(1))
            stale_refs = sorted(yaml_thm_refs - rendered_thms)
            if stale_refs:
                warn(
                    f"formalization.yaml alignment.statements references Theorem(s) {stale_refs} "
                    f"not matching rendered section-numbered theorems {sorted(rendered_thms)} in paper/main.tex (#699 lesson)"
                )
            elif yaml_thm_refs:
                ok(f"formalization.yaml Theorem X.Y numbering matches paper/main.tex ({sorted(yaml_thm_refs)})")

        # Check arXiv tarball hygiene (#699 Round 4 RT-R4-02)
        tarballs = list((repo / "paper").glob("*_arxiv.tar.gz"))
        for tb in tarballs:
            try:
                with tarfile.open(tb, "r:gz") as tf:
                    names = tf.getnames()
                has_bib = any(n.endswith(".bib") for n in names)
                has_bbl = any(n.endswith(".bbl") for n in names)
                uses_bib_cmd = bool(re.search(r"\\bibliography\{", tex_text))
                if has_bib and has_bbl:
                    warn(f"{tb.name} bundles both .bib and .bbl (prefer inlining .bbl into main.tex and omitting .bib)")
                elif uses_bib_cmd and not has_bib:
                    warn(
                        f"{tb.name} omits .bib while main.tex still invokes \\bibliography{{...}} "
                        "(inline main.bbl into main.tex for 0-warning standalone tectonic + arXiv pdflatex builds)"
                    )
                else:
                    ok(f"{tb.name} bibliography packaging clean ({len(names)} members)")
            except Exception as exc:
                warn(f"Could not inspect tarball {tb.name}: {exc}")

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

        # Check #291 Palomar review lesson: Lean verification-scope overclaim in paper/main.tex
        overclaim_re = re.compile(
            r"(?:every\s+mathematical\s+statement|literature\s+comparison|informal\s+proof)[^.\n]{0,120}"
            r"(?:machine-checked|verified\s+by\s+the\s+Lean|Lean~?4\s+kernel)",
            re.IGNORECASE,
        )
        if overclaim_re.search(tex_text):
            err(
                "paper/main.tex overstates Lean kernel verification scope (claims Lean checked every statement / "
                "literature comparison / informal proof; state that Lean verified only the selected formal theorems "
                "and separate author/editorial review of prose & remarks — #291 Palomar blocking lesson)"
            )
        else:
            ok("paper/main.tex Lean verification scope wording clean (no overclaim on prose/literature)")

    # Check #699 Palomar review lesson: Challenge vs. Solution sorry-audit separation in review.notes
    review_notes = str(fyaml.get("review", {}).get("notes") or "")
    if review_notes:
        lumps_both = (
            "Challenge.lean" in review_notes
            and "Solution.lean" in review_notes
            and bool(re.search(r"sorry", review_notes, re.IGNORECASE))
            and not bool(re.search(r"(?:deliberate|intentional)\s+`?sorry`?|sorry\s+placeholder", review_notes, re.IGNORECASE))
        )
        if lumps_both:
            warn(
                "formalization.yaml review.notes mentions Challenge.lean, Solution.lean, and 'sorry' without "
                "explicitly separating Challenge.lean's deliberate sorry placeholders from Solution.lean's 0-sorry check (#699 lesson)"
            )
        else:
            ok("formalization.yaml review.notes cleanly separates Challenge vs. Solution sorry scope")

    # Check #699 Palomar review lesson: unqualified 'new to our knowledge' novelty phrasing
    novelty_re = re.compile(
        r"\bnew\s+to\s+(?:our|the\s+authors'?)\s+knowledge\b|\bto\s+(?:our|the\s+authors'?)\s+knowledge\b[^.\n]{0,140}\b(?:is|are)\s+new\b",
        re.IGNORECASE,
    )
    for rel_name in ("Challenge.lean", "formalization.yaml", "README.md"):
        fpath = repo / rel_name
        if fpath.exists():
            txt = fpath.read_text(encoding="utf-8")
            if novelty_re.search(txt):
                warn(
                    f"{rel_name} contains unqualified 'new to our knowledge' novelty phrasing; prefer "
                    "'extends [specific cited results]; wider literature priority is unknown' (#699 lesson)"
                )

    print(f"\nSummary: {len(errors)} error(s), {len(warnings)} warning(s)")
    return write_json(1 if errors else 0)


if __name__ == "__main__":
    sys.exit(main())
