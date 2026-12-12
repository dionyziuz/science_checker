"""
Palomar Registry Adversarial Red-Team Workflow (v1.0) — 5-Phase Hostile Editorial Gatekeeper.

Mirrors Palomar Registry's automated editorial & mechanical review (Lean comparator +
codex:gpt-6.2-sol) using blinded parallel specialists, a hostile Red-Team adjudicator,
and an exhaustive fact-checked final report — modeled on `arxiv_audit_workflow.py`.

Run via Antigravity's `run_workflow` tool:
  run_workflow(
      ScriptPath="/home/sysadmin/Documents/github/science_checker/scripts/palomar_audit_workflow.py",
      Description="Full 5-phase Palomar Registry adversarial Red-Team audit",
      Args={
          "repo_path": "/abs/path/to/<problem>-palomar",
          "output_report_path": "/abs/path/to/Palomar_Audit_Report.md",
          "run_lean_check": True,       # live Lean 4 -DwarningAsError=true + #print axioms via validator cache
          "redteam_model": "inherit",   # or "pro"
      },
  )
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

SKILL_ROOT = Path("/home/sysadmin/Documents/github/science_checker")
VENV_PYTHON = SKILL_ROOT / ".venv" / "bin" / "python3"
PREFLIGHT_SCRIPT = SKILL_ROOT / "scripts" / "palomar_preflight.py"
PALOMAR_SKILL_PATH = SKILL_ROOT / "skills" / "palomar-submission" / "SKILL.md"
VALIDATOR_ROOT = Path("/home/sysadmin/.cache/conjectures/verifier/conjectures-validator")

wf_args = globals().get("args") or {}
raw_repo = wf_args.get("repo_path") or wf_args.get("target_path")
if not raw_repo:
    raise ValueError("Missing required workflow argument: Args={'repo_path': '/abs/path/to/<problem>-palomar'}")

repo_path = Path(raw_repo).resolve()
if not repo_path.is_dir():
    raise FileNotFoundError(f"repo_path does not exist or is not a directory: {repo_path}")

run_lean_check = bool(wf_args.get("run_lean_check", True))
redteam_model = str(wf_args.get("redteam_model") or "inherit")
run_stamp = f"{time.strftime('%Y%m%d_%H%M%S')}_{os.getpid()}"

output_report_path = Path(
    wf_args.get("output_report_path")
    or (repo_path.parent / f"Palomar_Audit_Report_{repo_path.name}.md")
).resolve()

artifacts_root = Path(
    wf_args.get("artifacts_dir")
    or (output_report_path.parent / f"palomar_audit_artifacts_{repo_path.name}_{run_stamp}")
).resolve()

stage1_dir = artifacts_root / "stage1"
verify_dir = artifacts_root / "verify"
redteam_dir = artifacts_root / "redteam"
draft_dir = artifacts_root / "draft"
factcheck_dir = artifacts_root / "factcheck"

for d in (artifacts_root, stage1_dir, verify_dir, redteam_dir, draft_dir, factcheck_dir):
    d.mkdir(parents=True, exist_ok=True)

GUARDRAIL_HEADER = f"""SYSTEM GUARDRAILS (MANDATORY):
1. NEVER run unconstrained recursive scans (`find .`, `grep -r`, `du -sh`) across `/home/sysadmin`, `/home/sysadmin/Documents/github`, or `/home/sysadmin/.gemini`. Scope strictly to `{repo_path}` and `{artifacts_root}`.
2. NEVER modify any file inside `{repo_path}` (read-only audit!). Write all scripts/outputs inside `{artifacts_root}` (or your conversation scratch directory).
3. NEVER run `lake build` inside `{repo_path}` (it would trigger a full Mathlib rebuild).
4. Ground every claim in concrete file paths, exact line numbers, verbatim quotes, and executed Python checks."""


def _copy_if_redirected(expected_path: Path, reported_path: str | None) -> bool:
    """Handle subagent brain-sandbox path redirection gracefully."""
    if expected_path.exists():
        return True
    if reported_path:
        src = Path(reported_path)
        if src.exists() and src.is_file():
            expected_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, expected_path)
            return True
    return False


# ---------------------------------------------------------------------------
# PHASE 1: Deterministic Palomar Preflight + Live Lean Kernel & Axiom Check
# ---------------------------------------------------------------------------
phase("Phase 1: Deterministic Preflight, Live Lean Compilation & Axiom Harvest")
log(f"Auditing Palomar repository: {repo_path}")
log(f"Persistent artifacts directory: {artifacts_root}")

preflight_json_path = stage1_dir / "palomar_preflight.json"
py_bin = str(VENV_PYTHON if VENV_PYTHON.exists() else "python3")
pf_proc = subprocess.run(
    [py_bin, str(PREFLIGHT_SCRIPT), str(repo_path), "--json", str(preflight_json_path)],
    capture_output=True,
    text=True,
    timeout=120,
)
(stage1_dir / "palomar_preflight.txt").write_text(pf_proc.stdout + "\n" + pf_proc.stderr, encoding="utf-8")
pf_data = json.loads(preflight_json_path.read_text(encoding="utf-8")) if preflight_json_path.exists() else {
    "exit_code": pf_proc.returncode,
    "error_count": 1,
    "warning_count": 0,
    "errors": [pf_proc.stderr or pf_proc.stdout],
    "warnings": [],
    "passed": [],
}

# Capture git log (last 25 commits) for provenance auditing
git_log_text = ""
if (repo_path / ".git").exists():
    gl = subprocess.run(
        ["git", "-C", str(repo_path), "log", "--format=%H %ai %s", "-n", "25"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    git_log_text = gl.stdout.strip()
(stage1_dir / "git_log.txt").write_text(git_log_text, encoding="utf-8")

# Live Lean 4 compilation + #print axioms via precompiled validator cache
lean_live: dict = {
    "executed": False,
    "solution_exit_code": None,
    "solution_output": "",
    "axioms_exit_code": None,
    "axioms_by_theorem": {},
    "nonstandard_axioms_found": [],
}

comp_path = repo_path / "comparator.json"
sol_path = repo_path / "Solution.lean"
comp_data = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.exists() else {}
theorem_names = comp_data.get("theorem_names", [])
permitted_axioms = set(comp_data.get("permitted_axioms", ["propext", "Quot.sound", "Classical.choice"]))

if run_lean_check and sol_path.exists() and (VALIDATOR_ROOT / ".elan" / "bin" / "lake").exists():
    lean_live["executed"] = True
    env = os.environ.copy()
    env["ELAN_HOME"] = str(VALIDATOR_ROOT / ".elan")
    lake_bin = str(VALIDATOR_ROOT / ".elan" / "bin" / "lake")

    log("Running live Lean 4 -DwarningAsError=true verification on Solution.lean ...")
    sol_proc = subprocess.run(
        [lake_bin, f"--dir={VALIDATOR_ROOT}", "env", "lean", "-DwarningAsError=true", str(sol_path)],
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    lean_live["solution_exit_code"] = sol_proc.returncode
    lean_live["solution_output"] = (sol_proc.stdout + "\n" + sol_proc.stderr).strip()[:4000]

    # Run #print axioms in a temporary copy appending #print axioms lines (never mutates repo_path)
    if sol_proc.returncode == 0 and theorem_names:
        log(f"Harvesting live #print axioms for {len(theorem_names)} compared theorems ...")
        with tempfile.NamedTemporaryFile("w", suffix=".lean", delete=False, encoding="utf-8") as tf:
            tmp_lean = Path(tf.name)
            tf.write(sol_path.read_text(encoding="utf-8"))
            tf.write("\n\n-- Automated axiom audit\n")
            for tname in theorem_names:
                tf.write(f"#print axioms {tname}\n")
        try:
            ax_proc = subprocess.run(
                [lake_bin, f"--dir={VALIDATOR_ROOT}", "env", "lean", str(tmp_lean)],
                capture_output=True,
                text=True,
                env=env,
                timeout=300,
            )
            lean_live["axioms_exit_code"] = ax_proc.returncode
            combined = ax_proc.stdout + "\n" + ax_proc.stderr
            for m in re.finditer(r"'([^']+)'\s+depends on axioms:\s*\[([^\]]*)\]", combined):
                tname = m.group(1)
                axs = [a.strip() for a in m.group(2).split(",") if a.strip()]
                lean_live["axioms_by_theorem"][tname] = axs
                extra = [a for a in axs if a not in permitted_axioms]
                if extra:
                    lean_live["nonstandard_axioms_found"].append({"theorem": tname, "extra": extra})
            for m in re.finditer(r"'([^']+)'\s+does not depend on any axioms", combined):
                lean_live["axioms_by_theorem"][m.group(1)] = []
        finally:
            tmp_lean.unlink(missing_ok=True)

lean_live_path = stage1_dir / "lean_live_check.json"
lean_live_path.write_text(json.dumps(lean_live, indent=2), encoding="utf-8")

log(
    f"Phase 1 complete: preflight errors={pf_data.get('error_count')}, warnings={pf_data.get('warning_count')} | "
    f"live Lean exit={lean_live['solution_exit_code']}, axioms audited={len(lean_live['axioms_by_theorem'])}/{len(theorem_names)}, "
    f"nonstandard axioms={len(lean_live['nonstandard_axioms_found'])}"
)

# ---------------------------------------------------------------------------
# PHASE 2: 4 Parallel Blinded Palomar Editorial & Mathematical Specialists
# ---------------------------------------------------------------------------
phase("Phase 2: 4 Parallel Blinded Palomar Specialists")

SPECIALIST_SCHEMA = {
    "type": "object",
    "properties": {
        "specialist_name": {"type": "string"},
        "checks_executed_count": {"type": "integer"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "severity": {"type": "string", "enum": ["BLOCKING", "NON_BLOCKING", "WARNING"]},
                    "category": {"type": "string"},
                    "location": {"type": "string"},
                    "verbatim_quote": {"type": "string"},
                    "diagnosis": {"type": "string"},
                    "evidence": {"type": "string"},
                    "recommended_fix": {"type": "string"},
                },
                "required": ["id", "severity", "category", "location", "diagnosis", "recommended_fix"],
            },
        },
        "witness_or_check_table": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["specialist_name", "checks_executed_count", "findings", "summary"],
}

s1_prompt = f"""You are Palomar Specialist 1: **Statement Fidelity, Vacuity & Quantifier Fuzzer**.
{GUARDRAIL_HEADER}

Read `{repo_path}/Challenge.lean`, `{repo_path}/comparator.json`, `{PALOMAR_SKILL_PATH}`, and `{stage1_dir}/palomar_preflight.json`.
Your mission is to break the Lean statements themselves BEFORE Palomar's reviewer sees them:
1. **MANDATORY NON-VACUITY WITNESS CHECK (catches `False → P` traps like Erdős #291 RT3-01):**
   For EVERY theorem in `Challenge.lean` that carries conditional hypotheses `H → P`, write and run a Python script (`{verify_dir}/s1_vacuity_fuzz.py`) that constructs a concrete numerical witness satisfying ALL hypotheses `H` simultaneously (or proves/flags why `H` may be unsatisfiable / vacuous!).
2. **Degenerate Implication / Rigidity-vs-Irrationality Audit (#243 v2 lesson):**
   For every theorem of shape `H → Rational → Property`, test whether any sequence/object actually satisfies `H ∧ Property`. If `H` contradicts `Property`, flag if prose mislabels it as a "rigidity theorem" instead of an irrationality criterion.
3. **Lean Type & Totalization Edge Cases:**
   Check EVERY theorem in `Challenge.lean` for:
   - Missing positivity / zero-edge guardrails (`0 < a n`, `1 ≤ n` in existential `∃ n, ...` so `n = 0` cannot be a trivial witness, `0 < p ∧ 0 < q`, `1 / 0 = 0` division-by-zero totalization).
   - `Nat` truncated subtraction (`a - b = 0` when `a < b`) inside hypotheses or conclusions.
   - Quantifier order swaps (`∀ ε > 0, ∃ N` vs `∃ N, ∀ ε > 0`, `∃ α` vs `∀ α`, `∀ n` vs `∀ᶠ n`).
   - Exact boundary behavior on every `"iff"` or parameter-interval theorem (test exact boundary endpoints in Python!).
   - Pure-Mathlib faithfulness: confirm every Lean signature genuinely captures the claimed classical theorem without weakening or smuggling.

Save your JSON check log to `{verify_dir}/s1_checks.json` (or your scratch dir) and call `finish`."""

s2_prompt = f"""You are Palomar Specialist 2: **4-Surface Hypothesis Parity & Domain-Adjective Auditor**.
{GUARDRAIL_HEADER}

Palomar's automated editorial reviewer (`codex:gpt-6.2-sol`) audits ALL FOUR surfaces independently and rejects submissions when ANY surface drops a hypothesis, misstates a quantifier, or uses an overbroad label.
Read ALL FOUR surfaces in `{repo_path}`:
  Surface A: `Challenge.lean` (module docstring AND every per-theorem docstring)
  Surface B: `formalization.yaml` (`project.description`, `status.scope`, `fidelity.divergences`, AND every single `alignment.statements[].source` and `.note`)
  Surface C: `README.md` (overview, scope disclaimer, theorem table/list)
  Surface D: `paper/main.tex` (if present: Abstract, Intro, Theorem statements, Table of Lean declarations, Open Core)
Also inspect `{stage1_dir}/palomar_preflight.json`.

Execute a systematic theorem-by-theorem cross-check across all 4 surfaces:
1. **Missing Hypotheses:** Does EVERY surface carry EVERY non-trivial hypothesis present in `Challenge.lean` (positivity, bounds, threshold constants, `∀ n` vs `∀ᶠ n`, `Nat.log` vs `Real.log`, `m/k ≤ 1/2`, etc.)?
2. **Domain-Adjective Precision (#263 Palomar lesson):** Check every descriptive label (`"sub-Sylvester"`, `"monotone"`, `"regularly decaying"`, `"unconditional"`, `"zero-logarithm"`, `"sharp"`, `"optimal"`, `"all"`) against the actual Lean hypotheses. Flag any label that excludes valid inputs allowed by the Lean theorem (e.g., oscillating sequences) or overstates the Lean theorem.
3. **Numbering & Identifier Parity (#699 lesson):** Verify every `Theorem X.Y(z)` reference in `formalization.yaml` `alignment.statements[].source` and `README.md` matches the ACTUAL compiled/rendered theorem numbering in `paper/main.tex` (accounting for shared `amsthm` counters like `Remark` or `Conjecture`!).
4. **Leaked Internal Harness Artifacts:** Flag any internal cycle tags (`c46`, `c80`, etc.), stale line counts, or internal jargon in public docs/headers.
5. **Sum/Mean vs. Pointwise Bound Fidelity (#291 Palomar blocking lesson):** For EVERY `Challenge.lean` theorem bounding a `Finset.sum` (`∑`) over a dyadic block or interval (e.g., `2^j ≤ n < 2^(j+1)`), verify that `formalization.yaml` (`project.description`, `alignment.statements[].note`) and `README.md` explicitly state **"the mean of f(n) over [block] is at most ..."** or **"sum over [block]"** — NEVER write a bare pointwise inequality `f(n) <= ...` that reads as holding for each individual `n`.
6. **Effective Non-Vacuous Domain Parity (#699 Palomar warning lesson):** Check whether any parameter range advertised in `formalization.yaml` / `README.md` (e.g., `m < k` for Farey centers) is partially rendered vacuous by other hypotheses (e.g., `2j + 2 ≤ n` forcing `m/k ∈ (0, 1/2]`). Require the prose abstract and README to state the **effective non-vacuous domain** matching `paper/main.tex` (the Lean quantifier itself can remain unchanged).

Run a verification script in Python if helpful and call `finish` with exact file/line locations and verbatim quotes."""

s3_prompt = f"""You are Palomar Specialist 3: **Provenance, Review-Honesty & Literature Priority Referee**.
{GUARDRAIL_HEADER}

Read `{repo_path}/formalization.yaml`, `{repo_path}/README.md`, `{repo_path}/Challenge.lean`, `{repo_path}/paper/main.tex` (if present), `{stage1_dir}/git_log.txt`, and `{PALOMAR_SKILL_PATH}`.
Your mission is to audit provenance, novelty calibration, and review honesty with extreme skepticism (like Palomar's `codex:gpt-6.2-sol`):
1. **`original-proof` vs `independently-proves` (#243 v1 lesson):**
   Verify whether ANY compared theorem in `comparator.json` is already proved or immediately implied by prior literature, preprints, or existing Palomar entries. Use web search if available to check domain-specialist literature (e.g., Hančl & coauthors for irrationality sequences, EEES 1978 for binomial rough parts, Erdős–Straus 1964, Wu–Chen / Carofiglio–Cherubini–Gambini for harmonic numbers). If even ONE theorem is already known or trivially implied, `type: "original-proof"` MUST NOT be used, and the prior work MUST be marked `relationship: "independently-proves"` (or the boundary between classical subcases and genuinely new subcases must be stated with surgical precision).
2. **Classical vs. New Subcase Separation (#263 & #699 Palomar lessons):**
   For every general theorem, check whether some subcases fall inside classical criteria (e.g., bounded-product Erdős–Straus cases, EEES 1978, or Price's subcases on Bloom #699) while other subcases go beyond them. Verify that `formalization.yaml`, `README.md`, `Challenge.lean`, and `paper/main.tex` explicitly state that split relative to the specific cited references and mark **wider literature priority as unknown** (avoid unqualified `"new to our knowledge"` unless an exhaustive literature search is documented).
3. **Review-Provenance Honesty, Verification-Scope Precision & Git History Audit (#263, #291, #699 Palomar lessons):**
   Inspect `formalization.yaml` `review.status`, `review.reviewers`, `review.notes`, `paper/main.tex` Acknowledgements, AND `{stage1_dir}/git_log.txt`:
   - **Verification-Scope Overclaim (#291 blocking lesson):** Flag any sentence in `paper/main.tex` (especially Acknowledgements/Intro) claiming Lean's kernel checked *"every mathematical statement, literature comparison, and proof in this manuscript"* or unformalized remarks. Require explicit separation: Lean verified the N selected formal theorems and their proofs; literature comparisons, informal prose proofs, and unformalized remarks were author/editorially reviewed.
   - **Challenge vs. Solution `sorry`-Audit Separation (#699 lesson):** In `review.notes`, never lump `Challenge.lean` and `Solution.lean` into a single `"zero sorry"` claim (since `Challenge.lean` deliberately uses `sorry` placeholders). Require separating `(a)` `Challenge.lean` statement/type audit from `(b)` `Solution.lean` zero-`sorry` / `-DwarningAsError=true` kernel audit.
   - If `review.status == "self-assessed"`, does `review.notes` clearly separate manual author Lean audit vs. automated LLM-assisted checks AND explicitly state that **no independent human peer refereeing has occurred**?
   - Do any commit messages in `git_log.txt` say `"refereed"` or `"peer-reviewed"` without clarification in `review.notes`?
4. **Third-Party Code & License Attribution:**
   Scan `Solution.lean` headers and `formalization.yaml` `related_formalizations[]` / `sources[]` for any adapted/vendored code (e.g. `PrimeNumberTheoremAnd`, Apache-2.0, MIT Palomar entries) and verify exact commit SHAs, licenses (`LICENSE-APACHE-2.0` if applicable), and transparent scope of what was copied vs. original.

Call `finish` with every finding backed by exact locations and verbatim quotes."""

s4_prompt = f"""You are Palomar Specialist 4: **Lean Kernel Hygiene, Dead-Code & Standalone Packaging Auditor**.
{GUARDRAIL_HEADER}

Read `{stage1_dir}/palomar_preflight.json`, `{stage1_dir}/lean_live_check.json`, `{repo_path}/comparator.json`, `{repo_path}/lakefile.toml`, `{repo_path}/lake-manifest.json`, `{repo_path}/lean-toolchain`, `{repo_path}/Challenge.lean`, and `{repo_path}/Solution.lean` (plus `paper/` if present).

Write and execute a Python inspection script (`{verify_dir}/s4_packaging_audit.py`) checking ALL of the following:
1. **Live Kernel & Axiom Audit:** Inspect `{stage1_dir}/lean_live_check.json`. Confirm `solution_exit_code == 0`, every single theorem in `comparator.json` was axiom-checked, and `nonstandard_axioms_found == []`.
2. **Dead-Code Reachability (BFS on `Solution.lean`, #699 RT-R4-06 lesson):**
   Parse all declarations in `Solution.lean` and run BFS reachability starting from the compared public theorems in `comparator.json`. Report any unreachable private dead-code declarations (count + total lines) and any stray non-private helper declarations outside the compared theorem list.
3. **Zero Custom Definitions & Clean Toolchain:**
   Verify `comparator.json` has `"definition_names": []`, `"enable_nanoda": true`, `Challenge.lean` defines no custom `def`/`structure`/`abbrev`, and check whether `lean-toolchain` pins a release candidate (`-rc`) vs stable release (flag `-rc` as `NON_BLOCKING` / `WARNING` archival note).
4. **Companion Paper & Tarball Clean-Room Build (`paper/`, #699 RT-R4-02 lesson):**
   If `{repo_path}/paper/` exists:
   - Check `Solution.lean == paper/anc/*Core.lean` byte-for-byte SHA-256 parity.
   - Check if `paper/*_arxiv.tar.gz` exists: extract it to a temp dir inside `{verify_dir}/cleanroom_tarball` and run `/home/sysadmin/.local/bin/tectonic main.tex` (if installed). Flag ANY errors, undefined citations `[?]`, or overfull `\\hbox` warnings!
   - Check that no stray `.lake/`, `.audit_preflight/`, `.py`, or self-audit `.md` scratch files pollute `{repo_path}` or the tarball.
   - Check `paper/main.tex` line-count claims about `anc/*Core.lean` against the actual line count of `Solution.lean`.

Call `finish` with exact counts, hashes, and findings."""

specialist_jobs = [
    {"role": "Palomar Specialist 1: Statement Fidelity, Vacuity & Quantifier Fuzzer", "prompt": s1_prompt},
    {"role": "Palomar Specialist 2: 4-Surface Hypothesis Parity & Adjective Auditor", "prompt": s2_prompt},
    {"role": "Palomar Specialist 3: Provenance, Review-Honesty & Literature Referee", "prompt": s3_prompt},
    {"role": "Palomar Specialist 4: Lean Hygiene, Dead-Code & Packaging Auditor", "prompt": s4_prompt},
]

s1_res, s2_res, s3_res, s4_res = await parallel(
    specialist_jobs,
    lambda job: agent(role=job["role"], schema=SPECIALIST_SCHEMA, prompt=job["prompt"]),
)

stage2_bundle = {
    "specialist_1_fidelity_vacuity": s1_res,
    "specialist_2_four_surface_parity": s2_res,
    "specialist_3_provenance_literature": s3_res,
    "specialist_4_lean_packaging": s4_res,
}
stage2_bundle_path = artifacts_root / "stage2_specialist_outputs.json"
stage2_bundle_path.write_text(json.dumps(stage2_bundle, indent=2), encoding="utf-8")

total_p2_findings = sum(len(r.get("findings", [])) for r in stage2_bundle.values())
zero_findings_red_flag = (total_p2_findings == 0)
for r in stage2_bundle.values():
    log(f"[{r['specialist_name']}] {r['checks_executed_count']} check(s), {len(r['findings'])} finding(s).")

# ---------------------------------------------------------------------------
# PHASE 3: Hostile Palomar Editorial Red-Team (codex:gpt-6.2-sol Simulator)
# ---------------------------------------------------------------------------
phase("Phase 3: Hostile Palomar Editorial Red-Team (codex:gpt-6.2-sol Simulator)")

REDTEAM_SCHEMA = {
    "type": "object",
    "properties": {
        "overall_verdict": {"type": "string", "enum": ["ACCEPT_FIRST_SHOT", "REVISE_BEFORE_SUBMIT", "DO_NOT_SUBMIT"]},
        "verified_counts": {
            "type": "object",
            "properties": {
                "BLOCKING": {"type": "integer"},
                "NON_BLOCKING": {"type": "integer"},
                "WARNING": {"type": "integer"},
            },
            "required": ["BLOCKING", "NON_BLOCKING", "WARNING"],
        },
        "independent_checks_run": {"type": "integer"},
        "verified_findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "severity": {"type": "string", "enum": ["BLOCKING", "NON_BLOCKING", "WARNING"]},
                    "source": {"type": "string"},
                    "location": {"type": "string"},
                    "verbatim_quote": {"type": "string"},
                    "diagnosis": {"type": "string"},
                    "concrete_fix": {"type": "string"},
                },
                "required": ["id", "severity", "location", "diagnosis", "concrete_fix"],
            },
        },
        "rejected_false_positives": {"type": "array", "items": {"type": "string"}},
        "newly_discovered_blockers": {"type": "array", "items": {"type": "string"}},
        "palomar_reviewer_narrative": {"type": "string"},
    },
    "required": [
        "overall_verdict",
        "verified_counts",
        "independent_checks_run",
        "verified_findings",
        "rejected_false_positives",
        "newly_discovered_blockers",
        "palomar_reviewer_narrative",
    ],
}

zero_flag_note = (
    "\nZERO-FINDINGS RED-FLAG TRIGGERED: Phase 2 reported 0 findings! Treat this as suspicious. "
    "You MUST independently re-audit (1) non-vacuity of at least 3 theorems in Python, (2) 4-surface hypothesis parity, "
    "(3) formalization.yaml provenance & review.notes + git log, (4) novelty claims vs specialist literature, and "
    "(5) tarball standalone compilation."
    if zero_findings_red_flag
    else ""
)

redteam_prompt = f"""You are the **Hostile Palomar Registry Editorial Red-Team Reviewer** (simulating Palomar's `codex:gpt-6.2-sol` reviewer).
{GUARDRAIL_HEADER}
{zero_flag_note}

Your job is to **TRY TO REJECT** `{repo_path}` before the author submits it to Palomar Registry!
Read:
- `{repo_path}/Challenge.lean`
- `{repo_path}/formalization.yaml`
- `{repo_path}/README.md`
- `{repo_path}/comparator.json`
- `{repo_path}/paper/main.tex` (if present)
- `{stage1_dir}/palomar_preflight.json`
- `{stage1_dir}/lean_live_check.json`
- `{stage1_dir}/git_log.txt`
- `{stage2_bundle_path}`
- `{PALOMAR_SKILL_PATH}`

MANDATORY HOSTILE RED-TEAM PROTOCOL:
1. **Adjudicate Every Phase 2 Finding:** Independently verify each finding against the actual files in `{repo_path}`. Promote missed blockers to `BLOCKING`, downgrade nitpicks to `NON_BLOCKING` / `WARNING`, and discard genuine false positives into `rejected_false_positives`.
2. **Independent Python Verification (minimum 3 checks):** Write and run `{redteam_dir}/rt_verify.py` performing independent checks (distinct from Phase 2) on the highest-risk theorems: test concrete non-vacuity witnesses, edge-case boundaries (`0`, `1`, `n = 2j`, rational endpoints), rendered LaTeX theorem numbering, and tarball build.
3. **Palomar Rejection Criteria Check:** Apply the exact bar Palomar's `codex:gpt-6.2-sol` enforces:
   - Any vacuous theorem (`False → P`) or degenerate mischaracterization → **BLOCKING**
   - Any missing hypothesis / quantifier mismatch across the 4 surfaces → **BLOCKING**
   - Any `original-proof` / `independently-proves` contradiction, overclaimed novelty, or misleading `"refereed"` / `review.notes` wording → **BLOCKING**
   - Any Lean compilation failure, non-standard axiom, forbidden token, or signature mismatch → **BLOCKING**
   - Minor dead code, RC toolchain pinning, or optional prose polish → **NON_BLOCKING** or **WARNING**
4. **Verdict Rule:**
   - `ACCEPT_FIRST_SHOT` ONLY IF `BLOCKING == 0` AND live Lean check passed (or cleanly verified) AND zero high-risk provenance/parity gaps remain.
   - `REVISE_BEFORE_SUBMIT` if `BLOCKING >= 1` (fixable metadata/prose/statement defects).
   - `DO_NOT_SUBMIT` if fundamental soundness/vacuity/compilation failures exist.

Write your adjudicated JSON to `{redteam_dir}/stage3_redteam_verified.json` and call `finish`."""

redteam_result = await agent(
    role="Phase 3: Hostile Palomar Editorial Red-Team Reviewer",
    model=redteam_model,
    schema=REDTEAM_SCHEMA,
    prompt=redteam_prompt,
)

stage3_bundle_path = redteam_dir / "stage3_redteam_verified.json"
stage3_bundle_path.write_text(json.dumps(redteam_result, indent=2), encoding="utf-8")

vc = redteam_result["verified_counts"]
log(
    f"Phase 3 Red-Team Verdict: {redteam_result['overall_verdict']} | "
    f"BLOCKING={vc['BLOCKING']}, NON_BLOCKING={vc['NON_BLOCKING']}, WARNING={vc['WARNING']} | "
    f"Independent Checks={redteam_result['independent_checks_run']}, Newly Discovered={len(redteam_result['newly_discovered_blockers'])}"
)

# ---------------------------------------------------------------------------
# PHASE 4: Lead Palomar Gatekeeper Report Synthesis
# ---------------------------------------------------------------------------
phase("Phase 4: Lead Palomar Gatekeeper Report Synthesis")

draft_report_path = draft_dir / f"Palomar_Audit_Report_{repo_path.name}_draft.md"

DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "draft_written_to": {"type": "string"},
        "executive_summary": {"type": "string"},
    },
    "required": ["draft_written_to", "executive_summary"],
}

draft_result = await agent(
    role="Phase 4: Lead Palomar Gatekeeper Synthesizer",
    schema=DRAFT_SCHEMA,
    prompt=f"""You are the Lead Palomar Gatekeeper Synthesizer.
{GUARDRAIL_HEADER}

Read `{stage1_dir}/palomar_preflight.json`, `{stage1_dir}/lean_live_check.json`, `{stage2_bundle_path}`, and `{stage3_bundle_path}`.
Write a crisp, forensic, publication-grade **Palomar Pre-Submission Red-Team Report** to `{draft_report_path}` using `write_file` (`Overwrite=True`), containing:
1. **Executive Palomar Verdict Box:** `ACCEPT_FIRST_SHOT` / `REVISE_BEFORE_SUBMIT` / `DO_NOT_SUBMIT`, exact counts (`BLOCKING`, `NON_BLOCKING`, `WARNING`), live Lean 4 & `#print axioms` status, and candid one-paragraph answer to *"Will this pass Palomar's `codex:gpt-6.2-sol` review on the first shot?"*
2. **Section 1 — Blocking Findings (Must Fix Before Pushing/Submitting):** Every `BLOCKING` finding with exact file path, line numbers, verbatim quote, evidence, and concrete copy-paste repair.
3. **Section 2 — 4-Surface Hypothesis Parity Matrix:** Theorem-by-theorem table across `Challenge.lean`, `formalization.yaml`, `README.md`, and `paper/main.tex`.
4. **Section 3 — Non-Vacuity & Edge-Case Witness Ledger:** Table showing the concrete witness / edge check executed for every compared theorem.
5. **Section 4 — Provenance, Review Honesty & Literature Calibration Audit:** Verdict on `original-proof` vs `independently-proves`, classical vs. new subcase separation, `review.notes` & `git log` hygiene, and third-party attribution.
6. **Section 5 — Lean Kernel, Dead-Code & Standalone Packaging Summary:** Live exit code, exact axioms per theorem, BFS dead-code count, `anc/*Core.lean` parity, and tarball build status.
7. **Section 6 — Non-Blocking Polish & Warnings** + **Appendix: Reproducible Artifacts** (`{artifacts_root}`).

NEVER invent line numbers, quotes, or counts — verify strictly against `{stage1_dir}/`, `{stage2_bundle_path}`, and `{stage3_bundle_path}`. Call `finish` once written.""",
)

if not _copy_if_redirected(draft_report_path, draft_result.get("draft_written_to")):
    raise RuntimeError(f"Phase 4 synthesizer failed to create {draft_report_path} (reported: {draft_result.get('draft_written_to')})")

# ---------------------------------------------------------------------------
# PHASE 5: Exhaustive Draft Fact-Check & Final Report Emission
# ---------------------------------------------------------------------------
phase("Phase 5: Exhaustive Draft Fact-Check & Final Emission")

FACTCHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "statements_checked_estimate": {"type": "integer"},
        "corrections_applied": {"type": "integer"},
        "final_report_written_to": {"type": "string"},
        "summary_of_factcheck_edits": {"type": "string"},
    },
    "required": ["statements_checked_estimate", "corrections_applied", "final_report_written_to", "summary_of_factcheck_edits"],
}

factcheck_result = await agent(
    role="Phase 5: Exhaustive Palomar Report Fact-Checker",
    schema=FACTCHECK_SCHEMA,
    prompt=f"""You are the Phase 5 Exhaustive Fact-Checker for the Palomar Pre-Submission Red-Team Report.
{GUARDRAIL_HEADER}

Cross-check EVERY statement in `{draft_report_path}` directly against ground-truth files:
- `{repo_path}/Challenge.lean`, `{repo_path}/formalization.yaml`, `{repo_path}/README.md`, `{repo_path}/comparator.json`, `{repo_path}/paper/main.tex` (if present)
- `{stage1_dir}/palomar_preflight.json`, `{stage1_dir}/lean_live_check.json`, `{stage1_dir}/git_log.txt`
- `{stage3_bundle_path}`

Verify:
1. Exact theorem counts, line counts, axiom lists, and preflight counts.
2. Exact file paths, line numbers, and Theorem X.Y references.
3. Exact verbatim quotes (replace any paraphrase inside quotation marks with the exact substring or remove quotes).
4. Honest disclosure if live Lean check was skipped or failed.

Write the fully verified final report to `{output_report_path}` using `write_file` (`Overwrite=True`), save a brief JSON summary to `{factcheck_dir}/factcheck_summary.json`, and call `finish`.""",
)

if not _copy_if_redirected(output_report_path, factcheck_result.get("final_report_written_to")):
    raise RuntimeError(f"Phase 5 fact-checker failed to write {output_report_path} (reported: {factcheck_result.get('final_report_written_to')})")

log(
    f"Phase 5 complete: ~{factcheck_result['statements_checked_estimate']} statements checked, "
    f"{factcheck_result['corrections_applied']} correction(s) applied."
)
log(f"Final Palomar Red-Team report: {output_report_path}")

print(
    json.dumps(
        {
            "report_path": str(output_report_path),
            "artifacts_dir": str(artifacts_root),
            "verdict": redteam_result["overall_verdict"],
            "verified_counts": vc,
            "lean_live_exit": lean_live["solution_exit_code"],
            "axioms_audited": len(lean_live["axioms_by_theorem"]),
            "nonstandard_axioms": len(lean_live["nonstandard_axioms_found"]),
            "zero_findings_red_flag_triggered": zero_findings_red_flag,
            "factcheck_statements_checked": factcheck_result["statements_checked_estimate"],
            "summary": draft_result["executive_summary"],
        },
        indent=2,
    )
)
