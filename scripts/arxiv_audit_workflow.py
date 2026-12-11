"""
arXiv Auditor v4.0 — 6-Phase Cold-Room, Quantifier-Fuzzing, Dual-Method Red-Team & Fact-Checked Referee Workflow.

Run via Antigravity's `run_workflow` tool:
  run_workflow(
      ScriptPath="/home/sysadmin/Documents/github/science_checker/scripts/arxiv_audit_workflow.py",
      Description="Full 6-phase arXiv v4.0 referee audit",
      Args={
          "target_path": "/abs/path/to/paper_dir_or_bundle.tar",
          "main_tex": "optional_main.tex",
          "output_report_path": "/abs/path/to/Audit_Report_v4.md",
          "earlier_version_path": "/optional/earlier/dir_or_tar",
          "prior_audit_dir": "/optional/prior/audit_artifacts_dir",
          "redteam_model": "inherit",  # or "pro"
      },
  )
"""

import json
import os
import subprocess
import tarfile
import time
import zipfile
from pathlib import Path

SKILL_ROOT = Path("/home/sysadmin/Documents/github/science_checker")
VENV_PYTHON = SKILL_ROOT / ".venv" / "bin" / "python3"
PREFLIGHT_SCRIPT = SKILL_ROOT / "scripts" / "run_deterministic_preflight.py"
TRAP_CATALOG_PATH = SKILL_ROOT / "references" / "physics_math_trap_catalog.md"
SKILL_MD_PATH = SKILL_ROOT / "SKILL.md"

wf_args = globals().get("args") or {}
raw_target = wf_args.get("target_path")
if not raw_target:
    raise ValueError("Missing required workflow argument: Args={'target_path': '/abs/path/to/manuscript'}")

target_path = Path(raw_target).resolve()
if not target_path.exists():
    raise FileNotFoundError(f"target_path does not exist: {target_path}")

main_tex_override = wf_args.get("main_tex")
lean_file_override = wf_args.get("lean_file")
earlier_version_path = wf_args.get("earlier_version_path")
prior_audit_dir = wf_args.get("prior_audit_dir")
offline_bib = bool(wf_args.get("offline_bib", False))
redteam_model = str(wf_args.get("redteam_model") or "inherit")
keep_artifacts = bool(wf_args.get("keep_artifacts", True))

run_stamp = f"{time.strftime('%Y%m%d_%H%M%S')}_{os.getpid()}"
default_report_dir = target_path.parent if target_path.is_file() else target_path

# Determine persistent artifact directory (preserved after completion for reproducibility & regression chaining)
prelim_stem = target_path.stem.replace(".tar", "")
output_report_path = Path(
    wf_args.get("output_report_path")
    or (default_report_dir / f"Audit_Report_v4_{prelim_stem}.md")
).resolve()

artifacts_root = Path(
    wf_args.get("artifacts_dir")
    or (output_report_path.parent / f"audit_artifacts_{prelim_stem}_{run_stamp}")
).resolve()

stage1_dir = artifacts_root / "stage1"
verify_dir = artifacts_root / "verify"
redteam_dir = artifacts_root / "redteam"
factcheck_dir = artifacts_root / "factcheck"
draft_dir = artifacts_root / "draft"

for d in (artifacts_root, stage1_dir, verify_dir, redteam_dir, factcheck_dir, draft_dir):
    d.mkdir(parents=True, exist_ok=True)

# If target_path is an archive (.tar / .tar.gz / .tgz / .zip), unpack a clean read-only inspection copy
if target_path.is_file() and target_path.name.endswith((".tar", ".tar.gz", ".tgz", ".zip")):
    unpack_dir = artifacts_root / "unpacked_manuscript"
    unpack_dir.mkdir(parents=True, exist_ok=True)
    if target_path.name.endswith(".zip"):
        with zipfile.ZipFile(target_path, "r") as zf:
            zf.extractall(unpack_dir)
    else:
        with tarfile.open(target_path, "r:*") as tf:
            tf.extractall(unpack_dir, filter="data")
    entries = [p for p in unpack_dir.iterdir() if not p.name.startswith(".")]
    inspect_dir = entries[0] if len(entries) == 1 and entries[0].is_dir() else unpack_dir
elif target_path.is_file() and target_path.suffix == ".tex":
    inspect_dir = target_path.parent
    if not main_tex_override:
        main_tex_override = target_path.name
else:
    inspect_dir = target_path

# ---------------------------------------------------------------------------
# PHASE 1: Deterministic Pre-Flight & Persistent Artifact Staging
# ---------------------------------------------------------------------------
phase("Phase 1: Deterministic Pre-Flight & Persistent Artifact Staging")
log(f"Running Stage 1 deterministic pre-flight on {inspect_dir} ...")
log(f"Persistent audit artifacts directory: {artifacts_root}")

cmd = [
    str(VENV_PYTHON if VENV_PYTHON.exists() else "python3"),
    str(PREFLIGHT_SCRIPT),
    str(inspect_dir),
    "--out-dir",
    str(stage1_dir),
]
if main_tex_override:
    cmd.extend(["--main-tex", str(main_tex_override)])
if lean_file_override:
    cmd.extend(["--lean-file", str(lean_file_override)])
if offline_bib:
    cmd.append("--offline-bib")

proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
if proc.returncode != 0:
    raise RuntimeError(f"Stage 1 preflight failed (exit {proc.returncode}):\n{proc.stderr}\n{proc.stdout}")

preflight_json_path = stage1_dir / "preflight_report.json"
preflight_md_path = stage1_dir / "preflight_summary.md"
preflight_data = json.loads(preflight_json_path.read_text())

tex_audit = preflight_data["tex_audit"]
main_tex_abs = tex_audit["main_tex"]
lean_file_abs = tex_audit.get("lean_file")
author_scripts = tex_audit.get("author_scripts_do_not_trust") or []
bundled_docs = tex_audit.get("bundled_companion_docs") or []
numbered_eqs = int(tex_audit.get("numbered_equations_count") or 0)
pages_count = int(tex_audit.get("standalone_compile", {}).get("pdf_inspection", {}).get("pages") or 0)
tikz_summary = tex_audit.get("tikz_plots_summary") or {}
det_counts = preflight_data["total_severity_counts"]
stem = Path(main_tex_abs).stem

# Write extracted TikZ coordinates to a dedicated JSON file for Specialist 1
tikz_json_path = stage1_dir / "tikz_coordinates.json"
tikz_json_path.write_text(json.dumps(tikz_summary, indent=2))

log(
    f"Stage 1 complete for {Path(main_tex_abs).name} ({pages_count} pp, {numbered_eqs} numbered eqs, "
    f"{tikz_summary.get('total_points', 0)} TikZ points): "
    f"CRITICAL={det_counts['CRITICAL']}, MAJOR={det_counts['MAJOR']}, "
    f"MINOR={det_counts['MINOR']}, WARNINGS={det_counts['WARNINGS']}"
)
if author_scripts:
    log(f"Cold-Room Isolation active: blinding Specialists 1–3 to author script(s) {author_scripts}; assigning Specialist 4 to audit them separately.")

GUARDRAIL_HEADER = f"""CRITICAL SYSTEM & ISOLATION GUARDRAILS:
1. NEVER run unconstrained recursive searches (`grep -r`, `find .`, `du -sh`) across `/home/sysadmin`, `/home/sysadmin/Documents/github`, or `/home/sysadmin/.gemini`. Scope all reads strictly to `{inspect_dir}`, `{SKILL_ROOT}`, and `{artifacts_root}` (plus `{earlier_version_path}` / `{prior_audit_dir}` if provided).
2. DO NOT modify any file inside `{inspect_dir}` or `{target_path}`. Write ALL scripts, JSON logs, and intermediate outputs ONLY inside `{artifacts_root}`.
3. Use `{VENV_PYTHON}` when running Python verification scripts (`sympy`, `numpy`, `scipy` are pre-installed there).
4. **TIMEOUT & ANTI-HANG PROTECTION (MANDATORY):**
   - ALWAYS execute Python verification scripts with a hard 180-second wall-clock cap: `timeout 180 {VENV_PYTHON} <script.py>`.
   - Print progress per check with `flush=True` so you immediately see which check is slow if `timeout` fires.
   - Prefer vectorized NumPy / Gauss–Legendre quadrature / `scipy.integrate.quad(..., limit=100)` over slow nested `dblquad` or unbounded `sympy.integrate` calls; wrap risky symbolic calls with `signal.alarm(30)` so no single check can stall the pipeline.
5. Record exact file paths, line numbers, verbatim quotes (never paraphrase inside quotes!), and exact numerical outputs.
"""

BLINDING_RULE = (
    f"5. COLD-ROOM BLINDING: Author script(s) ({author_scripts}) and bundled audit/changelog docs ({[d['file'] for d in bundled_docs]}) "
    f"MUST NOT be read, trusted, or executed by you. Derive and code ALL checks independently from `{main_tex_abs}` alone!"
)

FINDING_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "severity": {"type": "string", "enum": ["CRITICAL", "MAJOR", "MINOR", "WARNING"]},
        "category": {"type": "string"},
        "location": {"type": "string"},
        "claim_status": {
            "type": "string",
            "enum": [
                "correct",
                "standard",
                "conditional",
                "formulas right, claim not",
                "claim flawed",
                "incorrect",
            ],
        },
        "verbatim_quote": {"type": "string"},
        "summary": {"type": "string"},
        "derivation_or_counterexample": {"type": "string"},
        "recommended_fix": {"type": "string"},
        "repair_cost_to_paper": {"type": "string"},
    },
    "required": [
        "id",
        "severity",
        "category",
        "location",
        "summary",
        "derivation_or_counterexample",
        "recommended_fix",
    ],
}

SPECIALIST_SCHEMA = {
    "type": "object",
    "properties": {
        "specialist_role": {"type": "string"},
        "scratch_script_path": {"type": "string"},
        "checks_json_path": {"type": "string"},
        "checks_executed_count": {"type": "integer"},
        "checks_initially_failed_and_self_corrected": {"type": "array", "items": {"type": "string"}},
        "paper_formula_checks": {"type": "array", "items": {"type": "string"}},
        "independent_adversarial_checks": {"type": "array", "items": {"type": "string"}},
        "disclosures_and_tolerances": {"type": "array", "items": {"type": "string"}},
        "result_scorecard": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "result_name": {"type": "string"},
                    "status": {"type": "string"},
                    "assessment": {"type": "string"},
                },
                "required": ["result_name", "status", "assessment"],
            },
        },
        "findings": {"type": "array", "items": FINDING_ITEM_SCHEMA},
    },
    "required": [
        "specialist_role",
        "checks_executed_count",
        "checks_initially_failed_and_self_corrected",
        "paper_formula_checks",
        "independent_adversarial_checks",
        "disclosures_and_tolerances",
        "result_scorecard",
        "findings",
    ],
}

# ---------------------------------------------------------------------------
# PHASE 2: 4 Parallel Blinded Cold-Room Specialists
# ---------------------------------------------------------------------------
phase("Phase 2: 4 Parallel Cold-Room, Quantifier-Fuzzing & Artifact Specialists")

specialist_jobs = [
    {
        "role": "Specialist 1: Cold-Room Symbolic, Quadrature & Quantifier Fuzzer",
        "prompt": f"""You are Specialist 1 (`Cold-Room Symbolic, Quadrature & Quantifier Fuzzer`) in arXiv Auditor v4.0.
{GUARDRAIL_HEADER}
{BLINDING_RULE}

TARGET MANUSCRIPT & INPUTS:
- Main LaTeX file: `{main_tex_abs}` ({pages_count} pages, {numbered_eqs} numbered equations)
- Extracted TikZ plot coordinates: `{tikz_json_path}` ({tikz_summary.get('total_points', 0)} plotted points across {tikz_summary.get('num_curves', 0)} curves)
- Stage 1 Preflight Summary: `{preflight_md_path}`
{f"- Prior audit artifacts directory (re-run applicable checks as regressions if compatible): `{prior_audit_dir}`" if prior_audit_dir else ""}
- Write your persistent verification script to: `{verify_dir}/checks_math.py`
- Write structured check results JSON to: `{verify_dir}/checks_math.json`

YOUR MISSION (BE EXHAUSTIVE — TARGET 25+ GRANULAR CHECKS):
1. Read `{main_tex_abs}` completely from line 1 to the end.
2. **Every Displayed Equation & Prose Deduction Sign Check (Trap 25)**:
   - Re-derive EVERY displayed equation, integral, series expansion, commutator, prefactor, sign, and remainder order in SymPy/NumPy/SciPy.
   - CRITICAL: For EVERY prose sentence that draws a consequence from a displayed equation (e.g., *"setting S_dot = 0 in Eq. (27) reduces to ..."*), use `sympy.solve` mechanically on the displayed equation AND plug in a concrete physical test case (e.g. positive energy flux `dK = +1`) to verify both the algebraic sign and physical direction!
3. **MANDATORY QUANTIFIER FUZZING & COUNTEREXAMPLE OPTIMIZATION (Trap 24)**:
   - For EVERY claimed universal inequality (`R_mod <= C(Z_max) * ell * ||zeta||`), `"for every real ..."`, `"only"`, or `"if and only if"`, actively TRY TO BREAK IT using `scipy.optimize` and grid search!
   - Test **BOTH positive AND negative parameter values** (e.g. `zeta = -Z_max`), **localized compact annuli/bumps** (`a <= q*ell <= b`), **constant non-decaying profiles** (`zeta = const`), and **marginal boundary exponents** (`nu -> 1+`, `nu = 3/2`, `nu = 2`, `nu = 3`, `nu_*` where moments vanish!).
   - Never assume a quoted numerical constant (like `0.959`) is valid just because it holds on positive power laws!
4. **UV Cutoff, Collar & Marginal-Log Checks (Traps 16, 17, 18, 20)**:
   - Measure empirical subleading scaling at cutoffs `Lambda*lambda = 20, 40, 80` (is remainder `(Lambda*lambda)^-1` or `^-2`?).
   - Check every collar/cutoff boundary term in quadratic functionals (not just linear overlaps).
   - Check every tensor/bitensor subspace dimension count and sharpness of polarization constants via extremal examples.
5. **Plotted Figure Verification**:
   - Read `{tikz_json_path}`. If `num_curves > 0`, programmatically verify the plotted `(x, y)` points against the paper's exact formulas and report maximum deviation!
6. **Candid Self-Correction Tracking**:
   - If any of your own checks fails on first run due to your own bug or tolerance, record that candidly in `checks_initially_failed_and_self_corrected` (just like a real referee verification log!).
7. Run `{VENV_PYTHON} {verify_dir}/checks_math.py`, verify `{verify_dir}/checks_math.json` is written, and return complete structured findings via `finish`.""",
    },
    {
        "role": "Specialist 2: Spacetime Regularity, Boundary & Adversarial Toy-Model Attacker",
        "prompt": f"""You are Specialist 2 (`Spacetime Regularity, Boundary & Adversarial Toy-Model Attacker`) in arXiv Auditor v4.0.
{GUARDRAIL_HEADER}
{BLINDING_RULE}

MANDATORY REFERENCE READING FIRST:
- Read ALL 30 traps in `{TRAP_CATALOG_PATH}` before analyzing the manuscript! Treat those 30 traps as a floor, not a ceiling.

TARGET MANUSCRIPT:
- Main LaTeX file: `{main_tex_abs}`
- Write your persistent adversarial script to: `{verify_dir}/checks_adversarial.py`
- Write structured adversarial check results JSON to: `{verify_dir}/checks_adversarial.json`

YOUR MISSION (CONSTRUCT CONCRETE INDEPENDENT MODELS & PROBE ALL UNCHECKED DIRECTIONS):
1. Read `{TRAP_CATALOG_PATH}` and `{main_tex_abs}` completely.
2. **MANDATORY TRANSVERSE / BULK / OTHER-BOUNDARY REGULARITY PROBE (Traps 10, 23, 27, 28)**:
   - Whenever the manuscript constructs an explicit QFT state (e.g., `omega_1`, `omega_ell`) and claims it is "smooth", "regular", or "Hadamard" on a surface or region (such as `U > 0` on `V = 0`):
     * Check what the proof ACTUALLY proved (did it only check an intrinsic component like `<:T_UU:>` on `V = 0`?).
     * Explicitly derive and numerically compute **transverse** (`<:T_VV:>`), **mixed** (`<:T_UV:>`), and **generic null-cone** (`<:T_ab:> k^a k^b` for `k^U/k^V = r`) stress-energy components approaching the surface from the bulk (`V -> 0-`), AND check **all other boundaries** (e.g. past horizon `U = 0`, bifurcation surface `U=V=0`, future wedge)!
     * Check whether compactification introduces a **zero-mode sector** (`p_perp = 0` on a torus) whose modes escape the horizon algebra!
     * Check **both** finite `S_rel` AND finite energy density (`nu > 3/2` vs `1 < nu <= 3/2`), AND check whether mode-sums commute with coordinate integrals!
3. **CONCRETE DEFINITION-LEVEL TOY MODELS (Traps 1, 2, 3, 4, 5, 25, 28)**:
   - Implement central functionals (relative entropy, modular defect, generalized entropy) directly from their **raw Definitions** (never the paper's derived shortcuts!) on:
     * Random faithful `4x4` and `6x6` density matrices (`scipy.linalg.logm` / `eigh`), AND/OR
     * A finite truncated oscillator model (`N = 48`).
   - Test EVERY balance law / physical postulate on: (a) unitary/coherent perturbations at `s_0 = 0` AND displaced `s_0 != 0` (with reference updated to `omega_(s_0)`!), (b) convex mixtures `(1-s)*omega_1 + s*omega_2`, and (c) first-order variations right at `omega_vac` (does Law 3 vanish identically at `omega_vac` even for mixtures with `dK != 0`?).
4. **PHYSICAL AREA, SHALE–STINESPRING, OMITTED CHANNELS & LEAKAGE (Traps 9, 14, 15, 19, 25)**:
   - Check whether any imported area operator (`A_hat_hor`) in crossed-product entropy is actually asymptotic area `A_infty = A_bif + 4G*K` vs bifurcation area `A_bif`.
   - Check infinite-volume Shale–Stinespring normalcy, omitted field-velocity/squeezing channels, switched-off `H`, and full-QFT Reeh–Schlieder vacuum leakage.
5. Run `{VENV_PYTHON} {verify_dir}/checks_adversarial.py`, save `{verify_dir}/checks_adversarial.json`, record any self-corrected check failures candidly, and return findings via `finish`.""",
    },
    {
        "role": "Specialist 3: Definitions, Circularity, Closure, Lean & Literature Referee",
        "prompt": f"""You are Specialist 3 (`Definitions, Circularity, Logical Closure, Lean & Literature Referee`) in arXiv Auditor v4.0.
{GUARDRAIL_HEADER}
{BLINDING_RULE}

TARGET MANUSCRIPT & ARTIFACTS:
- Main LaTeX file: `{main_tex_abs}`
- Ancillary Lean file: `{lean_file_abs}`
- Stage 1 Preflight Summary: `{preflight_md_path}`
- Trap Catalog: `{TRAP_CATALOG_PATH}`
{f"- Earlier manuscript version for delta comparison: `{earlier_version_path}`" if earlier_version_path else ""}

YOUR MISSION:
1. Read `{preflight_md_path}`, `{TRAP_CATALOG_PATH}`, `{main_tex_abs}`, and (if present) `{lean_file_abs}`.
2. **MANDATORY DEFINITION-COMPLETENESS & CIRCULARITY AUDIT (Trap 26)**:
   - Extract EVERY key technical term and symbol from the Abstract, Section 1 overview, Theorem statements, and Table headers/cells (e.g., `"Einstein focusing"`, `A_hat_hor`, `omega_{-1}`, `S_vac`, `w_ell`, `"regular patch"`, `"dilation-covariant"`).
   - Flag ANY symbol/term used without an explicit mathematical definition before first use!
   - Test every headline claim for **circularity / tautology** (e.g., if `"Einstein focusing"` is Law 1 itself, then `"only Law 1 gives Einstein focusing"` is `Law 1 = Law 1` unless external physical arguments like the classical wave limit or strict convexity are explicitly supplied!).
3. **4-Tier Hypothesis Rubric & Whole-Paper Logical Closure (Trap 22)**:
   - Inventory EVERY explicit and hidden assumption, grading Tiers 1–4.
   - Check cross-section closure: do the sections form one coherent argument, or is Section 3/4 motivated by rescuing a law that Section 2 already discarded? Flag any dead-weight lemmas/hypotheses/tables.
4. **Lean 4 Type-Honesty, Portability & Scope Audit (Traps 21, 29)**:
   - Inspect `{lean_file_abs}` declaration by declaration against `.tex`. Check exact types (`Int` vs `Real` — e.g. proving `2t^2+2t+1 > 0` over `Int` when `.tex` needs real `t = e^zeta`!), cocycle factor ordering (`(D omega : D omega_1)` vs `(D omega_1 : D omega_vac)`), stale variables, and portability.
5. **Prior Art, Attribution Accuracy, Novelty, Venue Fit & AI Disclosure (use `search_web`!)**:
   - Check whether cited papers are attributed accurately (e.g. Jacobson 2016 is around `omega_vac`; Dorau–Much 2026 is finite-difference coherent states relative to `omega_vac`; Witten/CLPW crossed-product area is `A_infty`).
   - Search via `search_web` for key uncited foundational prior art (e.g. Casini–Grillo–Pontello, Longo, Hollands, Lashkari–Liu–Rajagopal on modular flow of coherent/squeezed states; Pearle/Bedingham/Myrvold on collapse UV heating).
   - Assess candidly: *Should this be sent to a journal? Which journals (GRG, CQG, PRD, PRA, Found. Phys., CMP)? Should it be split into two short notes? Is an AI-assistance disclosure present if automated tools were part of the workflow?*
6. Return structured findings and scorecard via `finish`.""",
    },
    {
        "role": "Specialist 4: Author Script, Changelog & Bundled-Artifact Auditor",
        "prompt": f"""You are Specialist 4 (`Author Script, Changelog & Bundled-Artifact Auditor`) in arXiv Auditor v4.0.
{GUARDRAIL_HEADER}

TARGET ARTIFACTS TO AUDIT (YOU ARE THE ONLY STAGE-2 AGENT ALLOWED TO INSPECT THESE):
- Main LaTeX file: `{main_tex_abs}` ({numbered_eqs} numbered equations)
- Stage 1 Preflight JSON: `{preflight_json_path}`
- Author verification scripts in `{inspect_dir}`: `{author_scripts}`
- Bundled companion `.md` docs (summary, changelog, bundled self-audit reports) in `{inspect_dir}`: `{[d['file'] for d in bundled_docs]}` plus `{stem}.md` if present.
- Write any diagnostic harness to: `{verify_dir}/checks_author_artifacts.py`

YOUR MISSION (TRAP 30 — EXPOSE AUTHOR-SCRIPT & SELF-AUDIT BLIND SPOTS):
1. If `{author_scripts}` is non-empty:
   - Read every author `.py` script completely and execute it cleanly using `{VENV_PYTHON}` (capturing stdout/stderr to `{verify_dir}/author_script_run.log`).
   - Check EVERY assertion in the author script:
     * Does any assertion compare against a **hard-coded magic number** instead of computing from the raw definition?
     * Does any bound test only **positive** parameters while the theorem claims **all real** parameters?
     * Does the script's envelope formula actually match the proof in `{main_tex_abs}` (e.g. using `(1-e^{{-Z}})/2Z` vs `(e^Z-1)/2Z`)?
     * How many of the `{numbered_eqs}` numbered equations in `{main_tex_abs}` does the script ACTUALLY test?
2. Read the companion `.md` summary (`{stem}.md` if present) and EVERY bundled changelog / self-audit `.md` report in `{inspect_dir}`:
   - Check every claimed count (e.g., `"verifies all 42 numbered equations"` vs actual `{numbered_eqs}`!), every cited Table number (`Table 1` vs `Table 2`), and every cited Equation number (`Eq. 11` vs `Eq. 13`) against the compiled `{main_tex_abs}`!
   - If a bundled audit report declares `"0 CRITICAL / 0 MAJOR / 0 MINOR / READY FOR SUBMISSION"`, check its own Appendix derivations for math slips (e.g. wrong integral constants like `1/(2*lam^6)` vs `1/lam^6`) and flag any self-contradictions!
3. If there are no author scripts and no bundled audit docs, state that cleanly with `checks_executed_count = 1` and return `findings = []`.
4. Return all findings via `finish`.""",
    },
]

specialist_outputs = await parallel(
    specialist_jobs,
    lambda job: agent(
        prompt=job["prompt"],
        schema=SPECIALIST_SCHEMA,
        role=job["role"],
    ),
)

for out in specialist_outputs:
    log(
        f"[{out['specialist_role']}] completed {out['checks_executed_count']} checks, "
        f"reported {len(out['findings'])} finding(s), "
        f"self-corrected {len(out['checks_initially_failed_and_self_corrected'])} check(s)."
    )

stage2_bundle_path = artifacts_root / "stage2_specialist_outputs.json"
stage2_bundle_path.write_text(json.dumps(specialist_outputs, indent=2))

# Check for Zero-Findings Red-Flag Trigger on dense manuscripts
stage2_crit_maj = sum(
    1
    for out in specialist_outputs
    for f in out.get("findings", [])
    if f.get("severity") in ("CRITICAL", "MAJOR")
)
zero_findings_red_flag = (stage2_crit_maj == 0) and (pages_count >= 10 or numbered_eqs >= 20)
if zero_findings_red_flag:
    log(
        f"ZERO-FINDINGS RED FLAG TRIGGERED: Phase 2 reported 0 CRITICAL/MAJOR on a dense "
        f"{pages_count}-page / {numbered_eqs}-equation manuscript! Escalating Phase 3 Red-Team into mandatory hostile sweep."
    )

# ---------------------------------------------------------------------------
# PHASE 3: Independent Hostile Red-Team Pass (Attacks BOTH Paper AND Phase 2)
# ---------------------------------------------------------------------------
phase("Phase 3: Independent Hostile Red-Team & Dual-Method Re-Derivation")

REDTEAM_SCHEMA = {
    "type": "object",
    "properties": {
        "redteam_script_path": {"type": "string"},
        "redteam_checks_count": {"type": "integer"},
        "dual_method_confirmations": {"type": "array", "items": {"type": "string"}},
        "corrections_to_phase2": {"type": "array", "items": {"type": "string"}},
        "rejected_false_positives": {"type": "array", "items": {"type": "string"}},
        "newly_discovered_findings": {"type": "array", "items": FINDING_ITEM_SCHEMA},
        "verified_findings": {"type": "array", "items": FINDING_ITEM_SCHEMA},
        "verified_counts": {
            "type": "object",
            "properties": {
                "CRITICAL": {"type": "integer"},
                "MAJOR": {"type": "integer"},
                "MINOR": {"type": "integer"},
                "WARNINGS": {"type": "integer"},
            },
            "required": ["CRITICAL", "MAJOR", "MINOR", "WARNINGS"],
        },
        "overall_verdict": {
            "type": "string",
            "enum": [
                "READY FOR SUBMISSION",
                "MINOR REVISIONS NEEDED",
                "MAJOR REVISIONS REQUIRED",
                "DO NOT SUBMIT",
            ],
        },
        "journal_submission_verdict": {"type": "string"},
        "short_answers": {
            "type": "object",
            "properties": {
                "is_it_correct": {"type": "string"},
                "is_it_self_contained": {"type": "string"},
                "is_it_publishable": {"type": "string"},
                "comparison_with_earlier_version": {"type": "string"},
            },
            "required": ["is_it_correct", "is_it_self_contained", "is_it_publishable"],
        },
        "unified_result_scorecard": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "result_name": {"type": "string"},
                    "content": {"type": "string"},
                    "status": {"type": "string"},
                    "comment": {"type": "string"},
                },
                "required": ["result_name", "content", "status", "comment"],
            },
        },
        "hypothesis_ledger": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "hypothesis_name": {"type": "string"},
                    "explicit_or_hidden": {"type": "string"},
                    "tier": {"type": "string"},
                    "used_in": {"type": "string"},
                    "verdict_and_benchmark_test": {"type": "string"},
                },
                "required": ["hypothesis_name", "explicit_or_hidden", "tier", "used_in", "verdict_and_benchmark_test"],
            },
        },
        "auditor_disclosures": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "redteam_checks_count",
        "dual_method_confirmations",
        "corrections_to_phase2",
        "rejected_false_positives",
        "newly_discovered_findings",
        "verified_findings",
        "verified_counts",
        "overall_verdict",
        "journal_submission_verdict",
        "short_answers",
        "unified_result_scorecard",
        "hypothesis_ledger",
        "auditor_disclosures",
    ],
}

red_flag_directive = (
    "\n⚠️ ZERO-FINDINGS RED-FLAG ESCALATION ACTIVE ⚠️\n"
    f"Phase 2 returned ZERO CRITICAL/MAJOR findings on a dense {pages_count}-page, {numbered_eqs}-equation manuscript!\n"
    "An audit that returns 0 findings on a dense research paper is a RED FLAG, not proof of correctness. You MUST:\n"
    "  (a) Re-check EVERY prose sign/equation deduction via `sympy.solve`,\n"
    "  (b) Fuzz EVERY inequality constant with negative signs and localized annuli,\n"
    "  (c) Probe EVERY regularity/Hadamard claim along transverse/bulk directions and other boundaries,\n"
    "  (d) Check EVERY headline claim for circularity and undefined terms!\n"
    if zero_findings_red_flag
    else ""
)

redteam_result = await agent(
    role="Phase 3: Independent Hostile Red-Team Reviewer",
    model=redteam_model,
    schema=REDTEAM_SCHEMA,
    prompt=f"""You are the Independent Hostile Red-Team Reviewer in arXiv Auditor v4.0.
{GUARDRAIL_HEADER}
{red_flag_directive}

INPUTS TO ATTACK FROM BOTH SIDES:
- Main LaTeX file: `{main_tex_abs}`
- Ancillary Lean file: `{lean_file_abs}`
- Stage 1 Preflight Summary & JSON: `{preflight_md_path}`, `{preflight_json_path}`
- Stage 2 Specialist Outputs (4 agents): `{stage2_bundle_path}`
- Write your independent dual-method Python verification script to: `{redteam_dir}/redteam_verify.py`

YOUR DUAL ADVERSARIAL MANDATE (DO NOT BE A PASSIVE RUBBER STAMP):
1. **ATTACK PHASE 2'S FINDINGS (Catch Auditor Errors!)**:
   - Inspect every CRITICAL/MAJOR/MINOR claim proposed by Phase 2 against the exact lines of `{main_tex_abs}` and `{lean_file_abs}`.
   - Hunt for overbroad claims by Phase 2 (e.g., claiming a divergence holds for "every" null direction when one null cone is exempt; claiming all 3 laws agree at `omega_vac` when Law 3 vanishes identically; wrong sign conventions; misread notation table entries; conflated paraphrases).
   - Reject genuine false positives into `rejected_false_positives` and record tightened formulations in `corrections_to_phase2`.
2. **DUAL-METHOD INDEPENDENT RE-DERIVATION OF EVERY SURVIVING MAJOR/CRITICAL FINDING**:
   - For EVERY surviving CRITICAL/MAJOR mathematical or physical finding, write `{redteam_dir}/redteam_verify.py` and re-derive/confirm it using a **DIFFERENT mathematical method** than Phase 2 used (for example: momentum/mode representation instead of 2D position-space propagator; brute-force 2D quadrature of the raw kernel instead of the simplified response formula; thermal density-matrix representation for relative entropy; direct symbolic check of `sp.solve`).
3. **HUNT FOR DEEPER FLAWS PHASE 2 MISSED**:
   - Check every newly introduced theorem, boundary limit, zero mode, energy-density finiteness condition, Lean `Int`-vs-`Real` gap, and uncited foundational paper. Add any confirmed new issues to `newly_discovered_findings` and include them in `verified_findings`.
4. **HONEST PUBLICATION & VENUE ASSESSMENT**:
   - Give a candid, uninflated `journal_submission_verdict` ("Should it be sent to a journal right now? What is the exact cost of each repair to the paper's claims? Which journals fit after repair?").
5. Run `{VENV_PYTHON} {redteam_dir}/redteam_verify.py` and return your complete verified dossier via `finish`.""",
)

stage3_bundle_path = redteam_dir / "stage3_redteam_verified.json"
stage3_bundle_path.write_text(json.dumps(redteam_result, indent=2))
log(
    f"Phase 3 Red-Team Verdict: {redteam_result['overall_verdict']} | "
    f"Verified Counts: {redteam_result['verified_counts']} | "
    f"Dual-Method Confirmations: {len(redteam_result['dual_method_confirmations'])} | "
    f"Corrections to Phase 2: {len(redteam_result['corrections_to_phase2'])} | "
    f"Newly Discovered: {len(redteam_result['newly_discovered_findings'])}"
)

# ---------------------------------------------------------------------------
# PHASE 4: Lead Referee Draft Report Synthesis
# ---------------------------------------------------------------------------
phase("Phase 4: Lead Referee Draft Synthesis")

draft_report_path = draft_dir / f"Audit_Report_v4_{stem}_draft.md"

DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "draft_written_to": {"type": "string"},
        "executive_summary": {"type": "string"},
    },
    "required": ["draft_written_to", "executive_summary"],
}

draft_result = await agent(
    role="Phase 4: Lead Referee Draft Synthesizer",
    schema=DRAFT_SCHEMA,
    prompt=f"""You are the Lead arXiv Referee Synthesizer (v4.0).
{GUARDRAIL_HEADER}

Read `{SKILL_MD_PATH}` (for the v4.0 referee report template), `{preflight_md_path}`, `{stage2_bundle_path}`, and `{stage3_bundle_path}`.
Write a comprehensive, candid, publication-grade **Draft Referee Report (v4.0)** to `{draft_report_path}` using `write_file` (`Overwrite=True`).

THE DRAFT REPORT MUST INCLUDE ALL SECTIONS OF THE v4.0 TEMPLATE:
1. **Header & Executive Verdict Box ("Should it be sent to a journal?" + Short Answers Box)**:
   - Candid answer on journal readiness, exact list of blocking statements, honest assessment of what each repair costs in content, and clear cautions (including any unreliable bundled self-audit and the need for human specialist review).
   - Short Answers: *Is it correct? Is it self-contained? Is it publishable? Compared with earlier version (if applicable).*
2. **Section 1 (Optional Delta Table if `earlier_version_path` provided) & Section 2: "What I checked, and what I could not"**:
   - Explicitly separate what WAS verified (derivations, exact count of Python checks, Lean toolchains, typesetting, TikZ points, Red-Team dual-method checks) from what WAS NOT verified (unavailable Lean versions, papers not re-read in full, operator-algebraic domain steps accepted at the paper's level).
3. **Section 3: Result-by-Result Scorecard** (6-status rubric: `correct`, `standard`, `conditional`, `formulas right, claim not`, `claim flawed`, `incorrect`).
4. **Section 4: Main Problems (CRITICAL & MAJOR Findings)** — Each with exact file/line/equation numbers, verbatim quotes, independent derivation / concrete counterexample numbers, consequences, repair options, and honest cost of repair.
5. **Section 5: Novelty, Structure, Literature Placement & Expected Referee Questions** (including AI-assistance disclosure check and whether two short papers would be stronger than one).
6. **Section 6: Lean 4 File, Author's Script & Bundled Audit Assessment** (honest type-level scope, portability, hard-coded assertions, actual equation coverage, and errors in any bundled self-audit/changelog).
7. **Section 7: Self-Containedness & Undefined/Inconsistent Objects Checklist**.
8. **Section 8: Publishability, Prioritized Repair Checklist & Target Journals**.
9. **Section 9: Smaller Points (Line-by-Line Technical & Editorial Slips)**.
10. **Appendix A: Complete Verification Log (`[paper]` vs `[mine]`/`[adversarial]`) + Candid Disclosures About Auditor Checks** (explicitly disclosing any checks that failed on first run, tolerances, truncations, and corrections caught by the Phase 3 Red-Team!).
11. **Appendix B: Preserved Reproducible Artifact Manifest** (listing the exact files inside `{artifacts_root}`).

CRITICAL ACCURACY RULE: Never invent or guess an equation number, table number, line number, or quote — use ONLY exact verified numbers from `{main_tex_abs}`, `{preflight_json_path}`, and `{stage3_bundle_path}`! Call `finish` once `{draft_report_path}` is written.""",
)

if not draft_report_path.exists():
    raise RuntimeError(f"Phase 4 synthesizer failed to create {draft_report_path}")

# ---------------------------------------------------------------------------
# PHASE 5: Dedicated Exhaustive Fact-Check Pass (Auditing the Draft Report!)
# ---------------------------------------------------------------------------
phase("Phase 5: Exhaustive Automated Fact-Check of Draft Report")

FACTCHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "statements_checked_estimate": {"type": "integer"},
        "wrong_numbers_or_counts_found": {"type": "array", "items": {"type": "string"}},
        "wrong_line_or_eq_refs_found": {"type": "array", "items": {"type": "string"}},
        "inaccurate_quotes_or_overbroad_claims": {"type": "array", "items": {"type": "string"}},
        "final_report_written_to": {"type": "string"},
        "summary_of_factcheck_edits": {"type": "string"},
    },
    "required": [
        "statements_checked_estimate",
        "wrong_numbers_or_counts_found",
        "wrong_line_or_eq_refs_found",
        "inaccurate_quotes_or_overbroad_claims",
        "final_report_written_to",
        "summary_of_factcheck_edits",
    ],
}

factcheck_result = await agent(
    role="Phase 5: Exhaustive Draft Fact-Checker & Final Emitter",
    schema=FACTCHECK_SCHEMA,
    prompt=f"""You are the Phase 5 Exhaustive Fact-Checker in arXiv Auditor v4.0.
{GUARDRAIL_HEADER}

YOUR SOLE MISSION: Audit the DRAFT referee report itself before it reaches the user!
Files to cross-check:
- Draft Referee Report: `{draft_report_path}`
- Ground-truth Main LaTeX file: `{main_tex_abs}`
- Ground-truth Lean file: `{lean_file_abs}`
- Ground-truth Stage 1 Preflight JSON: `{preflight_json_path}`
- Ground-truth Phase 2 & 3 outputs: `{stage2_bundle_path}`, `{stage3_bundle_path}`
- Final verified report destination: `{output_report_path}`

CHECK EVERY SINGLE STATEMENT IN `{draft_report_path}` AGAINST THE SOURCE FILES:
1. **Numbers & Counts**: Verify page count, line counts, numbered equation count (`{numbered_eqs}`), citation count, Lean theorem/axiom counts, and every numerical value cited in the text and Appendix A against `{preflight_json_path}`, `{verify_dir}/*.json`, and `{stage3_bundle_path}`.
2. **Equation, Table & Line References**: Verify that EVERY `Eq. (N)`, `Table M`, and `Line L` reference in the draft matches the ACTUAL compiled manuscript `{main_tex_abs}` (never a stale changelog number!).
3. **Verbatim Quotes**: Verify EVERY quoted phrase (`"..."`) in the draft appears verbatim in `{main_tex_abs}` / `{lean_file_abs}`. If a quote is a paraphrase, either replace it with the exact verbatim quote or remove the quotation marks!
4. **Overbroad Claims & Scope Honesty**: Tighten any overly broad wording (e.g., `"every"` when exceptions exist, `"unchanged"` when modified, or claiming a check ran when it didn't).
5. **Emit Final Report**: Write the fully corrected, fact-checked final report to `{output_report_path}` using `write_file` (`Overwrite=True`), appending a concise bullet inside *Section 2 ("What I checked")* and *Appendix A ("Disclosures")* documenting exactly how many statements this Phase 5 fact-check verified and how many corrections it applied!
6. Also save a copy of your fact-check log to `{factcheck_dir}/factcheck_summary.json` and call `finish`.""",
)

if not output_report_path.exists():
    raise RuntimeError(f"Phase 5 fact-checker failed to write final report to {output_report_path}")

factcheck_json_path = factcheck_dir / "factcheck_report.json"
factcheck_json_path.write_text(json.dumps(factcheck_result, indent=2))

log(
    f"Phase 5 Fact-Check complete: ~{factcheck_result['statements_checked_estimate']} statements checked | "
    f"number/count fixes={len(factcheck_result['wrong_numbers_or_counts_found'])}, "
    f"ref fixes={len(factcheck_result['wrong_line_or_eq_refs_found'])}, "
    f"quote/scope fixes={len(factcheck_result['inaccurate_quotes_or_overbroad_claims'])}"
)
log(f"Final fact-checked referee report written to: {output_report_path}")
log(f"All reproducible audit artifacts preserved at: {artifacts_root}")

print(
    json.dumps(
        {
            "report_path": str(output_report_path),
            "artifacts_dir": str(artifacts_root),
            "verdict": redteam_result["overall_verdict"],
            "journal_submission_verdict": redteam_result["journal_submission_verdict"],
            "verified_counts": redteam_result["verified_counts"],
            "zero_findings_red_flag_triggered": zero_findings_red_flag,
            "factcheck_statements_checked": factcheck_result["statements_checked_estimate"],
            "summary": draft_result["executive_summary"],
        },
        indent=2,
    )
)
