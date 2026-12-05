"""End-to-end Automated Track 1 Coding Task Factory Orchestrator (Harbor 0.25.x + Docker + Mutation Testing)."""

from __future__ import annotations

import json
import re
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.agents.repo_intelligence import RepoIntelligenceInput, RepositoryIntelligenceAgent
from app.core.config import Settings, get_settings
from app.core.errors import ValidationFailureError
from app.core.security import build_sanitized_subprocess_env
from app.llm.provider import BaseLLMProvider, build_llm_provider
from app.schemas.agents import RepoIntelligenceReport
from app.services.git_service import safe_rmtree
from app.track1.approved_repos import ApprovedRepositorySpec, get_approved_repository
from app.track1.baseline_engine import BaselineIntegrityEngine, BaselineValidationReport
from app.track1.feature_discovery import FeatureDiscoveryAgent, FeatureDiscoveryReport
from app.track1.harbor_packager import (
    HarborPackageArtifact,
    HarborTaskPackager,
    Track1TaskSpec,
    get_harbor_version,
)
from app.track1.harbor_validator import HarborTaskValidationSummary, HarborValidationEngine
from app.track1.implementer import Track1ReferenceImplementer, Track1ReferencePatch
from app.track1.test_generator import Track1IndependentTestGenerator, Track1TestBundle


class MutationTestResult(BaseModel):
    task_id: str
    mutation_description: str
    mutation_applied: bool
    feature_tests_caught_mutation: bool
    exit_code: int
    output_tail: str = ""
    duration_ms: int = 0


class Track1TaskRecord(BaseModel):
    spec: Track1TaskSpec
    reference_patch: Track1ReferencePatch
    test_bundle: Track1TestBundle
    harbor_package: HarborPackageArtifact
    harbor_validation: Optional[HarborTaskValidationSummary] = None
    mutation_test: Optional[MutationTestResult] = None
    final_status: str = "PACKAGED"  # PASS | FAIL | ENVIRONMENT ERROR | QUALITY REJECTED | PACKAGED


class Track1RunRecord(BaseModel):
    run_id: str
    started_at: str
    completed_at: Optional[str] = None
    duration_ms: int = 0
    repo_key: str
    repo_url: str
    language: str
    base_commit: str
    harbor_version: str
    generation_mode: str
    baseline: BaselineValidationReport
    intelligence: Optional[RepoIntelligenceReport] = None
    feature_discovery: Optional[FeatureDiscoveryReport] = None
    diversity_report: Optional[Dict[str, Any]] = None
    tasks: List[Track1TaskRecord] = Field(default_factory=list)
    passed_tasks_count: int = 0
    all_five_passed: bool = False
    packages_root: str = ""
    evidence_root: str = ""
    error_message: Optional[str] = None


class Track1FactoryOrchestrator:
    """Runs the complete Track 1 Coding Task Factory pipeline against an official starter repository."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        llm_provider: Optional[BaseLLMProvider] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm_provider = llm_provider or build_llm_provider(self.settings)
        self.baseline_engine = BaselineIntegrityEngine(self.settings)
        self.repo_intel = RepositoryIntelligenceAgent(llm_provider=self.llm_provider)
        self.feature_discovery = FeatureDiscoveryAgent(llm_provider=self.llm_provider)
        self.task_generator = None
        from app.track1.task_generator import Track1TaskGenerator

        self.task_generator = Track1TaskGenerator()
        self.implementer = Track1ReferenceImplementer(llm_provider=self.llm_provider)
        self.test_generator = Track1IndependentTestGenerator()
        self.packager = HarborTaskPackager()
        self.validator = HarborValidationEngine()

    def _run_mutation_test_in_docker(
        self,
        *,
        spec: Track1TaskSpec,
        repo: ApprovedRepositorySpec,
        baseline_checkout: Path,
        patch_diff: str,
        test_bundle: Track1TestBundle,
    ) -> MutationTestResult:
        """Introduce a controlled mutation in an isolated temp copy inside Docker and confirm feature tests catch it.
        NEVER modifies the baseline repository or the final reference patch.
        """
        t0 = time.perf_counter()
        mutated_patch, desc = self._corrupt_patch_deterministically(spec.slug, patch_diff)
        if mutated_patch == patch_diff:
            return MutationTestResult(
                task_id=spec.task_id,
                mutation_description="No deterministic mutation rule matched.",
                mutation_applied=False,
                feature_tests_caught_mutation=False,
                exit_code=0,
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )

        import shutil
        import tempfile

        tmp_root = Path(tempfile.mkdtemp(prefix=f"track1_mut_{spec.task_id}_"))
        try:
            mut_repo = tmp_root / "repo"
            shutil.copytree(
                baseline_checkout,
                mut_repo,
                ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
            )
            mut_patch_file = tmp_root / "mutated.patch"
            mut_patch_file.write_bytes(mutated_patch.replace("\r\n", "\n").encode("utf-8"))

            git_env = build_sanitized_subprocess_env()
            git_env["GIT_TERMINAL_PROMPT"] = "0"
            subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=str(mut_repo), env=git_env, capture_output=True)
            ap = subprocess.run(
                ["git", "apply", "--whitespace=nowarn", str(mut_patch_file)],
                cwd=str(mut_repo),
                env=git_env,
                capture_output=True,
                text=True,
            )
            if ap.returncode != 0:
                return MutationTestResult(
                    task_id=spec.task_id,
                    mutation_description=f"{desc} (apply failed: {ap.stderr.strip()})",
                    mutation_applied=False,
                    feature_tests_caught_mutation=False,
                    exit_code=ap.returncode,
                    output_tail=ap.stderr[-1500:],
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )

            for fname, code in test_bundle.feature_test_files.items():
                (mut_repo / "tests" / Path(fname).name).write_bytes(code.replace("\r\n", "\n").encode("utf-8"))

            f2p_args = " ".join(test_bundle.fail_to_pass_nodeids)
            script = (
                "set -euo pipefail; "
                "cp -r /src /tmp/repo && cd /tmp/repo; "
                "python -m pip install --no-cache-dir -q pytest && python -m pip install --no-cache-dir -q -e .; "
                f"pytest -q {f2p_args}"
            )
            env = build_sanitized_subprocess_env()
            proc = subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-v",
                    f"{mut_repo.resolve()}:/src:ro",
                    repo.docker_base_image,
                    "bash",
                    "-c",
                    script,
                ],
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
                env=env,
            )
            out = (proc.stdout or "") + "\n" + (proc.stderr or "")
            # A non-zero exit code with pytest failure proves independent feature tests CAUGHT the mutation!
            caught = proc.returncode != 0 and ("failed" in out.lower() or "error" in out.lower())
            return MutationTestResult(
                task_id=spec.task_id,
                mutation_description=desc,
                mutation_applied=True,
                feature_tests_caught_mutation=caught,
                exit_code=proc.returncode,
                output_tail=out[-2500:],
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )
        finally:
            safe_rmtree(tmp_root)

    def _corrupt_patch_deterministically(self, slug: str, patch_diff: str) -> tuple[str, str]:
        mutations = {
            "mutually_exclusive_options": (
                "if conflict_name != name and conflict_name in provided and conflict_name in params_by_name:",
                "if False and conflict_name != name and conflict_name in provided and conflict_name in params_by_name:",
                "Disabled mutual-exclusivity conflict check condition in Command._validate_mutually_exclusive_options",
            ),
            "duration_param_type": (
                '"m": 60.0,',
                '"m": 100.0,',
                "Altered minute-to-seconds multiplier from 60.0 to 100.0 in Duration._UNIT_SECONDS",
            ),
            "group_command_aliases": (
                "if canonical is not None:\n+            return self.commands.get(canonical)",
                "if False and canonical is not None:\n+            return self.commands.get(canonical)",
                "Disabled alias lookup return path in Group.get_command",
            ),
            "context_envvar_resolution": (
                "if self.envvar_case_insensitive:",
                "if False and self.envvar_case_insensitive:",
                "Disabled case-insensitive environment lookup branch in Context._lookup_envvar",
            ),
            "command_json_schema_export": (
                'schema["kind"] = "group"',
                'schema["kind"] = "invalid_kind"',
                "Corrupted Group.to_schema() kind field from 'group' to 'invalid_kind'",
            ),
        }
        if slug in mutations:
            old, new, desc = mutations[slug]
            if old in patch_diff:
                return patch_diff.replace(old, new, 1), desc
        return patch_diff, "No matching mutation target"

    def build_comparison_report_md(self, run: Track1RunRecord) -> str:
        lines = [
            f"# AutoBench AI — Track 1 Five-Task Comparison & Validation Report (`{run.run_id}`)",
            "",
            f"- **Target Repository:** `{run.repo_key}` ({run.repo_url})",
            f"- **Language:** `{run.language}`",
            f"- **Base Commit (40-char SHA):** `{run.base_commit}`",
            f"- **Harbor Version:** `{run.harbor_version}`",
            f"- **Baseline Build & Regression Tests:** `{run.baseline.passed_tests} passed, {run.baseline.failed_tests} failed` (Docker={run.baseline.validated_in_docker}, Clean Tree={run.baseline.working_tree_clean})",
            f"- **Overall Outcome:** **{run.passed_tasks_count}/5 tasks PASS** (`all_five_passed={run.all_five_passed}`)",
            "",
            "## Five-Task Variation & Validation Matrix",
            "",
            "| Task ID | Feature Title | Category | Affected API | Complexity | NOP Reward | Oracle Reward | Feature Tests | Mutation Caught | Status |",
            "|---|---|---|---|---|---:|---:|---:|---|---|",
        ]
        for rec in run.tasks:
            nop_r = rec.harbor_validation.nop.reward if rec.harbor_validation else None
            ora_r = rec.harbor_validation.oracle.reward if rec.harbor_validation else None
            mut = (
                "YES"
                if (rec.mutation_test and rec.mutation_test.feature_tests_caught_mutation)
                else ("N/A" if rec.mutation_test is None else "NO")
            )
            lines.append(
                f"| `{rec.spec.task_id}` | {rec.spec.title} | `{rec.spec.feature_category}` | "
                f"`{rec.spec.affected_api}` | `{rec.spec.complexity}` | `{nop_r}` | `{ora_r}` | "
                f"{rec.test_bundle.total_feature_tests} | {mut} | **{rec.final_status}** |"
            )

        lines.extend(["", "## Detailed Task Novelty & Diversity Analysis", ""])
        for rec in run.tasks:
            lines.extend(
                [
                    f"### `{rec.spec.task_id}` — {rec.spec.title}",
                    f"- **Behaviour Introduced:** {rec.spec.behaviour_introduced}",
                    f"- **Novelty:** {rec.spec.novelty_rationale}",
                    f"- **Diversity Dimension:** {rec.spec.diversity_dimension}",
                    f"- **Modified Files:** `{', '.join(rec.reference_patch.modified_files)}`",
                    f"- **Acceptance Criteria ({len(rec.spec.acceptance_criteria)}):** "
                    + "; ".join(rec.spec.acceptance_criteria[:3]),
                    "",
                ]
            )
        return "\n".join(lines)

    def run_factory(
        self,
        *,
        repo_key: str = "pallets/click",
        base_ref: Optional[str] = None,
        packages_root: Path,
        evidence_root: Path,
        run_harbor_validation: bool = True,
        run_mutation_tests: bool = True,
    ) -> Track1RunRecord:
        """Execute the complete Track 1 pipeline end-to-end and persist full run evidence."""
        t0 = time.perf_counter()
        run_id = f"t1-{uuid.uuid4().hex[:10]}"
        started_at = datetime.now(timezone.utc).isoformat()
        repo = get_approved_repository(repo_key)

        packages_root = packages_root.resolve()
        evidence_root = evidence_root.resolve()
        packages_root.mkdir(parents=True, exist_ok=True)
        evidence_root.mkdir(parents=True, exist_ok=True)

        # STAGE 0: Baseline Integrity Engine (MUST PASS before generating any task!)
        baseline = self.baseline_engine.validate_baseline(
            repo_key=repo.repo_key,
            ref=base_ref,
            use_docker=True,
            save_logs_dir=evidence_root / "baseline",
        )
        if not baseline.baseline_passed:
            run = Track1RunRecord(
                run_id=run_id,
                started_at=started_at,
                completed_at=datetime.now(timezone.utc).isoformat(),
                duration_ms=int((time.perf_counter() - t0) * 1000),
                repo_key=repo.repo_key,
                repo_url=repo.url,
                language=repo.language,
                base_commit=baseline.base_commit,
                harbor_version=get_harbor_version(),
                generation_mode=self.llm_provider.provider_name,
                baseline=baseline,
                packages_root=str(packages_root),
                evidence_root=str(evidence_root),
                error_message=f"Baseline validation failed; task generation aborted: {baseline.error_message}",
            )
            (evidence_root / "run_record.json").write_text(run.model_dump_json(indent=2), encoding="utf-8")
            raise ValidationFailureError(run.error_message or "Baseline validation failed.")

        checkout_dir = Path(baseline.checkout_path)

        # STAGE 1: Repository Intelligence (Agent 1)
        intel = self.repo_intel.run(
            RepoIntelligenceInput(
                repo_name=repo.full_name,
                snapshot_path=checkout_dir,
                branch=baseline.selected_ref,
                commit_sha=baseline.base_commit,
                target_language=repo.language.lower(),
            )
        )
        (evidence_root / "repository_intelligence.json").write_text(
            intel.model_dump_json(indent=2), encoding="utf-8"
        )

        # STAGE 2: Feature Opportunity Discovery & Upstream Absence Verification (Agent 2)
        discovery = self.feature_discovery.discover(
            repo=repo,
            base_commit=baseline.base_commit,
            checkout_dir=checkout_dir,
            intelligence=intel,
        )
        (evidence_root / "feature_discovery.json").write_text(
            discovery.model_dump_json(indent=2), encoding="utf-8"
        )

        # STAGE 3: Five Distinct Task Generation & Substantive Diversity Gate (Agent 3 + Agent 7)
        specs = self.task_generator.generate_five_tasks(discovery.accepted_opportunities)
        diversity = self.task_generator.evaluate_substantive_diversity(specs)
        (evidence_root / "diversity_report.json").write_text(
            diversity.model_dump_json(indent=2), encoding="utf-8"
        )
        if not diversity.all_passed_diversity_gate:
            raise ValidationFailureError(
                "One or more generated tasks failed the substantive 5-task diversity gate."
            )

        # STAGES 4–8: Per-Task Implementation, Blinded Test Gen, Harbor Packaging, Docker NOP/Oracle, Mutation Testing
        task_records: List[Track1TaskRecord] = []
        for spec in specs:
            ref_patch = self.implementer.implement(
                spec=spec,
                baseline_checkout=checkout_dir,
                base_commit=baseline.base_commit,
            )
            test_bundle = self.test_generator.generate(
                spec=spec,
                existing_test_files=baseline.existing_test_files,
            )
            harbor_pkg = self.packager.package_task(
                output_root=packages_root,
                spec=spec,
                repo=repo,
                base_commit=baseline.base_commit,
                patch_diff=ref_patch.patch_diff,
                feature_test_files=test_bundle.feature_test_files,
                fail_to_pass_nodeids=test_bundle.fail_to_pass_nodeids,
                pass_to_pass_targets=test_bundle.pass_to_pass_targets,
            )

            harbor_val: Optional[HarborTaskValidationSummary] = None
            mut_res: Optional[MutationTestResult] = None
            final_status = "PACKAGED"

            if run_harbor_validation:
                harbor_val = self.validator.validate_task_package(
                    task_id=spec.task_id,
                    task_dir=Path(harbor_pkg.task_dir),
                    evidence_dir=evidence_root / "harbor_trials",
                )
                final_status = harbor_val.classification

            if run_mutation_tests and final_status in {"PASS", "PACKAGED"}:
                mut_res = self._run_mutation_test_in_docker(
                    spec=spec,
                    repo=repo,
                    baseline_checkout=checkout_dir,
                    patch_diff=ref_patch.patch_diff,
                    test_bundle=test_bundle,
                )
                if not mut_res.feature_tests_caught_mutation and final_status == "PASS":
                    final_status = "FAIL"

            task_records.append(
                Track1TaskRecord(
                    spec=spec,
                    reference_patch=ref_patch,
                    test_bundle=test_bundle,
                    harbor_package=harbor_pkg,
                    harbor_validation=harbor_val,
                    mutation_test=mut_res,
                    final_status=final_status,
                )
            )

        passed_count = sum(1 for r in task_records if r.final_status == "PASS")
        run_record = Track1RunRecord(
            run_id=run_id,
            started_at=started_at,
            completed_at=datetime.now(timezone.utc).isoformat(),
            duration_ms=int((time.perf_counter() - t0) * 1000),
            repo_key=repo.repo_key,
            repo_url=repo.url,
            language=repo.language,
            base_commit=baseline.base_commit,
            harbor_version=get_harbor_version(),
            generation_mode=self.llm_provider.provider_name,
            baseline=baseline,
            intelligence=intel,
            feature_discovery=discovery,
            diversity_report=diversity.model_dump(),
            tasks=task_records,
            passed_tasks_count=passed_count,
            all_five_passed=(passed_count == 5),
            packages_root=str(packages_root),
            evidence_root=str(evidence_root),
        )

        (evidence_root / "run_record.json").write_text(
            run_record.model_dump_json(indent=2), encoding="utf-8"
        )
        (evidence_root / "comparison_report.md").write_text(
            self.build_comparison_report_md(run_record), encoding="utf-8"
        )
        return run_record

    def resume_failed_stages(
        self,
        *,
        packages_root: Path,
        evidence_root: Path,
        rerun_mutation_tests: bool = True,
    ) -> Track1RunRecord:
        """Resume/rerun failed task stages from an existing run_record.json without altering base_commit."""
        t0 = time.perf_counter()
        packages_root = packages_root.resolve()
        evidence_root = evidence_root.resolve()
        record_path = evidence_root / "run_record.json"
        if not record_path.exists():
            raise ValidationFailureError(f"No existing run_record.json found at '{record_path}' to resume.")

        run = Track1RunRecord.model_validate_json(record_path.read_text(encoding="utf-8"))
        repo = get_approved_repository(run.repo_key)
        checkout_dir = Path(run.baseline.checkout_path)
        if not checkout_dir.exists():
            _, checkout_dir, sha, _ = self.baseline_engine.checkout_clean_baseline(
                repo.repo_key, ref=run.base_commit
            )
            if sha != run.base_commit:
                raise ValidationFailureError("Resumed checkout SHA mismatch with recorded base_commit.")

        updated_tasks: List[Track1TaskRecord] = []
        for rec in run.tasks:
            harbor_ok = (
                rec.harbor_validation is not None
                and rec.harbor_validation.classification == "PASS"
                and rec.harbor_validation.nop.reward == 0.0
                and rec.harbor_validation.oracle.reward == 1.0
            )
            mut_ok = (
                rec.mutation_test is not None
                and rec.mutation_test.feature_tests_caught_mutation
            )

            if harbor_ok and (mut_ok or not rerun_mutation_tests):
                rec.final_status = "PASS"
                updated_tasks.append(rec)
                continue

            # If Harbor trial itself failed, regenerate patch & package and re-run Harbor NOP + Oracle
            ref_patch = rec.reference_patch
            test_bundle = rec.test_bundle
            harbor_pkg = rec.harbor_package
            harbor_val = rec.harbor_validation

            if not harbor_ok:
                ref_patch = self.implementer.implement(
                    spec=rec.spec,
                    baseline_checkout=checkout_dir,
                    base_commit=run.base_commit,
                )
                test_bundle = self.test_generator.generate(
                    spec=rec.spec,
                    existing_test_files=run.baseline.existing_test_files,
                )
                harbor_pkg = self.packager.package_task(
                    output_root=packages_root,
                    spec=rec.spec,
                    repo=repo,
                    base_commit=run.base_commit,
                    patch_diff=ref_patch.patch_diff,
                    feature_test_files=test_bundle.feature_test_files,
                    fail_to_pass_nodeids=test_bundle.fail_to_pass_nodeids,
                    pass_to_pass_targets=test_bundle.pass_to_pass_targets,
                )
                harbor_val = self.validator.validate_task_package(
                    task_id=rec.spec.task_id,
                    task_dir=Path(harbor_pkg.task_dir),
                    evidence_dir=evidence_root / "harbor_trials",
                )

            final_status = harbor_val.classification if harbor_val else "PACKAGED"
            mut_res = rec.mutation_test
            if rerun_mutation_tests and final_status == "PASS" and not mut_ok:
                mut_res = self._run_mutation_test_in_docker(
                    spec=rec.spec,
                    repo=repo,
                    baseline_checkout=checkout_dir,
                    patch_diff=ref_patch.patch_diff,
                    test_bundle=test_bundle,
                )
                if not mut_res.feature_tests_caught_mutation:
                    final_status = "FAIL"

            updated_tasks.append(
                Track1TaskRecord(
                    spec=rec.spec,
                    reference_patch=ref_patch,
                    test_bundle=test_bundle,
                    harbor_package=harbor_pkg,
                    harbor_validation=harbor_val,
                    mutation_test=mut_res,
                    final_status=final_status,
                )
            )

        run.tasks = updated_tasks
        run.passed_tasks_count = sum(1 for r in updated_tasks if r.final_status == "PASS")
        run.all_five_passed = run.passed_tasks_count == 5
        run.completed_at = datetime.now(timezone.utc).isoformat()
        run.duration_ms += int((time.perf_counter() - t0) * 1000)

        record_path.write_text(run.model_dump_json(indent=2), encoding="utf-8")
        (evidence_root / "comparison_report.md").write_text(
            self.build_comparison_report_md(run), encoding="utf-8"
        )
        return run
