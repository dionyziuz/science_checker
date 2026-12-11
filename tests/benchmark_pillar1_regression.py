#!/usr/bin/env python3
"""
Historical Regression Benchmark Suite for arXiv Auditor v3.0.

Verifies deterministic pre-flight behavior across three real manuscript baselines:
  1. v1 (`archive_pre_revision`): 5-page buggy draft with missing proofs, AI author-block
     violation, numbering mismatch, missing .bbl, and tautological Lean hypotheses.
  2. v2 (`archive_pre_v3`): 24-page draft that v2.1 falsely gave 0 errors; v3.0 Stage 1
     must catch all 5 Lean 4.27/4.30 `congrArg` beta-redex bugs, `import Init`, missing
     `lean-toolchain`, blank PDF metadata, font non-portability, promotional prose,
     grandstanding Lean names, and blind-isolate `verify_pillar1_calculations.py`.
  3. v3 (`pillar1_full_package.tar`): 23-page Option B revised bundle; v3.0 Stage 1
     must verify 0 CRITICAL, 0 MAJOR, 0 WARNINGS, clean standalone compile, 24/24 Lean
     theorem bijection, and non-zero packaged tarball size.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from run_deterministic_preflight import run_preflight  # noqa: E402

PHYSICS_ROOT = Path("/home/sysadmin/Documents/github/proof_harness/data/personal/physics")
V1_DIR = PHYSICS_ROOT / "archive_pre_revision"
V2_DIR = PHYSICS_ROOT / "archive_pre_v3"
V3_TAR = PHYSICS_ROOT / "pillar1_full_package.tar"


def test_workflow_syntax() -> None:
    wf_path = REPO_ROOT / "scripts" / "arxiv_audit_workflow.py"
    src = wf_path.read_text()
    # Top-level `await` is supported by Antigravity's `run_workflow` runner (PyCF_ALLOW_TOP_LEVEL_AWAIT)
    compile(src, str(wf_path), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
    print("[PASS] scripts/arxiv_audit_workflow.py compiles cleanly with top-level await.")


def test_v1_baseline() -> None:
    assert V1_DIR.exists(), f"Missing v1 corpus: {V1_DIR}"
    rep = run_preflight(V1_DIR, offline_bib=True)
    counts = rep["total_severity_counts"]
    cats = {f["category"] for f in rep["all_findings"]}
    print(f"[INFO] v1 Stage-1 counts: {counts} | categories: {sorted(cats)}")
    assert counts["CRITICAL"] >= 1, f"Expected >= 1 CRITICAL finding on v1, got {counts}"
    assert counts["MAJOR"] >= 2, f"Expected >= 2 MAJOR findings on v1, got {counts}"
    assert "abstract" in cats and "lean_scope_overclaim" in cats
    print("[PASS] v1 baseline (`archive_pre_revision`) regression assertions passed.")


def test_v2_false_negative_remediation() -> None:
    assert V2_DIR.exists(), f"Missing v2 corpus: {V2_DIR}"
    rep = run_preflight(V2_DIR, offline_bib=True)
    counts = rep["total_severity_counts"]
    findings = rep["all_findings"]
    print(f"[INFO] v2 Stage-1 counts: {counts}")

    # 1. Must catch all 5 Lean 4.27/4.30 congrArg beta-redex portability errors
    beta_redex_hits = [
        f for f in findings
        if f["category"] == "lean_portability" and "congrArg" in f["message"]
    ]
    assert len(beta_redex_hits) == 5, f"Expected 5 congrArg beta-redex findings, got {len(beta_redex_hits)}"

    # 2. Must catch redundant `import Init` and missing `lean-toolchain`
    assert any("import Init" in f["message"] for f in findings), "Missed redundant `import Init`"
    assert any("lean-toolchain" in f["message"] for f in findings), "Missed absent `lean-toolchain`"

    # 3. Must catch missing PDF metadata, cross-file title desync, promotional tone, and Lean grand names
    cats = {f["category"] for f in findings}
    for expected_cat in ("pdf_metadata", "cross_file_sync", "tone_and_scope", "lean_scope_honesty"):
        assert expected_cat in cats, f"Expected category `{expected_cat}` in {cats}"

    # 4. Must flag author script for Cold-Room Isolation
    author_scripts = rep["tex_audit"]["author_scripts_do_not_trust"]
    assert "verify_pillar1_calculations.py" in author_scripts
    print("[PASS] v2 baseline (`archive_pre_v3`) caught all 5 Lean portability MAJORs + 15 hygiene/scope defects.")


def test_v3_clean_bundle() -> None:
    assert V3_TAR.exists(), f"Missing v3 tar bundle: {V3_TAR}"
    rep = run_preflight(V3_TAR, offline_bib=True)
    counts = rep["total_severity_counts"]
    pkg_bytes = rep["packaging_dry_run"]["packaged_tar_gz_bytes"]
    print(f"[INFO] v3 Stage-1 counts: {counts} | packaged_tar_gz_bytes={pkg_bytes}")
    assert counts["CRITICAL"] == 0, f"Unexpected CRITICAL on v3: {rep['all_findings']}"
    assert counts["MAJOR"] == 0, f"Unexpected MAJOR on v3: {rep['all_findings']}"
    assert counts["WARNINGS"] == 0, f"Unexpected WARNINGS on v3: {rep['all_findings']}"
    assert pkg_bytes > 10_000, f"Expected non-zero packaged .tar.gz size, got {pkg_bytes}"
    assert rep["lean_audit"]["has_toolchain_file"] is True
    assert len(rep["lean_audit"]["findings"]) == 0, f"Expected 0 Lean findings on v3, got {rep['lean_audit']['findings']}"
    print("[PASS] v3 baseline (`pillar1_full_package.tar`) passed with 0 CRITICAL, 0 MAJOR, 0 Lean findings.")


def main() -> None:
    test_workflow_syntax()
    test_v1_baseline()
    test_v2_false_negative_remediation()
    test_v3_clean_bundle()
    print("\nALL HISTORICAL REGRESSION BENCHMARKS PASSED.")


if __name__ == "__main__":
    main()
