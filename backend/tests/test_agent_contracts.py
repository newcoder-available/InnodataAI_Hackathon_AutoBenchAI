"""Agent contract tests, Diversity & Quality tests, and Scoring Engine tests."""

from __future__ import annotations

from pathlib import Path

from app.agents.diversity_quality import DiversityReviewInput, TaskDiversityQualityAgent
from app.agents.repo_intelligence import RepoIntelligenceInput, RepositoryIntelligenceAgent
from app.agents.task_generation import CodingTaskGenerationAgent, TaskGenerationInput
from app.agents.test_generation import TestGenerationAgent, TestGenerationInput
from app.core.config import Settings
from app.schemas.agents import (
    AcceptanceCriterionSpec,
    CandidateTaskSpec,
    TaskDiversityVerdict,
    TestSuiteOutput,
    ValidationEvidence,
)
from app.services.git_service import GitService
from app.services.scoring import TaskQualityScoringEngine


def _make_demo_snapshot(tmp_path: Path):
    settings = Settings(
        DATA_DIR=str(tmp_path / "data"),
        WORKSPACES_DIR=str(tmp_path / "data" / "workspaces"),
        ARTIFACTS_DIR=str(tmp_path / "data" / "artifacts"),
        DEMO_REPO_SOURCE_DIR=str(Path(__file__).resolve().parents[2] / "demo_repo"),
        ALLOW_LOCAL_DEMO_REPO=True,
    )
    git_svc = GitService(settings=settings)
    return git_svc, git_svc.onboard_from_url("demo-contract", "demo://orderflow")


def test_agent1_detects_modules_tests_and_readme_discrepancy(tmp_path: Path) -> None:
    _, snap = _make_demo_snapshot(tmp_path)
    agent1 = RepositoryIntelligenceAgent()
    report = agent1.run(
        RepoIntelligenceInput(
            repo_name=snap.repo_name,
            snapshot_path=snap.snapshot_path,
            branch=snap.branch,
            commit_sha=snap.commit_sha,
        )
    )
    assert report.primary_language == "python"
    assert report.existing_test_functions == 6
    assert any(m.path == "orderflow/pricing.py" for m in report.modules)
    # README lists planned multi-currency / loyalty discounts — Agent 1 must catch the discrepancy
    assert len(report.readme_verification.discrepancies) >= 1
    assert len(report.task_opportunities) >= 3


def test_agent2_and_agent6_reject_duplicate_and_ambiguous_tasks(tmp_path: Path) -> None:
    _, snap = _make_demo_snapshot(tmp_path)
    intel = RepositoryIntelligenceAgent().run(
        RepoIntelligenceInput(snap.repo_name, snap.snapshot_path, snap.branch, snap.commit_sha)
    )
    gen_out = CodingTaskGenerationAgent().run(
        TaskGenerationInput(intelligence=intel, num_tasks=3, complexity_preference="mixed")
    )
    assert len(gen_out.tasks) == 3

    # Create a near-duplicate of task[0] AND an ambiguous low-quality task
    dup = gen_out.tasks[0].model_copy(update={"task_code": "DUP-01"})
    weak = CandidateTaskSpec(
        task_code="WEAK-01",
        title="Improve stuff",
        category="misc",
        complexity="low",
        business_scenario="Make it better.",
        problem_statement="Do something etc. as appropriate somehow.",
        functional_requirements=["Improve performance etc.", "Do something somehow."],
        acceptance_criteria=[
            AcceptanceCriterionSpec(criterion_code="AC-1", description="Works somehow."),
            AcceptanceCriterionSpec(criterion_code="AC-2", description="Fast etc."),
        ],
        edge_cases=["TBD"],
        relevant_modules=["nonexistent/foo.txt"],
    )

    review = TaskDiversityQualityAgent().run(
        DiversityReviewInput(
            candidates=[*gen_out.tasks, dup, weak],
            repo_module_paths=[m.path for m in intel.modules if not m.is_test],
        )
    )
    verdicts = {v.task_code: v for v in review.verdicts}
    assert verdicts[gen_out.tasks[0].task_code].accepted is True
    assert verdicts[gen_out.tasks[1].task_code].accepted is True
    assert verdicts[gen_out.tasks[2].task_code].accepted is True
    assert verdicts["DUP-01"].accepted is False
    assert any("Duplicate" in r for r in verdicts["DUP-01"].rejection_reasons)
    assert verdicts["WEAK-01"].accepted is False
    assert len(verdicts["WEAK-01"].ambiguity_flags) >= 2


def test_agent4_is_strictly_blinded_from_reference_implementation(tmp_path: Path) -> None:
    # Verify contract: TestGenerationInput has NO patch/implementation fields
    assert "patch_diff" not in TestGenerationInput.__dataclass_fields__
    assert "reference_impl" not in TestGenerationInput.__dataclass_fields__

    _, snap = _make_demo_snapshot(tmp_path)
    intel = RepositoryIntelligenceAgent().run(
        RepoIntelligenceInput(snap.repo_name, snap.snapshot_path, snap.branch, snap.commit_sha)
    )
    task = CodingTaskGenerationAgent().run(TaskGenerationInput(intelligence=intel, num_tasks=1)).tasks[0]
    suite = TestGenerationAgent().run(TestGenerationInput(task=task, intelligence=intel, baseline_commit_sha=snap.commit_sha))
    assert suite.blinded_from_implementation is True
    assert suite.total_tests >= 4
    assert suite.coverage_report["criteria_coverage_pct"] == 100.0


def test_scoring_engine_mandatory_failure_overrides_high_score() -> None:
    scorer = TaskQualityScoringEngine()
    task = CandidateTaskSpec(
        task_code="SC-01",
        title="Test Task",
        category="pricing_logic",
        complexity="medium",
        business_scenario="Enterprise pricing scenario.",
        problem_statement="Detailed unambiguous pricing feature specification over 50 chars long.",
        functional_requirements=["Req 1", "Req 2"],
        acceptance_criteria=[
            AcceptanceCriterionSpec(criterion_code="AC-1", description="Criterion 1"),
            AcceptanceCriterionSpec(criterion_code="AC-2", description="Criterion 2"),
            AcceptanceCriterionSpec(criterion_code="AC-3", description="Criterion 3"),
        ],
        edge_cases=["Zero input"],
        relevant_modules=["orderflow/pricing.py"],
    )
    div = TaskDiversityVerdict(
        task_code="SC-01",
        accepted=True,
        diversity_score=95.0,
        clarity_score=100.0,
        max_semantic_similarity=0.05,
        structural_overlap=0.05,
        combined_similarity=0.05,
    )
    suite = TestSuiteOutput(
        task_code="SC-01",
        blinded_from_implementation=True,
        test_files={"tests/test_x.py": "def test_a(): pass"},
        test_case_descriptions=[],
        requirement_to_test_map={"AC-1": ["test_a"], "AC-2": ["test_a"], "AC-3": ["test_a"]},
        expected_outcomes={},
        coverage_report={"criteria_coverage_pct": 100.0, "categories_covered": ["positive", "negative", "edge_case", "boundary"]},
        total_tests=5,
        generation_mode="local_dev",
    )
    # Feature tests FAIL even though clarity/diversity/testability are 100
    failed_val = ValidationEvidence(
        task_code="SC-01",
        baseline_reproducible=True,
        baseline_tests_failed_as_expected=True,
        patch_applied_cleanly=True,
        feature_tests_passed=False,
        regression_tests_passed=True,
        static_analysis_passed=True,
        mutation_check_passed=True,
        is_fully_isolated=True,
        sandbox_backend="docker",
        overall_passed=False,
        failure_reasons=["Independent feature tests failed."],
    )
    result = scorer.score(task=task, diversity_verdict=div, test_suite=suite, validation=failed_val)
    assert result.mandatory_gate_passed is False
    assert result.verdict == "VALIDATION_FAILED"
    assert any("feature tests failed" in r.lower() for r in result.mandatory_override_reasons)
