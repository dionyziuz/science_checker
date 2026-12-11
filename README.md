# Science Checker (arXiv Auditor v4.0 + Palomar Registry Gatekeeper)

Unified 6-phase cold-room, quantifier-fuzzing, transverse-regularity, dual-method red-team, and exhaustively fact-checked academic referee & formal-verification gatekeeper for LaTeX (`.tex`), arXiv/journal manuscripts, and Lean 4 / Mathlib **Palomar Registry** (`palomar-registry.org`) repositories.

## What Changed in v4.0

Earlier v3.0 audits still risked missing brand-new failure modes outside static trap checklists: negative-sign bound violations ($|\zeta| \le Z_{\max}$ tested only on $\zeta > 0$), transverse spacetime singularities ($\langle{:}T_{VV}{:}\rangle \propto \ln(1/|V|)$ when only intrinsic $T_{UU}$ was checked), equation-to-prose sign flips ($\dot{S}_{\mathrm{vN}} = 0$ & $\mathcal{A}_\infty$ vs. $\mathcal{A}_{\mathrm{bif}}$), circular headline benchmarks, author-script magic-number assertions, and deleted verification artifacts.

**arXiv Auditor v4.0** closes all of these gaps through a **6-Phase Adversarial Referee Architecture**:

1. **Phase 1 — Expanded Deterministic Pre-Flight (`scripts/run_deterministic_preflight.py`)**:
   - **`scripts/tex_structural_audit.py`**: Standalone no-`.bib` compilation (`tectonic` / `pdflatex`), `pdfinfo` metadata & `pdftotext` checks, `\hbox`/`\vbox` & suppression-hack scan, 1,920-char plain-text abstract gate, **exact numbered-equation counting & `.md` parity**, **TikZ `plot coordinates` extraction**, **author-script static hygiene scan** (hard-coded magic floats & negative-parameter coverage), **bundled companion doc scan**, monolithic theorem-block density, and `.md`/`.lean` title sync.
   - **`scripts/lean_audit.py`**: `lean -DwarningAsError=true`, prepended-header check, `import Init` & `lean-toolchain` checks, Lean 4.27/4.30 `congrArg` $\beta$-redex portability detector, `#print axioms` audit, tautology/grand-naming detector, and 1-to-1 `.tex` $\leftrightarrow$ `.lean` bijection.
   - **`paper-preflight`** + **`arxiv_latex_cleaner`** + **`arXivIt`**.
   - **Persistent Artifact Preservation**: Never deletes verification scripts; preserves `audit_artifacts_<stem>_<timestamp>/` (`stage1/`, `verify/`, `redteam/`, `factcheck/`, `draft/`) and supports `prior_audit_dir` regression chaining.

2. **Phase 2 — 4 Parallel Blinded Cold-Room Specialists (`scripts/arxiv_audit_workflow.py`)**:
   - **Specialist 1 (`Cold-Room Symbolic, Quadrature & Quantifier Fuzzer`)**: Independent SymPy/NumPy/SciPy re-derivation of every equation, mechanical `sp.solve` verification of every prose equation deduction, **mandatory `scipy.optimize` / grid fuzzing over negative signs, localized annuli, constant profiles, and marginal exponents**, and TikZ plotted-point verification.
   - **Specialist 2 (`Spacetime Regularity, Boundary & Adversarial Toy-Model Attacker`)**: Armed with [`references/physics_math_trap_catalog.md`](./references/physics_math_trap_catalog.md) (**30 traps** as a floor, not a ceiling), probes **transverse/bulk regularity** ($T_{VV}, T_{UV}$, generic null cones, past horizons, zero modes) and runs independent $4\times 4$/$6\times 6$ density-matrix and $N=48$ oscillator tests from raw definitions.
   - **Specialist 3 (`Definitions, Circularity, Closure, Lean & Literature Referee`)**: Audits every headline term/symbol for definitions & circularity, grades explicit/hidden hypotheses on the 4-Tier Rubric, audits Lean `Int`-vs-`Real` honesty & cocycle order, checks uncited foundational prior art & literature attribution via web search, and evaluates journal fit & AI-assistance disclosure.
   - **Specialist 4 (`Author Script, Changelog & Bundled-Artifact Auditor`)**: Isolated exclusively to execute `verify_*.py`, diff its numbers against independent quadrature, expose hard-coded magic numbers / positive-only bias / actual equation coverage, and audit any bundled `.md` summary, changelog, or self-audit report.

3. **Phase 3 — Independent Hostile Red-Team Pass (`redteam/`)**:
   - Attacks **both** the manuscript **and** Phase 2's findings (catching auditor false positives and overbroad claims).
   - Independently re-derives every surviving `CRITICAL`/`MAJOR` finding by a **second, different mathematical method** (`redteam/redteam_verify.py`).
   - **Zero-Findings Red-Flag Trigger**: Automatically escalates into a mandatory hostile sweep if Phase 2 reports `0` CRITICAL/MAJOR on a dense manuscript ($\ge 10$ pages or $\ge 20$ numbered equations).

4. **Phase 4 — Lead Referee Draft Synthesis (`draft/`)**:
   - Synthesizes a candid referee report ("Should it be sent to a journal?", "What I checked, and what I could not", 6-status scorecard, detailed counterexamples + repair cost, novelty/venue fit, Lean/script/bundled-audit critique, line-by-line slips, Appendix A Verification Log + Candid Disclosures, Appendix B Artifact Manifest).

5. **Phase 5 — Exhaustive Automated Fact-Check Pass (`factcheck/`)**:
   - Audits **every number, count, equation/table index, line reference, verbatim quote, and scope statement** in the draft report directly against `.tex`, `.lean`, `.py`, and JSON logs before emitting the final report.

---

## Repository Structure

```text
science_checker/
├── SKILL.md                                  # Antigravity `science-checker` skill instructions & v4.0 template
├── skills/
│   └── palomar-submission/SKILL.md           # Antigravity `palomar-submission` end-to-end packaging & review runbook
├── README.md                                 # Architecture & CLI usage guide
├── requirements.txt                          # Python dependencies (.venv)
├── references/
│   └── physics_math_trap_catalog.md          # 30-trap adversarial physics/math reference catalog
├── scripts/
│   ├── palomar_preflight.py                  # Deterministic Palomar v0.4 schema, bijection, parity & prose-trap gate
│   ├── run_deterministic_preflight.py        # Unified Stage-1 deterministic CLI (dirs & .tar/.zip)
│   ├── tex_structural_audit.py               # Deterministic LaTeX, PDF, TikZ, eq-count & script-scan auditor
│   ├── lean_audit.py                         # Deterministic Lean 4 portability, axioms & bijection auditor
│   └── arxiv_audit_workflow.py               # 6-Phase multi-agent Antigravity `run_workflow` script
├── tests/
│   └── benchmark_pillar1_regression.py       # Historical regression suite (v1, v2, v4 baselines)
└── vendor/
    └── arXivIt/arXivIt.py                    # Vendored arXiv tarball validator
```

---

## Quickstart

### 1. Run Deterministic Palomar Registry Gatekeeper

```bash
/home/sysadmin/Documents/github/science_checker/.venv/bin/python3 \
  /home/sysadmin/Documents/github/science_checker/scripts/palomar_preflight.py \
  /path/to/<problem>-palomar
```

### 2. Run Deterministic Stage-1 arXiv/TeX/Lean Pre-Flight (Directory or `.tar` Bundle)

```bash
/home/sysadmin/Documents/github/science_checker/.venv/bin/python3 \
  /home/sysadmin/Documents/github/science_checker/scripts/run_deterministic_preflight.py \
  /path/to/paper_dir_or_bundle.tar \
  --out-dir /tmp/preflight_out
```

### 3. Run Full 6-Phase Multi-Agent Referee Workflow (Inside Antigravity)

```python
run_workflow(
    ScriptPath="/home/sysadmin/Documents/github/science_checker/scripts/arxiv_audit_workflow.py",
    Description="Full 6-phase Science Checker (arXiv Auditor v4.0) referee validation",
    Args={
        "target_path": "/abs/path/to/paper_dir_or_bundle.tar",
        "output_report_path": "/abs/path/to/Audit_Report_v4.md",
        "redteam_model": "inherit",  # or "pro"
    },
)
```

### 4. Run Historical Regression Suite

```bash
/home/sysadmin/Documents/github/science_checker/.venv/bin/python3 \
  /home/sysadmin/Documents/github/science_checker/tests/benchmark_pillar1_regression.py
```
