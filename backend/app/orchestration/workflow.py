"""End-to-end 10-step WorkflowOrchestrator with task-level retry and failure recovery."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agents.diversity_quality import DiversityReviewInput, TaskDiversityQualityAgent
from app.agents.independent_validation import IndependentValidationAgent, ValidationInput
from app.agents.reference_implementation import (
    ReferenceImplementationAgent,
    ReferenceImplementationInput,
)
from app.agents.repo_intelligence import RepoIntelligenceInput, RepositoryIntelligenceAgent
from app.agents.task_generation import CodingTaskGenerationAgent, TaskGenerationInput
from app.agents.task_packaging import TaskPackagingAgent, TaskPackagingInput
from app.agents.test_generation import TestGenerationAgent, TestGenerationInput
from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError, ValidationFailureError
from app.core.logging import get_correlation_id, get_logger, set_correlation_id
from app.db.models import (
    AcceptanceCriterion,
    Artifact,
    AuditEvent,
    CodingTask,
    ReferenceImplementation,
    Repository,
    RepositorySnapshot,
    RepositoryStatus,
    TaskLifecycleStatus,
    TaskQualityScore,
    TestExecution,
    TestSuite,
    ValidationReport,
    Workflow,
    WorkflowStatus,
)
from app.llm.provider import BaseLLMProvider, build_llm_provider
from app.schemas.agents import (
    AcceptanceCriterionSpec,
    CandidateTaskSpec,
    RepoIntelligenceReport,
    TaskDiversityVerdict,
    TestCaseDescription,
    TestSuiteOutput,
)
from app.services.git_service import GitService, safe_rmtree
from app.services.sandbox import BaseSandboxExecutor, build_sandbox_executor
from app.services.scoring import TaskQualityScoringEngine

logger = get_logger(__name__)


class WorkflowOrchestrator:
    """Coordinates all 7 specialised agents across the 10-step AutoBench AI factory lifecycle."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        llm_provider: Optional[BaseLLMProvider] = None,
        git_service: Optional[GitService] = None,
        sandbox: Optional[BaseSandboxExecutor] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm_provider = llm_provider or build_llm_provider(self.settings)
        self.git_service = git_service or GitService(self.settings)
        self._sandbox = sandbox
        self.scorer = TaskQualityScoringEngine(self.settings.scoring_policy)

        self.agent_repo_intel = RepositoryIntelligenceAgent(llm_provider=self.llm_provider)
        self.agent_task_gen = CodingTaskGenerationAgent(llm_provider=self.llm_provider)
        self.agent_diversity = TaskDiversityQualityAgent()
        self.agent_ref_impl = ReferenceImplementationAgent(
            git_service=self.git_service, llm_provider=self.llm_provider
        )
        self.agent_test_gen = TestGenerationAgent(llm_provider=self.llm_provider)
        self.agent_packager = TaskPackagingAgent(settings=self.settings)

    @property
    def sandbox(self) -> BaseSandboxExecutor:
        if self._sandbox is None:
            self._sandbox = build_sandbox_executor(self.settings)
        return self._sandbox

    def _audit(
        self,
        db: Session,
        *,
        team_id: str,
        event_type: str,
        message: str,
        actor: str = "WorkflowOrchestrator",
        severity: str = "INFO",
        workflow_id: Optional[str] = None,
        task_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        db.add(
            AuditEvent(
                team_id=team_id,
                correlation_id=get_correlation_id(),
                workflow_id=workflow_id,
                task_id=task_id,
                event_type=event_type,
                actor=actor,
                severity=severity,
                message=message,
                payload=payload or {},
            )
        )
        db.commit()

    # --- STEP 1: Repository Onboarding ---
    def onboard_repository_url(
        self,
        db: Session,
        *,
        team_id: str,
        url: str,
        target_language: str = "python",
        branch: Optional[str] = None,
        commit_sha: Optional[str] = None,
        name: Optional[str] = None,
        auto_analyze: bool = True,
    ) -> Repository:
        repo_id = uuid.uuid4().hex
        snap = self.git_service.onboard_from_url(
            repo_id=repo_id, url=url, branch=branch, commit_sha=commit_sha
        )
        source_type = "demo" if url.startswith(("demo://", "local://")) else "git_url"
        repo = Repository(
            id=repo_id,
            team_id=team_id,
            name=(name or snap.repo_name).strip(),
            source_type=source_type,
            source_url=url,
            default_branch=snap.branch,
            target_language=target_language,
            status=RepositoryStatus.ONBOARDED.value,
            local_mirror_path=str(snap.snapshot_path),
        )
        db.add(repo)
        snapshot = RepositorySnapshot(
            repository_id=repo.id,
            branch=snap.branch,
            commit_sha=snap.commit_sha,
            snapshot_path=str(snap.snapshot_path),
            file_count=snap.file_count,
        )
        db.add(snapshot)
        db.commit()
        db.refresh(repo)

        self._audit(
            db,
            team_id=team_id,
            event_type="REPOSITORY_ONBOARDED",
            message=f"Onboarded repository '{repo.name}' at commit {snap.commit_sha[:12]}",
            payload={"repository_id": repo.id, "source_type": source_type, "commit_sha": snap.commit_sha},
        )

        if auto_analyze:
            self.analyze_repository(db, repo_id=repo.id, team_id=team_id)
            db.refresh(repo)
        return repo

    def onboard_repository_archive(
        self,
        db: Session,
        *,
        team_id: str,
        archive_path: Path,
        repo_name: Optional[str] = None,
        target_language: str = "python",
        branch: str = "main",
        auto_analyze: bool = True,
    ) -> Repository:
        repo_id = uuid.uuid4().hex
        snap = self.git_service.onboard_from_archive(
            repo_id=repo_id, archive_path=archive_path, repo_name=repo_name, branch=branch
        )
        repo = Repository(
            id=repo_id,
            team_id=team_id,
            name=snap.repo_name,
            source_type="archive",
            source_url=None,
            default_branch=snap.branch,
            target_language=target_language,
            status=RepositoryStatus.ONBOARDED.value,
            local_mirror_path=str(snap.snapshot_path),
        )
        db.add(repo)
        snapshot = RepositorySnapshot(
            repository_id=repo.id,
            branch=snap.branch,
            commit_sha=snap.commit_sha,
            snapshot_path=str(snap.snapshot_path),
            file_count=snap.file_count,
        )
        db.add(snapshot)
        db.commit()
        db.refresh(repo)

        self._audit(
            db,
            team_id=team_id,
            event_type="REPOSITORY_ONBOARDED",
            message=f"Onboarded archive repository '{repo.name}' at commit {snap.commit_sha[:12]}",
            payload={"repository_id": repo.id, "source_type": "archive", "commit_sha": snap.commit_sha},
        )

        if auto_analyze:
            self.analyze_repository(db, repo_id=repo.id, team_id=team_id)
            db.refresh(repo)
        return repo

    # --- STEP 2: Repository Analysis ---
    def analyze_repository(self, db: Session, *, repo_id: str, team_id: str) -> RepositorySnapshot:
        repo = (
            db.query(Repository)
            .filter(Repository.id == repo_id, Repository.team_id == team_id)
            .first()
        )
        if not repo or not repo.snapshots:
            raise NotFoundError(f"Repository '{repo_id}' not found.")

        snapshot = repo.snapshots[0]
        repo.status = RepositoryStatus.ANALYZING.value
        db.commit()

        try:
            report = self.agent_repo_intel.run(
                RepoIntelligenceInput(
                    repo_name=repo.name,
                    snapshot_path=Path(snapshot.snapshot_path),
                    branch=snapshot.branch,
                    commit_sha=snapshot.commit_sha,
                    target_language=repo.target_language,
                ),
                db=db,
                team_id=team_id,
                step_name="repository_analysis",
                generation_mode=self.llm_provider.provider_name,
            )

            # Verify baseline tests in isolated copy
            baseline_passed: Optional[bool] = None
            if report.existing_tests:
                work_dir = self.git_service.create_isolated_copy(Path(snapshot.snapshot_path), prefix="base_chk")
                try:
                    rec = self.sandbox.run_pytest(work_dir, report.existing_tests, phase="baseline_health")
                    baseline_passed = rec.exit_code == 0 and rec.failed_count == 0 and rec.error_count == 0
                    report.baseline_health["baseline_tests_passed"] = baseline_passed
                    report.baseline_health["baseline_tests_passed_count"] = rec.passed_count
                    report.baseline_health["sandbox_backend"] = rec.sandbox_backend
                    report.baseline_health["is_fully_isolated"] = rec.is_fully_isolated
                finally:
                    safe_rmtree(work_dir)

            prod_mods = [m for m in report.modules if not m.is_test]
            coverage_est = (
                round(min(100.0, (report.existing_test_functions / max(1, len(prod_mods) * 2)) * 100.0), 1)
                if report.existing_test_functions > 0
                else 0.0
            )

            snapshot.intelligence_report = report.model_dump()
            snapshot.existing_test_count = report.existing_test_functions
            snapshot.baseline_tests_passed = baseline_passed
            snapshot.test_coverage_estimate = coverage_est

            repo.detected_language = report.primary_language
            repo.detected_framework = report.framework
            repo.status = RepositoryStatus.ANALYZED.value
            repo.error_message = None
            db.commit()
            db.refresh(snapshot)
            return snapshot
        except Exception as exc:
            repo.status = RepositoryStatus.FAILED.value
            repo.error_message = str(exc)
            db.commit()
            raise

    # --- STEPS 3–9: End-to-End Task Generation Factory Workflow ---
    def run_task_generation_workflow(
        self,
        db: Session,
        *,
        team_id: str,
        repository_id: str,
        num_tasks: int = 3,
        complexity_preference: str = "mixed",
        idempotency_key: Optional[str] = None,
    ) -> Workflow:
        if idempotency_key:
            existing = (
                db.query(Workflow)
                .filter(
                    Workflow.team_id == team_id,
                    Workflow.idempotency_key == idempotency_key,
                )
                .first()
            )
            if existing:
                return existing

        repo = (
            db.query(Repository)
            .filter(Repository.id == repository_id, Repository.team_id == team_id)
            .first()
        )
        if not repo or not repo.snapshots:
            raise NotFoundError(f"Repository '{repository_id}' not found.")

        snapshot = repo.snapshots[0]
        if not snapshot.intelligence_report:
            snapshot = self.analyze_repository(db, repo_id=repo.id, team_id=team_id)

        intel = RepoIntelligenceReport.model_validate(snapshot.intelligence_report)

        correlation_id = f"wf-{uuid.uuid4().hex[:12]}"
        set_correlation_id(correlation_id)
        t0 = time.perf_counter()

        workflow = Workflow(
            team_id=team_id,
            correlation_id=correlation_id,
            repository_id=repo.id,
            snapshot_id=snapshot.id,
            idempotency_key=idempotency_key,
            status=WorkflowStatus.RUNNING.value,
            current_step="TASK_GENERATION",
            generation_mode=self.llm_provider.provider_name,
            execution_backend=self.sandbox.backend_name,
            config={
                "num_tasks": num_tasks,
                "complexity_preference": complexity_preference,
            },
        )
        db.add(workflow)
        db.commit()
        db.refresh(workflow)

        self._audit(
            db,
            team_id=team_id,
            workflow_id=workflow.id,
            event_type="WORKFLOW_STARTED",
            message=f"Started AutoBench AI factory workflow for '{repo.name}' (num_tasks={num_tasks}, complexity={complexity_preference})",
            payload=workflow.config,
        )

        try:
            # Load prior tasks on this repository to prevent duplicates across runs
            prior_db_tasks = (
                db.query(CodingTask)
                .filter(CodingTask.repository_id == repo.id, CodingTask.team_id == team_id)
                .all()
            )
            prior_specs = [self._db_task_to_spec(t) for t in prior_db_tasks]

            # STEP 3: Coding Task Generation (Agent 2)
            gen_out = self.agent_task_gen.run(
                TaskGenerationInput(
                    intelligence=intel,
                    num_tasks=num_tasks,
                    complexity_preference=complexity_preference,
                    existing_task_titles=[t.title for t in prior_db_tasks],
                ),
                db=db,
                workflow_id=workflow.id,
                team_id=team_id,
                step_name="task_generation",
                generation_mode=self.llm_provider.provider_name,
            )

            # STEP 4: Diversity & Quality Review (Agent 6)
            workflow.current_step = "DIVERSITY_REVIEW"
            db.commit()
            div_result = self.agent_diversity.run(
                DiversityReviewInput(
                    candidates=gen_out.tasks,
                    existing_tasks=prior_specs,
                    repo_module_paths=[m.path for m in intel.modules if not m.is_test],
                    max_duplicate_similarity=self.settings.scoring_policy.max_duplicate_similarity,
                    min_clarity_score=self.settings.scoring_policy.min_clarity_score,
                ),
                db=db,
                workflow_id=workflow.id,
                team_id=team_id,
                step_name="diversity_and_quality_review",
                generation_mode="deterministic",
            )
            verdict_by_code = {v.task_code: v for v in div_result.verdicts}

            approved_count = 0
            rejected_count = 0
            failed_count = 0

            for spec in gen_out.tasks:
                verdict = verdict_by_code[spec.task_code]
                task_row = self._persist_candidate_task(
                    db=db,
                    team_id=team_id,
                    repo=repo,
                    snapshot=snapshot,
                    workflow=workflow,
                    spec=spec,
                    verdict=verdict,
                    generation_mode=gen_out.generation_mode,
                )

                if not verdict.accepted:
                    task_row.status = TaskLifecycleStatus.REJECTED.value
                    task_row.rejection_reason = "; ".join(verdict.rejection_reasons)
                    db.commit()
                    rejected_count += 1
                    continue

                # STEPS 5–9 per accepted candidate (isolated so one task failure never aborts others)
                try:
                    final_status = self._execute_task_engineering_pipeline(
                        db=db,
                        task_row=task_row,
                        spec=spec,
                        verdict=verdict,
                        intel=intel,
                        repo=repo,
                        snapshot=snapshot,
                        workflow=workflow,
                    )
                    if final_status == TaskLifecycleStatus.APPROVED.value:
                        approved_count += 1
                    elif final_status == TaskLifecycleStatus.VALIDATION_FAILED.value:
                        failed_count += 1
                    else:
                        rejected_count += 1
                except Exception as task_exc:
                    task_row.status = TaskLifecycleStatus.VALIDATION_FAILED.value
                    task_row.rejection_reason = f"Pipeline error: {task_exc}"
                    db.commit()
                    failed_count += 1
                    self._audit(
                        db,
                        team_id=team_id,
                        workflow_id=workflow.id,
                        task_id=task_row.id,
                        event_type="TASK_PIPELINE_ERROR",
                        severity="ERROR",
                        message=f"Task {task_row.task_code} failed during pipeline execution: {task_exc}",
                    )

            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            workflow.completed_at = datetime.now(timezone.utc)
            workflow.duration_ms = elapsed_ms
            workflow.current_step = "COMPLETED"
            workflow.summary = {
                "candidates_generated": len(gen_out.tasks),
                "diversity_accepted": div_result.accepted_count,
                "diversity_rejected": div_result.rejected_count,
                "tasks_approved": approved_count,
                "tasks_rejected": rejected_count,
                "tasks_validation_failed": failed_count,
                "complexity_distribution": div_result.complexity_distribution,
                "category_distribution": div_result.category_distribution,
            }
            if approved_count > 0 and (failed_count == 0 and rejected_count == 0):
                workflow.status = WorkflowStatus.COMPLETED.value
            elif approved_count > 0:
                workflow.status = WorkflowStatus.PARTIAL_SUCCESS.value
            else:
                workflow.status = WorkflowStatus.FAILED.value
                workflow.error_message = "No generated tasks passed mandatory validation and quality gates."

            db.commit()
            db.refresh(workflow)
            self._audit(
                db,
                team_id=team_id,
                workflow_id=workflow.id,
                event_type="WORKFLOW_FINISHED",
                message=f"Workflow finished with status {workflow.status} ({approved_count} approved, {rejected_count} rejected, {failed_count} failed)",
                payload=workflow.summary,
            )
            return workflow

        except Exception as exc:
            workflow.status = WorkflowStatus.FAILED.value
            workflow.current_step = "FAILED"
            workflow.error_message = str(exc)
            workflow.completed_at = datetime.now(timezone.utc)
            workflow.duration_ms = int((time.perf_counter() - t0) * 1000)
            db.commit()
            self._audit(
                db,
                team_id=team_id,
                workflow_id=workflow.id,
                event_type="WORKFLOW_FAILED",
                severity="ERROR",
                message=f"Workflow failed: {exc}",
            )
            raise

    def _persist_candidate_task(
        self,
        *,
        db: Session,
        team_id: str,
        repo: Repository,
        snapshot: RepositorySnapshot,
        workflow: Workflow,
        spec: CandidateTaskSpec,
        verdict: TaskDiversityVerdict,
        generation_mode: str,
    ) -> CodingTask:
        task_row = CodingTask(
            task_code=spec.task_code,
            team_id=team_id,
            repository_id=repo.id,
            snapshot_id=snapshot.id,
            workflow_id=workflow.id,
            baseline_commit_sha=snapshot.commit_sha,
            title=spec.title,
            category=spec.category,
            complexity=spec.complexity,
            status=TaskLifecycleStatus.UNDER_REVIEW.value,
            generation_mode=generation_mode,
            business_scenario=spec.business_scenario,
            problem_statement=spec.problem_statement,
            functional_requirements=spec.functional_requirements,
            non_functional_requirements=spec.non_functional_requirements,
            expected_io_behavior=spec.expected_io_behavior,
            edge_cases=spec.edge_cases,
            technical_constraints=spec.technical_constraints,
            relevant_modules=spec.relevant_modules,
            template_key=spec.template_key,
            diversity_score=verdict.diversity_score,
            max_similarity=verdict.combined_similarity,
            diversity_feedback=verdict.model_dump(),
        )
        db.add(task_row)
        db.flush()
        for ac in spec.acceptance_criteria:
            db.add(
                AcceptanceCriterion(
                    task_id=task_row.id,
                    criterion_code=ac.criterion_code,
                    description=ac.description,
                    verification_type=ac.verification_type,
                )
            )
        db.commit()
        db.refresh(task_row)
        return task_row

    def _execute_task_engineering_pipeline(
        self,
        *,
        db: Session,
        task_row: CodingTask,
        spec: CandidateTaskSpec,
        verdict: Optional[TaskDiversityVerdict],
        intel: RepoIntelligenceReport,
        repo: Repository,
        snapshot: RepositorySnapshot,
        workflow: Optional[Workflow],
        override_patch: Optional[str] = None,
        reuse_existing_impl: bool = False,
        reuse_existing_tests: bool = False,
    ) -> str:
        wf_id = workflow.id if workflow else task_row.workflow_id

        # STEP 5: Reference Implementation (Agent 3)
        if workflow:
            workflow.current_step = f"REFERENCE_IMPLEMENTATION:{spec.task_code}"
            db.commit()

        if override_patch is not None:
            from app.schemas.agents import ReferenceImplementationOutput

            ref_out = ReferenceImplementationOutput(
                task_code=spec.task_code,
                baseline_commit_sha=snapshot.commit_sha,
                patch_diff=override_patch,
                modified_files=spec.relevant_modules,
                explanation="Custom candidate patch submitted for independent validation.",
                execution_logs="Custom override patch supplied via validation API.",
                status="GENERATED",
                generation_mode="custom_override",
            )
        elif reuse_existing_impl and task_row.reference_implementations:
            latest_impl = task_row.reference_implementations[0]
            from app.schemas.agents import ReferenceImplementationOutput

            ref_out = ReferenceImplementationOutput(
                task_code=spec.task_code,
                baseline_commit_sha=latest_impl.baseline_commit_sha,
                patch_diff=latest_impl.patch_diff,
                modified_files=latest_impl.modified_files,
                explanation=latest_impl.explanation,
                execution_logs=latest_impl.execution_logs,
                status="GENERATED",
                generation_mode=latest_impl.generation_mode,
            )
        else:
            ref_out = self.agent_ref_impl.run(
                ReferenceImplementationInput(
                    task=spec,
                    snapshot_path=Path(snapshot.snapshot_path),
                    baseline_commit_sha=snapshot.commit_sha,
                ),
                db=db,
                workflow_id=wf_id,
                task_id=task_row.id,
                team_id=task_row.team_id,
                step_name="reference_implementation",
                generation_mode=self.llm_provider.provider_name,
            )
            db.add(
                ReferenceImplementation(
                    task_id=task_row.id,
                    baseline_commit_sha=snapshot.commit_sha,
                    patch_diff=ref_out.patch_diff,
                    modified_files=ref_out.modified_files,
                    explanation=ref_out.explanation,
                    execution_logs=ref_out.execution_logs,
                    status="GENERATED",
                    generation_mode=ref_out.generation_mode,
                )
            )
            db.commit()

        # STEP 6: Independent Test Generation (Agent 4 — STRICTLY BLINDED from ref_out!)
        if workflow:
            workflow.current_step = f"TEST_GENERATION:{spec.task_code}"
            db.commit()

        if reuse_existing_tests and task_row.test_suites:
            latest_ts = task_row.test_suites[0]
            ts_row = latest_ts
            test_out = TestSuiteOutput(
                task_code=spec.task_code,
                blinded_from_implementation=latest_ts.blinded_from_implementation,
                test_files=latest_ts.test_files,
                test_case_descriptions=[TestCaseDescription.model_validate(d) for d in latest_ts.test_case_descriptions],
                requirement_to_test_map=latest_ts.requirement_to_test_map,
                expected_outcomes=latest_ts.expected_outcomes,
                coverage_report=latest_ts.coverage_report,
                total_tests=latest_ts.total_tests,
                generation_mode=latest_ts.generation_mode,
            )
        else:
            test_out = self.agent_test_gen.run(
                TestGenerationInput(
                    task=spec,
                    intelligence=intel,
                    baseline_commit_sha=snapshot.commit_sha,
                ),
                db=db,
                workflow_id=wf_id,
                task_id=task_row.id,
                team_id=task_row.team_id,
                step_name="independent_test_generation",
                generation_mode=self.llm_provider.provider_name,
            )
            ts_row = TestSuite(
                task_id=task_row.id,
                blinded_from_implementation=True,
                test_files=test_out.test_files,
                test_case_descriptions=[d.model_dump() for d in test_out.test_case_descriptions],
                requirement_to_test_map=test_out.requirement_to_test_map,
                expected_outcomes=test_out.expected_outcomes,
                coverage_report=test_out.coverage_report,
                total_tests=test_out.total_tests,
                generation_mode=test_out.generation_mode,
            )
            db.add(ts_row)
            # Update AcceptanceCriterion traceability links
            for ac_row in task_row.acceptance_criteria:
                ac_row.mapped_tests = test_out.requirement_to_test_map.get(ac_row.criterion_code, [])
            db.commit()
            db.refresh(ts_row)

        # STEP 7: Independent Validation (Agent 5 — Deterministic Sandbox Execution)
        if workflow:
            workflow.current_step = f"INDEPENDENT_VALIDATION:{spec.task_code}"
            db.commit()

        validator = IndependentValidationAgent(git_service=self.git_service, sandbox=self.sandbox)
        val_out = validator.run(
            ValidationInput(
                task=spec,
                snapshot_path=Path(snapshot.snapshot_path),
                patch_diff=ref_out.patch_diff,
                modified_files=ref_out.modified_files,
                test_suite=test_out,
                existing_tests=intel.existing_tests,
                run_mutation_check=(override_patch is None),
            ),
            db=db,
            workflow_id=wf_id,
            task_id=task_row.id,
            team_id=task_row.team_id,
            step_name="independent_validation",
            generation_mode="deterministic",
        )

        # Persist individual TestExecution logs
        for ex in val_out.executions:
            db.add(
                TestExecution(
                    task_id=task_row.id,
                    test_suite_id=ts_row.id,
                    phase=ex.phase,
                    command=ex.command,
                    sandbox_backend=ex.sandbox_backend,
                    is_fully_isolated=ex.is_fully_isolated,
                    exit_code=ex.exit_code,
                    passed_count=ex.passed_count,
                    failed_count=ex.failed_count,
                    error_count=ex.error_count,
                    stdout=ex.stdout,
                    stderr=ex.stderr,
                    duration_ms=ex.duration_ms,
                    timed_out=ex.timed_out,
                )
            )

        val_row = ValidationReport(
            task_id=task_row.id,
            baseline_reproducible=val_out.baseline_reproducible,
            baseline_tests_failed_as_expected=val_out.baseline_tests_failed_as_expected,
            patch_applied_cleanly=val_out.patch_applied_cleanly,
            feature_tests_passed=val_out.feature_tests_passed,
            regression_tests_passed=val_out.regression_tests_passed,
            static_analysis_passed=val_out.static_analysis_passed,
            mutation_check_passed=val_out.mutation_check_passed,
            is_fully_isolated=val_out.is_fully_isolated,
            sandbox_backend=val_out.sandbox_backend,
            overall_passed=val_out.overall_passed,
            failure_reasons=val_out.failure_reasons,
            static_analysis_findings=val_out.static_analysis_findings,
            evidence=val_out.evidence,
        )
        db.add(val_row)

        # Update latest ReferenceImplementation validation status if not custom override
        if override_patch is None and task_row.reference_implementations:
            task_row.reference_implementations[0].status = "VALIDATED" if val_out.overall_passed else "FAILED"

        # STEP 8: Explainable 7-Dimension Quality Gate
        if workflow:
            workflow.current_step = f"QUALITY_GATE:{spec.task_code}"
            db.commit()

        score_res = self.scorer.score(
            task=spec,
            diversity_verdict=verdict,
            test_suite=test_out,
            validation=val_out,
        )
        db.add(
            TaskQualityScore(
                task_id=task_row.id,
                policy_version=score_res.policy_version,
                requirement_clarity=score_res.requirement_clarity,
                solvability=score_res.solvability,
                testability=score_res.testability,
                test_quality=score_res.test_quality,
                regression_safety=score_res.regression_safety,
                diversity=score_res.diversity,
                reproducibility=score_res.reproducibility,
                overall_score=score_res.overall_score,
                mandatory_gate_passed=score_res.mandatory_gate_passed,
                mandatory_override_reasons=score_res.mandatory_override_reasons,
                dimension_explanations=score_res.dimension_explanations,
                verdict=score_res.verdict,
            )
        )

        # If validating a custom override patch, do not overwrite an already-APPROVED task's status unless failed
        if override_patch is not None:
            if not val_out.overall_passed:
                self._audit(
                    db,
                    team_id=task_row.team_id,
                    workflow_id=wf_id,
                    task_id=task_row.id,
                    event_type="CUSTOM_PATCH_REJECTED",
                    severity="WARNING",
                    message=f"Custom candidate patch for {spec.task_code} was REJECTED by independent validator.",
                    payload={"failure_reasons": val_out.failure_reasons},
                )
            db.commit()
            return score_res.verdict

        if score_res.verdict == "APPROVED":
            task_row.status = TaskLifecycleStatus.VALIDATION_PASSED.value
            db.commit()

            # STEP 9: Reproducible Task Packaging (Agent 7)
            if workflow:
                workflow.current_step = f"TASK_PACKAGING:{spec.task_code}"
                db.commit()

            pkg_out = self.agent_packager.run(
                TaskPackagingInput(
                    repo_name=repo.name,
                    branch=snapshot.branch,
                    baseline_commit_sha=snapshot.commit_sha,
                    dependencies=intel.dependencies,
                    task=spec,
                    reference_impl=ref_out,
                    test_suite=test_out,
                    validation=val_out,
                    quality_score=score_res,
                    generation_mode=task_row.generation_mode,
                ),
                db=db,
                workflow_id=wf_id,
                task_id=task_row.id,
                team_id=task_row.team_id,
                step_name="task_packaging",
                generation_mode="deterministic",
            )
            db.add(
                Artifact(
                    team_id=task_row.team_id,
                    task_id=task_row.id,
                    package_name=pkg_out.package_name,
                    file_path=pkg_out.file_path,
                    sha256=pkg_out.sha256,
                    size_bytes=pkg_out.size_bytes,
                    manifest=pkg_out.manifest,
                )
            )
            task_row.status = TaskLifecycleStatus.APPROVED.value
            task_row.rejection_reason = None
            db.commit()
            return TaskLifecycleStatus.APPROVED.value

        task_row.status = (
            TaskLifecycleStatus.VALIDATION_FAILED.value
            if score_res.verdict == "VALIDATION_FAILED"
            else TaskLifecycleStatus.REJECTED.value
        )
        task_row.rejection_reason = "; ".join(score_res.mandatory_override_reasons or val_out.failure_reasons)
        db.commit()
        return task_row.status

    def validate_task(
        self,
        db: Session,
        *,
        task_id: str,
        team_id: str,
        override_patch: Optional[str] = None,
    ) -> CodingTask:
        task_row = (
            db.query(CodingTask)
            .filter(CodingTask.id == task_id, CodingTask.team_id == team_id)
            .first()
        )
        if not task_row:
            raise NotFoundError(f"Task '{task_id}' not found.")

        repo = task_row.repository
        snapshot = task_row.snapshot
        intel = RepoIntelligenceReport.model_validate(snapshot.intelligence_report)
        spec = self._db_task_to_spec(task_row)
        verdict = (
            TaskDiversityVerdict.model_validate(task_row.diversity_feedback)
            if task_row.diversity_feedback
            else None
        )

        self._execute_task_engineering_pipeline(
            db=db,
            task_row=task_row,
            spec=spec,
            verdict=verdict,
            intel=intel,
            repo=repo,
            snapshot=snapshot,
            workflow=None,
            override_patch=override_patch,
            reuse_existing_impl=(override_patch is None),
            reuse_existing_tests=True,
        )
        db.refresh(task_row)
        return task_row

    def retry_task(
        self,
        db: Session,
        *,
        task_id: str,
        team_id: str,
        regenerate_implementation: bool = True,
        regenerate_tests: bool = False,
    ) -> CodingTask:
        """Task-level retry & recovery without restarting the full workflow."""
        task_row = (
            db.query(CodingTask)
            .filter(CodingTask.id == task_id, CodingTask.team_id == team_id)
            .first()
        )
        if not task_row:
            raise NotFoundError(f"Task '{task_id}' not found.")

        self._audit(
            db,
            team_id=team_id,
            workflow_id=task_row.workflow_id,
            task_id=task_row.id,
            event_type="TASK_RETRY_TRIGGERED",
            message=f"Retrying task {task_row.task_code} (regen_impl={regenerate_implementation}, regen_tests={regenerate_tests})",
        )

        repo = task_row.repository
        snapshot = task_row.snapshot
        intel = RepoIntelligenceReport.model_validate(snapshot.intelligence_report)
        spec = self._db_task_to_spec(task_row)
        verdict = (
            TaskDiversityVerdict.model_validate(task_row.diversity_feedback)
            if task_row.diversity_feedback
            else None
        )

        self._execute_task_engineering_pipeline(
            db=db,
            task_row=task_row,
            spec=spec,
            verdict=verdict,
            intel=intel,
            repo=repo,
            snapshot=snapshot,
            workflow=None,
            override_patch=None,
            reuse_existing_impl=not regenerate_implementation,
            reuse_existing_tests=not regenerate_tests,
        )
        db.refresh(task_row)
        return task_row

    def _db_task_to_spec(self, row: CodingTask) -> CandidateTaskSpec:
        return CandidateTaskSpec(
            task_code=row.task_code,
            title=row.title,
            category=row.category,
            complexity=row.complexity,  # type: ignore[arg-type]
            business_scenario=row.business_scenario,
            problem_statement=row.problem_statement,
            functional_requirements=row.functional_requirements or [],
            non_functional_requirements=row.non_functional_requirements or [],
            acceptance_criteria=[
                AcceptanceCriterionSpec(
                    criterion_code=ac.criterion_code,
                    description=ac.description,
                    verification_type=ac.verification_type,  # type: ignore[arg-type]
                )
                for ac in row.acceptance_criteria
            ],
            expected_io_behavior=row.expected_io_behavior or {},
            edge_cases=row.edge_cases or [],
            technical_constraints=row.technical_constraints or [],
            relevant_modules=row.relevant_modules or [],
            template_key=row.template_key,
        )
