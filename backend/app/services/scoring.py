"""Explainable 7-Dimension Task Quality Scoring Engine with Mandatory Hard-Gate Overrides."""

from __future__ import annotations

from typing import Dict, List, Optional

from app.core.config import ScoringPolicyConfig
from app.schemas.agents import (
    CandidateTaskSpec,
    QualityScoreResult,
    TaskDiversityVerdict,
    TestSuiteOutput,
    ValidationEvidence,
)


class TaskQualityScoringEngine:
    """Computes explainable per-dimension scores and enforces mandatory validation gates.

    Key rule: Mandatory validation failures ALWAYS override any high aggregate score.
    """

    def __init__(self, policy: Optional[ScoringPolicyConfig] = None) -> None:
        self.policy = policy or ScoringPolicyConfig()

    def score(
        self,
        task: CandidateTaskSpec,
        diversity_verdict: Optional[TaskDiversityVerdict],
        test_suite: Optional[TestSuiteOutput],
        validation: Optional[ValidationEvidence],
    ) -> QualityScoreResult:
        explanations: Dict[str, str] = {}
        mandatory_overrides: List[str] = []

        # 1. Requirement Clarity (0-100)
        if diversity_verdict is not None:
            clarity = diversity_verdict.clarity_score
            if diversity_verdict.ambiguity_flags:
                explanations["requirement_clarity"] = (
                    f"Score {clarity:.1f}: flagged {len(diversity_verdict.ambiguity_flags)} clarity note(s)."
                )
            else:
                explanations["requirement_clarity"] = (
                    f"Score {clarity:.1f}: unambiguous specification with {len(task.acceptance_criteria)} criteria and {len(task.edge_cases)} edge case(s)."
                )
        else:
            clarity = min(100.0, 65.0 + len(task.acceptance_criteria) * 6.0 + len(task.edge_cases) * 4.0)
            explanations["requirement_clarity"] = f"Score {clarity:.1f}: evaluated from specification structure."

        # 2. Solvability (0-100)
        if validation is None:
            solvability = 0.0
            explanations["solvability"] = "Score 0.0: no validation run executed."
            mandatory_overrides.append("Validation was not executed.")
        else:
            solvability = 0.0
            if validation.patch_applied_cleanly:
                solvability += 40.0
            if validation.feature_tests_passed:
                solvability += 50.0
            if validation.static_analysis_passed:
                solvability += 10.0
            explanations["solvability"] = (
                f"Score {solvability:.1f}: patch_applied={validation.patch_applied_cleanly}, "
                f"feature_tests_passed={validation.feature_tests_passed}, static_clean={validation.static_analysis_passed}."
            )

        # 3. Testability (0-100)
        if test_suite is None:
            testability = 0.0
            explanations["testability"] = "Score 0.0: no independent test suite generated."
        else:
            cov_pct = float(test_suite.coverage_report.get("criteria_coverage_pct", 0.0))
            blinded_bonus = 15.0 if test_suite.blinded_from_implementation else 0.0
            testability = round(min(100.0, cov_pct * 0.85 + blinded_bonus), 2)
            explanations["testability"] = (
                f"Score {testability:.1f}: {cov_pct:.1f}% acceptance criteria mapped; "
                f"blinded_from_implementation={test_suite.blinded_from_implementation}."
            )

        # 4. Test Quality (0-100)
        if test_suite is None or validation is None:
            test_quality = 0.0
            explanations["test_quality"] = "Score 0.0: missing test suite or validation evidence."
        else:
            cats = set(test_suite.coverage_report.get("categories_covered", []))
            cat_score = min(40.0, len(cats) * 10.0)
            count_score = min(20.0, test_suite.total_tests * 4.0)
            anti_vacuous_score = 20.0 if validation.baseline_tests_failed_as_expected else 0.0
            mutation_score = 20.0 if validation.mutation_check_passed else 0.0
            test_quality = round(min(100.0, cat_score + count_score + anti_vacuous_score + mutation_score), 2)
            explanations["test_quality"] = (
                f"Score {test_quality:.1f}: {test_suite.total_tests} tests across {len(cats)} categories; "
                f"failed_on_baseline={validation.baseline_tests_failed_as_expected}, "
                f"mutation_caught={validation.mutation_check_passed}."
            )

        # 5. Regression Safety (0-100)
        if validation is None:
            regression_safety = 0.0
            explanations["regression_safety"] = "Score 0.0: regression checks not executed."
        else:
            regression_safety = 0.0
            if validation.regression_tests_passed:
                regression_safety += 85.0
            if validation.static_analysis_passed:
                regression_safety += 15.0
            explanations["regression_safety"] = (
                f"Score {regression_safety:.1f}: regression_tests_passed={validation.regression_tests_passed}, "
                f"static_analysis_passed={validation.static_analysis_passed}."
            )

        # 6. Diversity (0-100)
        if diversity_verdict is not None:
            diversity = diversity_verdict.diversity_score
            explanations["diversity"] = (
                f"Score {diversity:.1f}: combined_similarity={diversity_verdict.combined_similarity:.2f} "
                f"(semantic={diversity_verdict.max_semantic_similarity:.2f}, structural={diversity_verdict.structural_overlap:.2f})."
            )
        else:
            diversity = 85.0
            explanations["diversity"] = "Score 85.0: initial unique candidate in repository."

        # 7. Reproducibility (0-100)
        if validation is None:
            reproducibility = 0.0
            explanations["reproducibility"] = "Score 0.0: baseline reproducibility unverified."
        else:
            reproducibility = 0.0
            if validation.baseline_reproducible:
                reproducibility += 50.0
            if validation.patch_applied_cleanly:
                reproducibility += 35.0
            reproducibility += 15.0 if validation.is_fully_isolated else 8.0
            explanations["reproducibility"] = (
                f"Score {reproducibility:.1f}: baseline_reproducible={validation.baseline_reproducible}, "
                f"patch_applied={validation.patch_applied_cleanly}, sandbox={validation.sandbox_backend} "
                f"(fully_isolated={validation.is_fully_isolated})."
            )

        weights = self.policy.as_weights_dict()
        total_weight = sum(weights.values()) or 1.0
        overall = round(
            (
                clarity * weights["requirement_clarity"]
                + solvability * weights["solvability"]
                + testability * weights["testability"]
                + test_quality * weights["test_quality"]
                + regression_safety * weights["regression_safety"]
                + diversity * weights["diversity"]
                + reproducibility * weights["reproducibility"]
            )
            / total_weight,
            2,
        )

        # --- Mandatory Quality Gate Overrides ---
        if validation is not None:
            if not validation.baseline_reproducible:
                mandatory_overrides.append("MANDATORY FAIL: Baseline repository could not be reproduced.")
            if not validation.patch_applied_cleanly:
                mandatory_overrides.append("MANDATORY FAIL: Reference implementation patch failed to apply.")
            if not validation.feature_tests_passed:
                mandatory_overrides.append("MANDATORY FAIL: Required independent feature tests failed.")
            if not validation.regression_tests_passed:
                mandatory_overrides.append("MANDATORY FAIL: Existing regression tests failed.")
            if not validation.baseline_tests_failed_as_expected:
                mandatory_overrides.append("MANDATORY FAIL: Feature tests passed on unpatched baseline (vacuous tests).")
            if not validation.static_analysis_passed:
                mandatory_overrides.append("MANDATORY FAIL: Blocking static/security analysis violations found.")
            if not validation.mutation_check_passed:
                mandatory_overrides.append("MANDATORY FAIL: Mutation check failed (tests did not detect broken code).")

        if clarity < self.policy.min_clarity_score:
            mandatory_overrides.append(
                f"MANDATORY FAIL: Requirement clarity {clarity:.1f} below threshold {self.policy.min_clarity_score:.1f}."
            )
        if diversity < self.policy.min_diversity_score:
            mandatory_overrides.append(
                f"MANDATORY FAIL: Task diversity {diversity:.1f} below threshold {self.policy.min_diversity_score:.1f}."
            )

        mandatory_gate_passed = len(mandatory_overrides) == 0
        if not mandatory_gate_passed:
            verdict = "VALIDATION_FAILED" if (validation is None or not validation.overall_passed) else "REJECTED"
        elif overall < self.policy.min_overall_score:
            mandatory_overrides.append(
                f"Overall score {overall:.1f} below configured approval minimum {self.policy.min_overall_score:.1f}."
            )
            mandatory_gate_passed = False
            verdict = "REJECTED"
        else:
            verdict = "APPROVED"

        return QualityScoreResult(
            policy_version=self.policy.policy_version,
            requirement_clarity=round(clarity, 2),
            solvability=round(solvability, 2),
            testability=round(testability, 2),
            test_quality=round(test_quality, 2),
            regression_safety=round(regression_safety, 2),
            diversity=round(diversity, 2),
            reproducibility=round(reproducibility, 2),
            overall_score=overall,
            mandatory_gate_passed=mandatory_gate_passed,
            mandatory_override_reasons=mandatory_overrides,
            dimension_explanations=explanations,
            verdict=verdict,
        )
