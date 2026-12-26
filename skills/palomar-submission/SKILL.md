---
name: palomar-submission
description: "End-to-end runbook and adversarial pre-submission gatekeeper for packaging, verifying, auditing, and publishing Lean 4 + Mathlib proof repositories and companion arXiv manuscripts to the Palomar Registry (palomar-registry.org). Integrates the full 6-phase science_checker (arXiv Auditor v4.0) referee engine (/home/sysadmin/Documents/github/science_checker) and encodes all hard-won editorial, provenance, schema, and mechanical lessons from prior Palomar reviews."
---

# Palomar Registry Proof Packaging & First-Shot Acceptance Skill

Use this skill whenever the user asks to prepare, audit, harden, revise, or publish a Lean 4 + Mathlib proof repository (`Challenge.lean` / `Solution.lean`, `comparator.json`, `formalization.yaml` v0.4, `README.md`, and companion `paper/main.tex` + `paper/main.pdf` + arXiv bundle) for the **[Palomar Registry](https://palomar-registry.org)**, or to inspect Palomar automated review feedback and register minted entries.

This skill **mandatorily leverages the full Science Checker (arXiv Auditor v4.0) engine** at `/home/sysadmin/Documents/github/science_checker` (see `/home/sysadmin/Documents/github/science_checker/SKILL.md`) so every Palomar submission and companion manuscript passes **mechanical verification, statement-fidelity auditing, provenance review, and arXiv/journal refereeing on the first shot**.

---

## Core Architecture & Local Infrastructure

- **Unified Checker Repo:** `/home/sysadmin/Documents/github/science_checker`
  - Dedicated Python venv: `/home/sysadmin/Documents/github/science_checker/.venv/bin/python3`
  - Palomar deterministic gatekeeper: `scripts/palomar_preflight.py` (schema, bijection, signature parity, provenance/review-notes honesty, git commit wording, Theorem X.Y numbering, tarball hygiene, cycle-tag scan)
  - **NEW — 5-Phase Hostile Palomar Editorial Red-Team workflow:** `scripts/palomar_audit_workflow.py` (invoked via Antigravity's `run_workflow`; runs live Lean `-DwarningAsError=true` + `#print axioms`, 4 blinded parallel specialists, a Hostile `codex:gpt-6.2-sol` Red-Team adjudicator, Lead Gatekeeper synthesis, and Phase 5 fact-check)
  - arXiv/TeX/Lean Stage-1 deterministic preflight: `scripts/run_deterministic_preflight.py` (runs `tex_structural_audit.py`, `lean_audit.py`, `paper-preflight` citation verifier, `arxiv_latex_cleaner` + `vendor/arXivIt/arXivIt.py`)
  - Full 6-Phase Cold-Room + Quantifier-Fuzzing + Dual-Method Red-Team manuscript workflow: `scripts/arxiv_audit_workflow.py` (invoked via Antigravity's `run_workflow`)
  - 30-Trap adversarial checklist: `references/physics_math_trap_catalog.md`
- **Local Precompiled Lean 4 + Mathlib Validator Cache:**
  - `/home/sysadmin/.cache/conjectures/verifier/conjectures-validator` (`v4.35.0-rc2`)
  - **CRITICAL:** NEVER run `lake build` inside a fresh Palomar repo (it downloads/builds Mathlib from scratch). Always compile/verify Lean files directly against the precompiled cache:
    ```bash
    VROOT=/home/sysadmin/.cache/conjectures/verifier/conjectures-validator
    ELAN_HOME="$VROOT/.elan" "$VROOT/.elan/bin/lake" --dir="$VROOT" env lean -DwarningAsError=true /abs/path/to/Solution.lean
    ```
- **Local LaTeX Compiler:** `/home/sysadmin/.local/bin/tectonic` (`pdflatex` is not installed). Always include `\usepackage{xcolor}` if using `blue!60!black` and replace Unicode em-dashes (`—`) with ASCII `---`.
- **GitHub Account Switching (`dionyziuz` vs `edwinjongsma`):**
  - Default active `gh` account is `edwinjongsma`. Public Palomar repos, `proof_harness`, and the profile README live under **`dionyziuz`**.
  - Always run `gh auth switch --user dionyziuz` before creating/pushing repos, and **always restore** `gh auth switch --user edwinjongsma` immediately after pushing.
- **UMA Hardware Guardrail:** Never run unconstrained `find .`, `grep -r`, or `du -sh` across `/home/sysadmin`, `/home/sysadmin/Documents/github`, or `/home/sysadmin/.gemini`. Scope every command strictly to the target repo directory.

---

## Mandatory 7-Phase Palomar Packaging & Verification Pipeline

### Phase 1: Pure-Mathlib Statement Surface & Minimal Transitive Closure

1. **Extract minimal transitive closure** from the working campaign (`Verified_Library.lean` / `Main.lean`) into standalone `Solution.lean` using Lean 4's `module` header:
   ```lean
   module

   public import Mathlib

   public section
   ```
2. **Keep `Challenge.lean` pure Mathlib with zero custom definitions** (`"definition_names": []` in `comparator.json`) whenever possible:
   - Inline auxiliary quantities directly in theorem statements using standard Mathlib primitives (`Filter.Tendsto`, `Filter.atTop`, `Nat.floor`, `Nat.ceil`, `Nat.log`, `Nat.sqrt`, `Finset.lcm`, `Irrational`, `HasSum`, `tsum`).
   - **Explicit classical & zero-edge guardrails:** Always include `(hpos : ∀ n, 0 < a n)` (prevents Lean's `1 / 0 = 0` totalization artifacts), explicit `1 ≤ n` inside existential `ℕ` conclusions (prevents trivial `n = 0` witnesses — `#291` lesson), positive rational denominators/numerators (`0 < p ∧ 0 < q`), and explicit asymptotic/growth limits.
   - Mark **all** internal helpers/definitions `private` in `Solution.lean`, prune unreachable private dead-code declarations (BFS from compared theorems — `#699` lesson), and strip internal harness cycle tags (`c46`, `c80`, etc.) from public docs and headers. Only the compared headline theorems in `comparator.json` are `public`, and their names, binders, implicit/explicit arguments, and types must match `Challenge.lean` **character-for-character**.
3. **Pin toolchain & dependencies** identically to the verified validator baseline (`lean-toolchain`, `lakefile.toml`, `lake-manifest.json`, `LICENSE`, `.gitignore`).

### Phase 2: Mechanical Verification & Axiom Audit (Zero-Tolerance Gate)

Before touching metadata or prose, confirm all of the following exit `0`:
1. `Challenge.lean` compiles cleanly against the validator cache (only `sorry` warnings allowed on `Challenge.lean`).
2. `Solution.lean` compiles with **`-DwarningAsError=true`** (`EXIT: 0`, zero errors, zero warnings, zero `sorry`).
3. **Axiom check** on every single declaration in `comparator.json` (via a scratch `.lean` file in `/tmp/` importing/printing axioms): strictly a subset of `[propext, Quot.sound, Classical.choice]`.
4. **Forbidden-token scan** on `Solution.lean`: zero `sorry`, `admit`, `native_decide`, `unsafe`, `implemented_by`, `extern`, or custom `axiom`.
5. `comparator.json` specifies `challenge_module: "Challenge"`, `solution_module: "Solution"`, exact fully-qualified `theorem_names`, `definition_names: []` (or ONLY genuine `def`/`abbrev` constants — **NEVER** `structure`, `inductive`, or `class` declarations, which Palomar's comparator rejects with `"Challenge constant is not a definition"`, enforced as a hard error by `palomar_preflight.py`), `permitted_axioms: ["propext", "Quot.sound", "Classical.choice"]`, and `"enable_nanoda": true`.

### Phase 3: `formalization.yaml` v0.4 & Provenance Engineering (Anti-Rejection Doctrine)

Palomar's automated editorial reviewer (`codex:gpt-6.2-sol`) is **strictly forensic** on provenance, missing hypotheses, quantifier slips, and degenerate implications. Apply every rule below—each learned from real Palomar rejections:

1. **JSON Schema Validation:** Always validate `formalization.yaml` against `https://raw.githubusercontent.com/mathlib-initiative/formalization.yaml/main/schema/v0.4.schema.json`.
2. **`original-proof` vs `independently-proves` (Strict Selection Rule):**
   - Use `type: "original-proof"` + `relationship: "other"` (explained in `note`) **ONLY** when *every single theorem* in `comparator.json` is genuinely first-presented by this submission.
   - If **even one** compared theorem is already proved or immediately implied by prior literature/preprints/Palomar entries:
     - **Remove** `type: "original-proof"` from the accompanying paper entry (use `type: "paper"`, `relationship: "formalizes"`).
     - Mark the prior source as `relationship: "independently-proves"` (NOT `background`!).
     - Explicitly partition **first-presented contributions** vs. **independently-proved / reformulated results** in `sources[].note`.
3. **Classical Sub-Regimes & Reformulations:**
   - Never claim priority for a reformulation of a classical theorem (e.g., an Erdős–Straus product-ratio reformulation).
   - When an original theorem unifies a classical sub-regime (e.g., `c ≤ 0` / super-Sylvester / bounded product ratio) with a genuinely new regime (`c > 0` / divergent product), state that classical-vs-new boundary explicitly in `sources[].note`, `Challenge.lean`, `README.md`, and `paper/main.tex`.
4. **Ban the Word `"unconditional"` on Conditional Theorems:**
   - Never label a theorem "unconditional" when it relies on a growth limit (`a_n / a_{n-1}^2 → 1`), asymptotic limit (`b_n / 2^(2^n) → 1`), or approximation bound. Instead write *"within the `<regime>` (requiring no further rate or variation assumption)"*.
5. **Four-Surface Standalone Hypothesis Parity:**
   Palomar audits each of these four surfaces **independently**—every theorem summary on every surface MUST include ALL hypotheses (positivity `b_n > 0`, `0 < ρ < 1`, `C ≥ 0`, `∀ n` vs `∀ᶠ n`, `∃ α` vs `∀ α` quantifier order, integer-floor `⌊log₂(n+2)⌋ + 1` vs smooth `log₂`, positive integers `p_0, q_0, p_1, q_1`):
   - `Challenge.lean` module overview **and** each theorem docstring
   - `formalization.yaml` `project.description`, `status.scope`, **and** every single `alignment.statements[].note`
   - `README.md` theorem list & honest scope section
   - `paper/main.tex` Abstract, Introduction, and Theorem statements
6. **Vacuity, Degeneracy & Implication-Direction Audit (`#243` v2 & `#291` `RT3-01` lessons):**
   - **Mandatory Non-Vacuity Witness Check:** A Lean theorem can pass `lake build` and Palomar's comparator cleanly yet be mathematically vacuous (`False → P`, as caught in `#291` Round 3 `RT3-01`). For EVERY conditional theorem `H → P` in `Challenge.lean`, construct and verify at least one concrete witness satisfying `H` in Python before shipping!
   - For every theorem of shape `H → Rational → Property`, verify whether `H` actually *excludes* `Property` (for instance, an overlap growth condition contradicting a pairwise-coprime Sylvester tail). If so, explicitly document across all 4 surfaces that the theorem functions as an **irrationality criterion** ruling out rationality—never describe it merely as a "rigidity theorem" if no sequence satisfies `H ∧ Property`.
   - For every `"iff"` or parameter-interval claim, test concrete boundary/counterexample values (e.g., `α = 2, c = 1/2`) to ensure existential vs. universal quantifiers match Lean verbatim.
7. **Review-Provenance Honesty & Git Commit Hygiene (`#263` Palomar Review Lesson):**
   - NEVER use `"refereed"` or `"peer-reviewed"` in `formalization.yaml`, `README.md`, `paper/main.tex`, or `git commit` messages when `review.status == "self-assessed"`.
   - In `formalization.yaml` `review.notes`, explicitly separate: (1) manual author audit of Lean statements/proofs, vs. (2) local automated LLM-assisted `science_checker` passes on the manuscript/metadata, AND explicitly state **"No independent human peer refereeing has occurred."** (If an earlier commit message used loose wording, clarify it explicitly in `review.notes`.)
8. **Novelty Qualification, Specialist Literature & Domain-Adjective Precision (`#263` Palomar + Hančl Lesson):**
   - Never make blanket priority claims (`"nobody had this"`, `"strictly new across all theorems"`) without exhaustive specialist literature checking (e.g., Hančl and coauthors for irrationality sequences, EEES 1978 for binomial rough parts, Wu–Chen / Carofiglio–Cherubini–Gambini for harmonic numbers). Always qualify novelty modestly (`"relative to [X, Y, Z]"`, `"to our knowledge"`).
   - Explicitly distinguish classical subcases inside general theorems (e.g., bounded-product Erdős–Straus cases vs. divergent-product plateau subcases `∑ 1/m_n = ∞`).
   - Restrict descriptive adjectives (`"sub-Sylvester"`, `"monotone"`, `"regularly decaying"`) strictly to the subcases where they hold—never apply `"sub-Sylvester"` broadly to a Lean theorem whose hypotheses also permit non-monotone oscillating sequences.
9. **Prior-Art & Palomar Entry Attribution:**
   - Cite every inspected MIT/Apache-2.0 Palomar entry or external Lean library (`PrimeNumberTheoremAnd`, etc.) in both `sources` and `related_formalizations` (`relationship: "independent"` or `"adapts"`), bundling upstream license files (e.g., `LICENSE-APACHE-2.0`) and exact commit SHAs.

### Phase 4: Companion LaTeX Manuscript & arXiv Bundle (`paper/`)

1. Write `paper/main.tex` with a 1-to-1 alignment table mapping every manuscript theorem/part to its exact `Challenge.lean` identifier, and verify `formalization.yaml` `alignment.statements[].source` matches the **actual rendered** `Theorem X.Y` numbering (accounting for shared `amsthm` counters like `Remark` or `Conjecture` — `#699` lesson).
2. **Self-Contained Prose (`#699` Round 4 `RT-R4-01`):** Only genuinely computational finite checks (e.g., kernel `rfl` tables) or attributed vendored libraries (WeakPNT) may be deferred solely to Lean. Elementary auxiliary inequalities (Chebyshev bounds, mod-6 sieves, primorial bounds) must have concise self-contained proofs inline or in an Appendix.
3. Keep the abstract concise (`< 1,920` characters, math-free for arXiv compatibility) and avoid misleading shorthand (e.g., write "`Real.log`-free, `Real.rpow`-free" rather than "zero-logarithm" if `Nat.log` appears in statements).
4. Copy `Solution.lean` byte-identically to `paper/anc/<Problem>Core.lean` alongside pinned `lean-toolchain`, `lakefile.toml`, and `lake-manifest.json` (plus any upstream `LICENSE-*`).
5. **Standalone Tarball Hygiene (`#699` Round 4 `RT-R4-02`):** Generate `main.bbl` with `tectonic` + `references.bib`, then **inline `main.bbl`'s `thebibliography` block directly into `main.tex`** (keeping `references.bib` on disk as archival source, omitting `.bib` from `<problem>_arxiv.tar.gz`). Test clean-room extraction of `<problem>_arxiv.tar.gz` under `/home/sysadmin/.local/bin/tectonic main.tex` to confirm **0 errors, 0 warnings, 0 undefined citations**!

### Phase 5: Mandatory 3-Gate Adversarial Audit (`science_checker`: Preflight + Palomar Red-Team + arXiv Auditor v4.0)

**NEVER push a final Palomar commit SHA without running ALL THREE gates below (never rely on a single prompt!):**

#### Gate A — Deterministic Palomar & arXiv Preflight (Fast, Mandatory Every Time)
Run both deterministic scripts using `science_checker`'s dedicated `.venv`:
```bash
# 1. Palomar-specific schema, bijection, parity, provenance, git-log, numbering, and tarball gate
/home/sysadmin/Documents/github/science_checker/.venv/bin/python3 \
  /home/sysadmin/Documents/github/science_checker/scripts/palomar_preflight.py \
  /abs/path/to/<problem>-palomar

# 2. arXiv Auditor v4.0 Stage-1 deterministic preflight (TeX, Lean, citations, arXiv packaging)
/home/sysadmin/Documents/github/science_checker/.venv/bin/python3 \
  /home/sysadmin/Documents/github/science_checker/scripts/run_deterministic_preflight.py \
  /abs/path/to/<problem>-palomar/paper \
  --out-dir /abs/path/to/<artifactDir>/scratch/audit_<problem>
```
*(Write preflight outputs to `<artifactDir>/scratch/` so temporary audit logs are NEVER committed to the public Palomar repo!)*

#### Gate B — 5-Phase Hostile Palomar Editorial Red-Team Workflow (Mandatory Before Every Palomar Submission!)
Launch the dedicated multi-agent Palomar Red-Team workflow using `run_workflow` (simulating Palomar's `codex:gpt-6.2-sol` reviewer with 4 blinded parallel specialists, live Lean `-DwarningAsError=true` + `#print axioms`, non-vacuity Python fuzzing, 4-surface parity audit, provenance/git-log audit, BFS dead-code audit, hostile Red-Team adjudication, and Phase 5 fact-checking):
```python
run_workflow(
    ScriptPath="/home/sysadmin/Documents/github/science_checker/scripts/palomar_audit_workflow.py",
    Description="Run full 5-phase Hostile Palomar Editorial Red-Team audit",
    Args={
        "repo_path": "/abs/path/to/<problem>-palomar",
        "output_report_path": "/abs/path/to/<artifactDir>/scratch/<problem>_Palomar_Audit_Report.md",
        "run_lean_check": True,
        "redteam_model": "inherit",
    },
)
```
- Must achieve **`verdict == "ACCEPT_FIRST_SHOT"`** (`BLOCKING == 0`, live Lean `exit 0`, zero non-standard axioms) before submitting to Palomar!

#### Gate C — Full 6-Phase `science_checker` (arXiv Auditor v4.0) Multi-Agent Referee Workflow (Mandatory Before First Submission & arXiv Upload)
Read `/home/sysadmin/Documents/github/science_checker/SKILL.md` and launch the full cold-room + quantifier-fuzzing + dual-method red-team + fact-check referee workflow on `paper/` using `run_workflow`:
```python
run_workflow(
    ScriptPath="/home/sysadmin/Documents/github/science_checker/scripts/arxiv_audit_workflow.py",
    Description="Run full 6-phase Science Checker (arXiv Auditor v4.0) referee validation before Palomar & arXiv submission",
    Args={
        "target_path": "/abs/path/to/<problem>-palomar/paper",
        "main_tex": "main.tex",
        "output_report_path": "/abs/path/to/<artifactDir>/scratch/<problem>_Audit_Report_v4.md",
        "redteam_model": "inherit",
    },
)
```
- Fix **all** `CRITICAL` and `MAJOR` findings (plus every Gate B `BLOCKING` finding), re-run Gate A, recompile `main.pdf` + `<problem>_arxiv.tar.gz`, and verify cleanly before committing.

### Phase 6: GitHub Publication & Palomar Submission Handoff

1. Verify `git status` is clean of scratch/audit artifacts (`.lake/`, `.audit_preflight/`, temporary files).
2. Switch `gh` to `dionyziuz`, push `dionyziuz/<problem>-palomar`, record the exact 40-char HEAD commit SHA, update:
   - `/home/sysadmin/Documents/github/proof_harness/papers/README.md`
   - `/home/sysadmin/Documents/github/dionyziuz/README.md`
3. **Immediately restore** `gh auth switch --user edwinjongsma`.
4. Give the user the exact submission fields for `https://submit.palomar-registry.org/`:
   - **Repository:** `dionyziuz/<problem>-palomar`
   - **Commit SHA:** `<40-char SHA>`
   - **Comparator config path:** `comparator.json`
   - **Existing Palomar ID:** *(leave blank for new submissions; only fill if updating an already-public registry entry)*

### Phase 7: Status Tracking, Review Iteration & Badge Minting

1. When the user returns the private status URL `https://submit.palomar-registry.org/s#<64-hex-token>`, record it in:
   `/home/sysadmin/Documents/github/proof_harness/data/personal/numbertheory/palomar_<problem>_submission.md`
2. Check status/review programmatically when requested:
   ```bash
   curl -sS -H "Authorization: Bearer <token>" https://submit.palomar-registry.org/api/submission
   curl -sS -H "Authorization: Bearer <token>" https://submit.palomar-registry.org/api/review
   ```
3. If editorial review identifies any problem:
   - Apply every requested fix consistently across ALL 4 surfaces (`Challenge.lean`, `formalization.yaml`, `README.md`, `paper/main.tex` + recompiled `main.pdf` & tarball).
   - Re-run `palomar_preflight.py`, push a new commit SHA, and instruct the user to abandon/withdraw the old submission and submit the new SHA (keeping Existing Palomar ID blank).
4. Once registered (`registered_url` populated with `PALOMAR-YYYY-MM-DD-XXXXXX`), add a clickable Palomar Registry badge to `<problem>-palomar/README.md`, `proof_harness/README.md`, and `dionyziuz/README.md`.
