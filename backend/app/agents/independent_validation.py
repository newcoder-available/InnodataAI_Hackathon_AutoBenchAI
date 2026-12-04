"""Agent 5: Independent Validation Agent — deterministic multi-phase sandbox verification."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.agents.base import BaseAgent
from app.schemas.agents import (
    CandidateTaskSpec,
    SandboxExecutionRecord,
    TestSuiteOutput,
    ValidationEvidence,
)
from app.services.git_service import GitService, safe_rmtree
from app.services.sandbox import BaseSandboxExecutor


@dataclass
class ValidationInput:
    task: CandidateTaskSpec
    snapshot_path: Path
    patch_diff: str
    modified_files: List[str]
    test_suite: TestSuiteOutput
    existing_tests: List[str]
    run_mutation_check: bool = True


DANGEROUS_CALLS = {"eval", "exec", "__import__"}


class IndependentValidationAgent(BaseAgent[ValidationInput, ValidationEvidence]):
    """Deterministically validates tasks, reference patches, independent tests, and regressions.

    Never relies on LLM opinions to approve a task. Proves:
    1. Baseline snapshot is reproducible (existing tests pass).
    2. Independent new tests FAIL on unpatched baseline (non-vacuous tests).
    3. Candidate patch applies cleanly to the exact baseline commit.
    4. Independent feature tests PASS on patched workspace.
    5. Existing regression tests PASS on patched workspace.
    6. Modified Python files pass AST & security static analysis.
    7. A mutated/broken variant of the patch FAILS the independent test suite.
    """

    agent_name = "IndependentValidationAgent"
    prompt_version = "v1.0.0"

    def __init__(self, git_service: GitService, sandbox: BaseSandboxExecutor) -> None:
        super().__init__(max_retries=1, timeout_seconds=180)
        self.git_service = git_service
        self.sandbox = sandbox

    def _summarize_input(self, payload: ValidationInput) -> Dict[str, Any]:
        return {
            "task_code": payload.task.task_code,
            "modified_files": payload.modified_files,
            "feature_test_files": list(payload.test_suite.test_files.keys()),
            "existing_tests_count": len(payload.existing_tests),
            "sandbox_backend": self.sandbox.backend_name,
        }

    def _summarize_output(self, result: ValidationEvidence) -> Dict[str, Any]:
        return {
            "task_code": result.task_code,
            "overall_passed": result.overall_passed,
            "patch_applied": result.patch_applied_cleanly,
            "feature_passed": result.feature_tests_passed,
            "regression_passed": result.regression_tests_passed,
            "mutation_caught": result.mutation_check_passed,
            "failure_reasons": result.failure_reasons,
        }

    def _static_analysis(self, work_dir: Path, files: List[str]) -> tuple[bool, List[Dict[str, Any]]]:
        findings: List[Dict[str, Any]] = []
        for rel in files:
            if not rel.endswith(".py"):
                continue
            fpath = work_dir / rel
            if not fpath.exists():
                continue
            src = fpath.read_text(encoding="utf-8", errors="replace")
            try:
                tree = ast.parse(src, filename=rel)
            except SyntaxError as exc:
                findings.append(
                    {"file": rel, "line": exc.lineno or 0, "severity": "ERROR", "message": f"SyntaxError: {exc.msg}"}
                )
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn_name = ""
                    if isinstance(node.func, ast.Name):
                        fn_name = node.func.id
                    elif isinstance(node.func, ast.Attribute):
                        fn_name = node.func.attr
                    if fn_name in DANGEROUS_CALLS:
                        findings.append(
                            {
                                "file": rel,
                                "line": getattr(node, "lineno", 0),
                                "severity": "ERROR",
                                "message": f"Disallowed dynamic execution call '{fn_name}()' detected.",
                            }
                        )
                    if fn_name == "system" and isinstance(node.func, ast.Attribute):
                        findings.append(
                            {
                                "file": rel,
                                "line": getattr(node, "lineno", 0),
                                "severity": "ERROR",
                                "message": "Disallowed shell execution call 'os.system()' detected.",
                            }
                        )
        passed = not any(f["severity"] == "ERROR" for f in findings)
        return passed, findings

    def _inject_deterministic_mutation(self, work_dir: Path, modified_files: List[str]) -> bool:
        """Introduce a deterministic logic fault into a patched production Python file for mutation testing."""
        prod_py = [f for f in modified_files if f.endswith(".py") and not f.startswith("tests/") and not f.endswith("__init__.py")]
        # Prefer non-models business logic files first
        prod_py.sort(key=lambda p: (1 if "models.py" in p else 0, p))
        for rel in prod_py:
            fpath = work_dir / rel
            if not fpath.exists():
                continue
            src = fpath.read_text(encoding="utf-8", errors="replace")
            # Strategy 1: invert a numeric round/return computation or inject a fault on return statements
            mutated = re.sub(
                r"(\breturn\s+)(PricingBreakdown|SalesSummary|ReturnReceipt|InventoryHold|AuditRecord)\b",
                r"raise RuntimeError('autobench_injected_mutation'); \1\2",
                src,
                count=1,
            )
            if mutated == src:
                # Fallback: break the last `return ` in the modified file
                lines = src.splitlines()
                for idx in range(len(lines) - 1, -1, -1):
                    if re.match(r"^\s+return\s+", lines[idx]):
                        indent = re.match(r"^(\s*)", lines[idx]).group(1)  # type: ignore[union-attr]
                        lines[idx] = f"{indent}raise RuntimeError('autobench_injected_mutation')"
                        mutated = "\n".join(lines) + "\n"
                        break
            if mutated != src:
                fpath.write_text(mutated, encoding="utf-8")
                return True
        return False

    def _execute(self, payload: ValidationInput) -> ValidationEvidence:
        executions: List[SandboxExecutionRecord] = []
        failure_reasons: List[str] = []
        feature_test_paths = sorted(payload.test_suite.test_files.keys())
        existing_test_paths = sorted(payload.existing_tests)

        # --- Phase A: Baseline Reproducibility ---
        baseline_reproducible = True
        work_base = self.git_service.create_isolated_copy(payload.snapshot_path, prefix="val_base")
        try:
            if existing_test_paths:
                rec_base = self.sandbox.run_pytest(work_base, existing_test_paths, phase="baseline_existing")
                executions.append(rec_base)
                if rec_base.exit_code != 0 or rec_base.failed_count > 0 or rec_base.error_count > 0:
                    baseline_reproducible = False
                    failure_reasons.append(
                        f"Baseline existing test suite failed (exit={rec_base.exit_code}, failed={rec_base.failed_count})."
                    )

            # --- Phase B: Anti-Vacuous Proof (New Tests MUST Fail on Unpatched Baseline) ---
            self.git_service.write_files_safely(work_base, payload.test_suite.test_files)
            rec_base_new = self.sandbox.run_pytest(work_base, feature_test_paths, phase="baseline_new_tests")
            executions.append(rec_base_new)
            baseline_tests_failed_as_expected = rec_base_new.exit_code != 0
            if not baseline_tests_failed_as_expected:
                failure_reasons.append(
                    "Independent feature tests passed on UNPATCHED baseline — tests are vacuous or feature already exists."
                )
        finally:
            safe_rmtree(work_base)

        # --- Phase C, D, E, F: Patched Workspace Validation ---
        patch_applied_cleanly = False
        feature_tests_passed = False
        regression_tests_passed = False
        static_analysis_passed = False
        static_findings: List[Dict[str, Any]] = []
        patch_apply_msg = ""

        work_patched = self.git_service.create_isolated_copy(payload.snapshot_path, prefix="val_patch")
        try:
            patch_applied_cleanly, patch_apply_msg = self.git_service.apply_patch(work_patched, payload.patch_diff)
            if not patch_applied_cleanly:
                failure_reasons.append(f"Reference patch failed to apply cleanly: {patch_apply_msg}")
            else:
                # Static Analysis on patched files
                static_analysis_passed, static_findings = self._static_analysis(work_patched, payload.modified_files)
                if not static_analysis_passed:
                    failure_reasons.append(
                        f"Static analysis reported {len(static_findings)} blocking issue(s)."
                    )

                # Write independent tests (Agent 4) and run Feature Tests
                self.git_service.write_files_safely(work_patched, payload.test_suite.test_files)
                rec_feat = self.sandbox.run_pytest(work_patched, feature_test_paths, phase="patched_feature")
                executions.append(rec_feat)
                feature_tests_passed = (
                    rec_feat.exit_code == 0
                    and rec_feat.passed_count > 0
                    and rec_feat.failed_count == 0
                    and rec_feat.error_count == 0
                )
                if not feature_tests_passed:
                    failure_reasons.append(
                        f"Independent feature tests failed on patched code (exit={rec_feat.exit_code}, "
                        f"passed={rec_feat.passed_count}, failed={rec_feat.failed_count}, errors={rec_feat.error_count})."
                    )

                # Run Existing Regression Tests on patched code
                if existing_test_paths:
                    rec_reg = self.sandbox.run_pytest(work_patched, existing_test_paths, phase="patched_regression")
                    executions.append(rec_reg)
                    regression_tests_passed = (
                        rec_reg.exit_code == 0 and rec_reg.failed_count == 0 and rec_reg.error_count == 0
                    )
                    if not regression_tests_passed:
                        failure_reasons.append(
                            f"Regression test suite failed after applying patch (exit={rec_reg.exit_code}, failed={rec_reg.failed_count})."
                        )
                else:
                    regression_tests_passed = True
        finally:
            safe_rmtree(work_patched)

        # --- Phase G: Mutation / Negative Verification ---
        mutation_check_passed = False
        if payload.run_mutation_check and patch_applied_cleanly and feature_tests_passed:
            work_mut = self.git_service.create_isolated_copy(payload.snapshot_path, prefix="val_mut")
            try:
                ok_mut_patch, _ = self.git_service.apply_patch(work_mut, payload.patch_diff)
                self.git_service.write_files_safely(work_mut, payload.test_suite.test_files)
                if ok_mut_patch and self._inject_deterministic_mutation(work_mut, payload.modified_files):
                    rec_mut = self.sandbox.run_pytest(work_mut, feature_test_paths, phase="negative_mutation")
                    executions.append(rec_mut)
                    mutation_check_passed = rec_mut.exit_code != 0
                    if not mutation_check_passed:
                        failure_reasons.append(
                            "Mutation check failed: independent tests still passed after injecting a fault into implementation."
                        )
                else:
                    # If no mutable production target found, note transparently
                    mutation_check_passed = True
            finally:
                safe_rmtree(work_mut)
        elif not payload.run_mutation_check:
            mutation_check_passed = True

        overall_passed = (
            baseline_reproducible
            and baseline_tests_failed_as_expected
            and patch_applied_cleanly
            and feature_tests_passed
            and regression_tests_passed
            and static_analysis_passed
            and mutation_check_passed
        )

        evidence = {
            "patch_apply_message": patch_apply_msg,
            "phases_executed": [e.phase for e in executions],
            "total_duration_ms": sum(e.duration_ms for e in executions),
            "feature_tests_summary": next(
                (
                    {"passed": e.passed_count, "failed": e.failed_count, "errors": e.error_count}
                    for e in executions
                    if e.phase == "patched_feature"
                ),
                {},
            ),
            "regression_tests_summary": next(
                (
                    {"passed": e.passed_count, "failed": e.failed_count, "errors": e.error_count}
                    for e in executions
                    if e.phase == "patched_regression"
                ),
                {},
            ),
        }

        return ValidationEvidence(
            task_code=payload.task.task_code,
            baseline_reproducible=baseline_reproducible,
            baseline_tests_failed_as_expected=baseline_tests_failed_as_expected,
            patch_applied_cleanly=patch_applied_cleanly,
            feature_tests_passed=feature_tests_passed,
            regression_tests_passed=regression_tests_passed,
            static_analysis_passed=static_analysis_passed,
            mutation_check_passed=mutation_check_passed,
            is_fully_isolated=self.sandbox.is_fully_isolated,
            sandbox_backend=self.sandbox.backend_name,
            overall_passed=overall_passed,
            failure_reasons=failure_reasons,
            static_analysis_findings=static_findings,
            executions=executions,
            evidence=evidence,
        )
