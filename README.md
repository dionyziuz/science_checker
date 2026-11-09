# arXiv Checker & Auditor

Automated academic auditor and submission readiness verification pipeline for LaTeX manuscripts prior to arXiv submission.

## Skill Integration

The skill is defined in [`SKILL.md`](./SKILL.md), adhering to the **arXiv Auditor** persona:
- Uncompromising, adversarial review posture.
- Three evaluation pillars:
  1. Structural LaTeX hygiene & sanitization.
  2. Mathematical / algebraic symbolic verification (`SymPy`, `NumPy`, `SciPy`).
  3. Deep conceptual & scientific logic critique.
- Mandatory structured output report template with severity ledgers, claim scorecards, parameter tables, and symbolic appendices.

---

## Tool Arsenal

The audit pipeline orchestrates three specialized tools:

1. **`paper-preflight`** ([GitHub](https://github.com/amos689/paper-preflight)):
   - Automated reference integrity gate.
   - Validates citations against Crossref, arXiv, DBLP, PubMed, OpenAlex, and DataCite.
   - Catches retractions, corrections, and outdated preprint citations.

2. **`arxiv-latex-cleaner`** ([GitHub](https://github.com/google-research/arxiv-latex-cleaner)):
   - LaTeX source code sanitization by Google Research.
   - Strips comments, draft macros (`\todo`), and auxiliary build artifacts.
   - Resizes and compresses images to meet arXiv bundle size requirements.

3. **`arXivIt`** ([GitHub](https://github.com/jaateixeira/arXivIt)):
   - Verifies arXiv filename compliance (ASCII rules).
   - Validates `.bbl` root-pairing.
   - Packages clean, upload-ready `.tar.gz` archive.

---

## Environment Setup & Quickstart

```bash
# Setup venv and install dependencies
uv venv .venv
source .venv/bin/activate
uv pip install -r requirements.txt

# Run paper-preflight reference verification
paper-preflight check /path/to/latex_paper/

# Sanitize LaTeX sources
arxiv_latex_cleaner /path/to/latex_paper/

# Validate and package into arXiv-ready bundle
python3 vendor/arXivIt/arXivIt.py /path/to/latex_paper_arXiv/
```
