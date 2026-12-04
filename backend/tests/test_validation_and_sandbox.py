"""Docker Sandbox security command tests and Independent Validation Engine positive/negative tests."""

from __future__ import annotations

from pathlib import Path

from app.agents.independent_validation import IndependentValidationAgent, ValidationInput
from app.agents.reference_implementation import (
    ReferenceImplementationAgent,
    ReferenceImplementationInput,
)
from app.agents.repo_intelligence import RepoIntelligenceInput, RepositoryIntelligenceAgent
from app.agents.task_generation import CodingTaskGenerationAgent, TaskGenerationInput
from app.agents.test_generation import TestGenerationAgent, TestGenerationInput
from app.core.config import Settings
from app.services.git_service import GitService
from app.services.sandbox import (
    DockerSandboxExecutor,
    LocalDevSubprocessExecutor,
    parse_pytest_counts,
)


def test_docker_sandbox_command_enforces_hardened_security_flags(tmp_path: Path) -> None:
    settings = Settings(
        SANDBOX_DOCKER_IMAGE="autobench-sandbox:latest",
        SANDBOX_CPU_LIMIT="1.0",
        SANDBOX_MEMORY_LIMIT="512m",
        SANDBOX_PIDS_LIMIT=128,
        SANDBOX_NETWORK_DISABLED=True,
    )
    executor = DockerSandboxExecutor(settings=settings)
    cmd = executor.build_docker_command("sbx-test-1", tmp_path, ["tests/test_orderflow.py"])
    joined = " ".join(cmd)

    assert "--rm" in cmd
    assert "--network=none" in cmd
    assert "--cpus" in cmd and "1.0" in cmd
    assert "--memory" in cmd and "512m" in cmd
    assert "--pids-limit" in cmd and "128" in cmd
    assert "--user" in cmd and "1000:1000" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges" in cmd
    assert "OPENAI_API_KEY" not in joined
    assert "GEMINI_API_KEY" not in joined


def test_parse_pytest_counts() -> None:
    assert parse_pytest_counts("6 passed in 0.12s") == (6, 0, 0)
    assert parse_pytest_counts("3 passed, 2 failed, 1 error in 0.44s") == (3, 2, 1)


def test_validation_engine_positive_and_intentionally_broken_negative(tmp_path: Path) -> None:
    settings = Settings(
        DATA_DIR=str(tmp_path / "data"),
        WORKSPACES_DIR=str(tmp_path / "data" / "workspaces"),
        ARTIFACTS_DIR=str(tmp_path / "data" / "artifacts"),
        DEMO_REPO_SOURCE_DIR=str(Path(__file__).resolve().parents[2] / "demo_repo"),
        ALLOW_LOCAL_DEMO_REPO=True,
        EXECUTION_BACKEND="local_dev_subprocess",
    )
    git_svc = GitService(settings=settings)
    sandbox = LocalDevSubprocessExecutor(settings=settings)

    snap = git_svc.onboard_from_url("val-repo", "demo://orderflow")
    intel = RepositoryIntelligenceAgent().run(
        RepoIntelligenceInput(snap.repo_name, snap.snapshot_path, snap.branch, snap.commit_sha)
    )
    task = CodingTaskGenerationAgent().run(TaskGenerationInput(intelligence=intel, num_tasks=1)).tasks[0]
    ref_impl = ReferenceImplementationAgent(git_service=git_svc).run(
        ReferenceImplementationInput(task=task, snapshot_path=snap.snapshot_path, baseline_commit_sha=snap.commit_sha)
    )
    test_suite = TestGenerationAgent().run(
        TestGenerationInput(task=task, intelligence=intel, baseline_commit_sha=snap.commit_sha)
    )

    validator = IndependentValidationAgent(git_service=git_svc, sandbox=sandbox)

    # 1. POSITIVE VALIDATION: Correct reference patch passes all checks including mutation check
    pos = validator.run(
        ValidationInput(
            task=task,
            snapshot_path=snap.snapshot_path,
            patch_diff=ref_impl.patch_diff,
            modified_files=ref_impl.modified_files,
            test_suite=test_suite,
            existing_tests=intel.existing_tests,
            run_mutation_check=True,
        )
    )
    assert pos.baseline_reproducible is True
    assert pos.baseline_tests_failed_as_expected is True
    assert pos.patch_applied_cleanly is True
    assert pos.feature_tests_passed is True
    assert pos.regression_tests_passed is True
    assert pos.static_analysis_passed is True
    assert pos.mutation_check_passed is True
    assert pos.overall_passed is True
    assert pos.is_fully_isolated is False  # Honest disclosure for local_dev_subprocess

    # 2. NEGATIVE VALIDATION: Intentionally broken implementation (wrong loyalty math!) must be REJECTED
    broken_patch = ref_impl.patch_diff.replace("CustomerTier.GOLD: 0.10,", "CustomerTier.GOLD: 0.50,")
    assert broken_patch != ref_impl.patch_diff
    neg = validator.run(
        ValidationInput(
            task=task,
            snapshot_path=snap.snapshot_path,
            patch_diff=broken_patch,
            modified_files=ref_impl.modified_files,
            test_suite=test_suite,
            existing_tests=intel.existing_tests,
            run_mutation_check=False,
        )
    )
    assert neg.patch_applied_cleanly is True
    assert neg.feature_tests_passed is False
    assert neg.overall_passed is False
    assert any("feature tests failed" in r.lower() for r in neg.failure_reasons)
