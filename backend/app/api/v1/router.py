"""Versioned REST API v1 endpoints for AutoBench AI."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError, SecurityViolationError, ValidationFailureError
from app.core.security import validate_team_id
from app.db.models import (
    AgentExecution,
    Artifact,
    AuditEvent,
    CodingTask,
    Repository,
    TaskLifecycleStatus,
    TaskQualityScore,
    TestExecution,
    ValidationReport,
    Workflow,
)
from app.db.session import get_db
from app.orchestration.workflow import WorkflowOrchestrator
from app.schemas.api import (
    PaginatedRepositoriesResponse,
    PaginatedTasksResponse,
    RepositoryCreateRequest,
    RepositoryResponse,
    ScoringPolicyUpdateRequest,
    SnapshotSummaryResponse,
    TaskGenerateRequest,
    TaskRetryRequest,
    TaskValidateRequest,
)

router = APIRouter()


def get_team_id(x_team_id: Optional[str] = Header(default="default", alias="X-Team-ID")) -> str:
    return validate_team_id(x_team_id)


def get_orchestrator(settings: Settings = Depends(get_settings)) -> WorkflowOrchestrator:
    return WorkflowOrchestrator(settings=settings)


def _serialize_repo(repo: Repository) -> RepositoryResponse:
    snap = repo.snapshots[0] if repo.snapshots else None
    snap_dto = (
        SnapshotSummaryResponse(
            id=snap.id,
            branch=snap.branch,
            commit_sha=snap.commit_sha,
            file_count=snap.file_count,
            existing_test_count=snap.existing_test_count,
            baseline_tests_passed=snap.baseline_tests_passed,
            test_coverage_estimate=snap.test_coverage_estimate,
            intelligence_report=snap.intelligence_report or {},
            created_at=snap.created_at,
        )
        if snap
        else None
    )
    return RepositoryResponse(
        id=repo.id,
        team_id=repo.team_id,
        name=repo.name,
        source_type=repo.source_type,
        source_url=repo.source_url,
        default_branch=repo.default_branch,
        target_language=repo.target_language,
        detected_language=repo.detected_language,
        detected_framework=repo.detected_framework,
        status=repo.status,
        error_message=repo.error_message,
        created_at=repo.created_at,
        updated_at=repo.updated_at,
        latest_snapshot=snap_dto,
    )


def _serialize_task(task: CodingTask, include_details: bool = False) -> Dict[str, Any]:
    latest_score = task.quality_scores[0] if task.quality_scores else None
    latest_val = task.validation_reports[0] if task.validation_reports else None
    latest_impl = task.reference_implementations[0] if task.reference_implementations else None
    latest_suite = task.test_suites[0] if task.test_suites else None
    latest_art = task.artifacts[0] if task.artifacts else None

    base: Dict[str, Any] = {
        "id": task.id,
        "task_code": task.task_code,
        "team_id": task.team_id,
        "repository_id": task.repository_id,
        "repository_name": task.repository.name if task.repository else "",
        "snapshot_id": task.snapshot_id,
        "workflow_id": task.workflow_id,
        "baseline_commit_sha": task.baseline_commit_sha,
        "title": task.title,
        "category": task.category,
        "complexity": task.complexity,
        "status": task.status,
        "generation_mode": task.generation_mode,
        "diversity_score": task.diversity_score,
        "max_similarity": task.max_similarity,
        "rejection_reason": task.rejection_reason,
        "overall_quality_score": latest_score.overall_score if latest_score else None,
        "validation_passed": latest_val.overall_passed if latest_val else None,
        "is_fully_isolated": latest_val.is_fully_isolated if latest_val else None,
        "sandbox_backend": latest_val.sandbox_backend if latest_val else None,
        "has_package": latest_art is not None,
        "package_name": latest_art.package_name if latest_art else None,
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
    }

    if not include_details:
        return base

    base.update(
        {
            "business_scenario": task.business_scenario,
            "problem_statement": task.problem_statement,
            "functional_requirements": task.functional_requirements,
            "non_functional_requirements": task.non_functional_requirements,
            "expected_io_behavior": task.expected_io_behavior,
            "edge_cases": task.edge_cases,
            "technical_constraints": task.technical_constraints,
            "relevant_modules": task.relevant_modules,
            "diversity_feedback": task.diversity_feedback,
            "acceptance_criteria": [
                {
                    "id": ac.id,
                    "criterion_code": ac.criterion_code,
                    "description": ac.description,
                    "verification_type": ac.verification_type,
                    "mapped_tests": ac.mapped_tests,
                }
                for ac in task.acceptance_criteria
            ],
            "reference_implementation": (
                {
                    "id": latest_impl.id,
                    "baseline_commit_sha": latest_impl.baseline_commit_sha,
                    "patch_diff": latest_impl.patch_diff,
                    "modified_files": latest_impl.modified_files,
                    "explanation": latest_impl.explanation,
                    "execution_logs": latest_impl.execution_logs,
                    "status": latest_impl.status,
                    "generation_mode": latest_impl.generation_mode,
                    "created_at": latest_impl.created_at.isoformat(),
                }
                if latest_impl
                else None
            ),
            "test_suite": (
                {
                    "id": latest_suite.id,
                    "blinded_from_implementation": latest_suite.blinded_from_implementation,
                    "test_files": latest_suite.test_files,
                    "test_case_descriptions": latest_suite.test_case_descriptions,
                    "requirement_to_test_map": latest_suite.requirement_to_test_map,
                    "expected_outcomes": latest_suite.expected_outcomes,
                    "coverage_report": latest_suite.coverage_report,
                    "total_tests": latest_suite.total_tests,
                    "generation_mode": latest_suite.generation_mode,
                    "created_at": latest_suite.created_at.isoformat(),
                }
                if latest_suite
                else None
            ),
            "test_executions": [
                {
                    "id": ex.id,
                    "phase": ex.phase,
                    "command": ex.command,
                    "sandbox_backend": ex.sandbox_backend,
                    "is_fully_isolated": ex.is_fully_isolated,
                    "exit_code": ex.exit_code,
                    "passed_count": ex.passed_count,
                    "failed_count": ex.failed_count,
                    "error_count": ex.error_count,
                    "stdout": ex.stdout,
                    "stderr": ex.stderr,
                    "duration_ms": ex.duration_ms,
                    "timed_out": ex.timed_out,
                    "executed_at": ex.executed_at.isoformat(),
                }
                for ex in task.test_executions[:20]
            ],
            "validation_report": (
                {
                    "id": latest_val.id,
                    "baseline_reproducible": latest_val.baseline_reproducible,
                    "baseline_tests_failed_as_expected": latest_val.baseline_tests_failed_as_expected,
                    "patch_applied_cleanly": latest_val.patch_applied_cleanly,
                    "feature_tests_passed": latest_val.feature_tests_passed,
                    "regression_tests_passed": latest_val.regression_tests_passed,
                    "static_analysis_passed": latest_val.static_analysis_passed,
                    "mutation_check_passed": latest_val.mutation_check_passed,
                    "is_fully_isolated": latest_val.is_fully_isolated,
                    "sandbox_backend": latest_val.sandbox_backend,
                    "overall_passed": latest_val.overall_passed,
                    "failure_reasons": latest_val.failure_reasons,
                    "static_analysis_findings": latest_val.static_analysis_findings,
                    "evidence": latest_val.evidence,
                    "created_at": latest_val.created_at.isoformat(),
                }
                if latest_val
                else None
            ),
            "quality_score": (
                {
                    "id": latest_score.id,
                    "policy_version": latest_score.policy_version,
                    "requirement_clarity": latest_score.requirement_clarity,
                    "solvability": latest_score.solvability,
                    "testability": latest_score.testability,
                    "test_quality": latest_score.test_quality,
                    "regression_safety": latest_score.regression_safety,
                    "diversity": latest_score.diversity,
                    "reproducibility": latest_score.reproducibility,
                    "overall_score": latest_score.overall_score,
                    "mandatory_gate_passed": latest_score.mandatory_gate_passed,
                    "mandatory_override_reasons": latest_score.mandatory_override_reasons,
                    "dimension_explanations": latest_score.dimension_explanations,
                    "verdict": latest_score.verdict,
                    "created_at": latest_score.created_at.isoformat(),
                }
                if latest_score
                else None
            ),
            "artifact": (
                {
                    "id": latest_art.id,
                    "package_name": latest_art.package_name,
                    "sha256": latest_art.sha256,
                    "size_bytes": latest_art.size_bytes,
                    "manifest": latest_art.manifest,
                    "created_at": latest_art.created_at.isoformat(),
                }
                if latest_art
                else None
            ),
        }
    )
    return base


def _serialize_workflow(wf: Workflow) -> Dict[str, Any]:
    return {
        "id": wf.id,
        "team_id": wf.team_id,
        "correlation_id": wf.correlation_id,
        "repository_id": wf.repository_id,
        "repository_name": wf.repository.name if wf.repository else "",
        "snapshot_id": wf.snapshot_id,
        "status": wf.status,
        "current_step": wf.current_step,
        "generation_mode": wf.generation_mode,
        "execution_backend": wf.execution_backend,
        "config": wf.config,
        "summary": wf.summary,
        "error_message": wf.error_message,
        "started_at": wf.started_at.isoformat(),
        "completed_at": wf.completed_at.isoformat() if wf.completed_at else None,
        "duration_ms": wf.duration_ms,
        "agent_executions": [
            {
                "id": ae.id,
                "task_id": ae.task_id,
                "agent_name": ae.agent_name,
                "step_name": ae.step_name,
                "status": ae.status,
                "attempt": ae.attempt,
                "max_attempts": ae.max_attempts,
                "generation_mode": ae.generation_mode,
                "prompt_version": ae.prompt_version,
                "input_summary": ae.input_summary,
                "output_summary": ae.output_summary,
                "error_category": ae.error_category,
                "error_message": ae.error_message,
                "started_at": ae.started_at.isoformat(),
                "completed_at": ae.completed_at.isoformat() if ae.completed_at else None,
                "duration_ms": ae.duration_ms,
            }
            for ae in wf.agent_executions
        ],
    }


# ==================== REPOSITORIES ====================
@router.post("/repositories", response_model=RepositoryResponse, status_code=201)
def create_repository(
    payload: RepositoryCreateRequest,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
    orchestrator: WorkflowOrchestrator = Depends(get_orchestrator),
) -> RepositoryResponse:
    repo = orchestrator.onboard_repository_url(
        db,
        team_id=team_id,
        url=payload.url,
        target_language=payload.target_language,
        branch=payload.branch,
        commit_sha=payload.commit_sha,
        name=payload.name,
        auto_analyze=payload.auto_analyze,
    )
    return _serialize_repo(repo)


@router.post("/repositories/upload", response_model=RepositoryResponse, status_code=201)
async def upload_repository_archive(
    file: UploadFile = File(...),
    name: Optional[str] = Form(default=None),
    target_language: str = Form(default="python"),
    branch: str = Form(default="main"),
    auto_analyze: bool = Form(default=True),
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
    settings: Settings = Depends(get_settings),
    orchestrator: WorkflowOrchestrator = Depends(get_orchestrator),
) -> RepositoryResponse:
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise SecurityViolationError("Only .zip repository archives are accepted.")

    max_bytes = settings.sandbox_max_upload_mb * 1024 * 1024
    content = await file.read()
    if len(content) > max_bytes:
        raise SecurityViolationError(
            f"Archive exceeds maximum upload size of {settings.sandbox_max_upload_mb} MB."
        )

    tmp_dir = Path(tempfile.mkdtemp(prefix="upload_"))
    try:
        zip_path = tmp_dir / "upload.zip"
        zip_path.write_bytes(content)
        repo = orchestrator.onboard_repository_archive(
            db,
            team_id=team_id,
            archive_path=zip_path,
            repo_name=name or Path(file.filename).stem,
            target_language=target_language,
            branch=branch,
            auto_analyze=auto_analyze,
        )
        return _serialize_repo(repo)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@router.get("/repositories", response_model=PaginatedRepositoriesResponse)
def list_repositories(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> PaginatedRepositoriesResponse:
    q = db.query(Repository).filter(Repository.team_id == team_id).order_by(Repository.created_at.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedRepositoriesResponse(
        items=[_serialize_repo(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/repositories/{repo_id}", response_model=RepositoryResponse)
def get_repository(
    repo_id: str,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> RepositoryResponse:
    repo = db.query(Repository).filter(Repository.id == repo_id, Repository.team_id == team_id).first()
    if not repo:
        raise NotFoundError(f"Repository '{repo_id}' not found.")
    return _serialize_repo(repo)


@router.post("/repositories/{repo_id}/analyze", response_model=RepositoryResponse)
def analyze_repository(
    repo_id: str,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
    orchestrator: WorkflowOrchestrator = Depends(get_orchestrator),
) -> RepositoryResponse:
    orchestrator.analyze_repository(db, repo_id=repo_id, team_id=team_id)
    repo = db.query(Repository).filter(Repository.id == repo_id, Repository.team_id == team_id).first()
    if not repo:
        raise NotFoundError(f"Repository '{repo_id}' not found.")
    return _serialize_repo(repo)


# ==================== TASKS ====================
@router.post("/tasks/generate")
def generate_tasks(
    payload: TaskGenerateRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
    orchestrator: WorkflowOrchestrator = Depends(get_orchestrator),
) -> Dict[str, Any]:
    wf = orchestrator.run_task_generation_workflow(
        db,
        team_id=team_id,
        repository_id=payload.repository_id,
        num_tasks=payload.num_tasks,
        complexity_preference=payload.complexity_preference,
        idempotency_key=idempotency_key,
    )
    tasks = db.query(CodingTask).filter(CodingTask.workflow_id == wf.id).all()
    return {
        "workflow": _serialize_workflow(wf),
        "tasks": [_serialize_task(t, include_details=False) for t in tasks],
    }


@router.get("/tasks", response_model=PaginatedTasksResponse)
def list_tasks(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: Optional[str] = Query(default=None),
    complexity: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    repository_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> PaginatedTasksResponse:
    q = db.query(CodingTask).filter(CodingTask.team_id == team_id)
    if repository_id:
        q = q.filter(CodingTask.repository_id == repository_id)
    if complexity:
        q = q.filter(CodingTask.complexity == complexity.lower())
    if status:
        q = q.filter(CodingTask.status == status.upper())
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (CodingTask.title.ilike(like))
            | (CodingTask.task_code.ilike(like))
            | (CodingTask.category.ilike(like))
        )

    q = q.order_by(CodingTask.created_at.desc())
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedTasksResponse(
        items=[_serialize_task(t, include_details=False) for t in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/tasks/{task_id}")
def get_task(
    task_id: str,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> Dict[str, Any]:
    task = db.query(CodingTask).filter(CodingTask.id == task_id, CodingTask.team_id == team_id).first()
    if not task:
        raise NotFoundError(f"Task '{task_id}' not found.")
    return _serialize_task(task, include_details=True)


@router.post("/tasks/{task_id}/validate")
def validate_task(
    task_id: str,
    payload: Optional[TaskValidateRequest] = None,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
    orchestrator: WorkflowOrchestrator = Depends(get_orchestrator),
) -> Dict[str, Any]:
    override_patch = payload.override_patch if payload else None
    task = orchestrator.validate_task(
        db, task_id=task_id, team_id=team_id, override_patch=override_patch
    )
    return _serialize_task(task, include_details=True)


@router.post("/tasks/{task_id}/retry")
def retry_task(
    task_id: str,
    payload: Optional[TaskRetryRequest] = None,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
    orchestrator: WorkflowOrchestrator = Depends(get_orchestrator),
) -> Dict[str, Any]:
    req = payload or TaskRetryRequest()
    task = orchestrator.retry_task(
        db,
        task_id=task_id,
        team_id=team_id,
        regenerate_implementation=req.regenerate_implementation,
        regenerate_tests=req.regenerate_tests,
    )
    return _serialize_task(task, include_details=True)


@router.get("/tasks/{task_id}/report")
def get_task_report(
    task_id: str,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> Dict[str, Any]:
    task = db.query(CodingTask).filter(CodingTask.id == task_id, CodingTask.team_id == team_id).first()
    if not task:
        raise NotFoundError(f"Task '{task_id}' not found.")
    full = _serialize_task(task, include_details=True)
    return {
        "task_id": task.id,
        "task_code": task.task_code,
        "title": task.title,
        "status": task.status,
        "baseline_commit_sha": task.baseline_commit_sha,
        "generation_mode": task.generation_mode,
        "diversity_feedback": full["diversity_feedback"],
        "validation_report": full["validation_report"],
        "quality_score": full["quality_score"],
        "test_executions": full["test_executions"],
        "artifact": full["artifact"],
    }


@router.get("/tasks/{task_id}/download")
def download_task_package(
    task_id: str,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> FileResponse:
    task = db.query(CodingTask).filter(CodingTask.id == task_id, CodingTask.team_id == team_id).first()
    if not task:
        raise NotFoundError(f"Task '{task_id}' not found.")
    if task.status != TaskLifecycleStatus.APPROVED.value or not task.artifacts:
        raise ValidationFailureError(
            f"Task '{task.task_code}' has status '{task.status}' and has no approved package available for download."
        )
    art = task.artifacts[0]
    fpath = Path(art.file_path)
    if not fpath.exists():
        raise NotFoundError("Artifact file not found on storage.")
    return FileResponse(
        path=str(fpath),
        filename=art.package_name,
        media_type="application/zip",
    )


# ==================== WORKFLOWS & EVENTS ====================
@router.get("/workflows")
def list_workflows(
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> Dict[str, Any]:
    rows = (
        db.query(Workflow)
        .filter(Workflow.team_id == team_id)
        .order_by(Workflow.started_at.desc())
        .limit(limit)
        .all()
    )
    return {"items": [_serialize_workflow(w) for w in rows], "total": len(rows)}


@router.get("/workflows/{workflow_id}")
def get_workflow(
    workflow_id: str,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> Dict[str, Any]:
    wf = db.query(Workflow).filter(Workflow.id == workflow_id, Workflow.team_id == team_id).first()
    if not wf:
        raise NotFoundError(f"Workflow '{workflow_id}' not found.")
    return _serialize_workflow(wf)


@router.get("/workflows/{workflow_id}/events")
def get_workflow_events(
    workflow_id: str,
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> Dict[str, Any]:
    wf = db.query(Workflow).filter(Workflow.id == workflow_id, Workflow.team_id == team_id).first()
    if not wf:
        raise NotFoundError(f"Workflow '{workflow_id}' not found.")
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.workflow_id == workflow_id, AuditEvent.team_id == team_id)
        .order_by(AuditEvent.created_at.asc())
        .all()
    )
    return {
        "workflow_id": workflow_id,
        "correlation_id": wf.correlation_id,
        "events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "actor": e.actor,
                "severity": e.severity,
                "message": e.message,
                "payload": e.payload,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }


# ==================== ANALYTICS ====================
@router.get("/analytics/overview")
def get_analytics_overview(
    db: Session = Depends(get_db),
    team_id: str = Depends(get_team_id),
) -> Dict[str, Any]:
    """Real database-backed enterprise evaluation metrics (never hardcoded)."""
    repos = db.query(Repository).filter(Repository.team_id == team_id).all()
    tasks = db.query(CodingTask).filter(CodingTask.team_id == team_id).all()
    workflows = db.query(Workflow).filter(Workflow.team_id == team_id).all()
    task_ids = [t.id for t in tasks]

    total_repos = len(repos)
    analyzed_repos = sum(1 for r in repos if r.status == "ANALYZED")
    total_tasks = len(tasks)
    approved_tasks = sum(1 for t in tasks if t.status == TaskLifecycleStatus.APPROVED.value)
    rejected_tasks = sum(
        1
        for t in tasks
        if t.status in {TaskLifecycleStatus.REJECTED.value, TaskLifecycleStatus.VALIDATION_FAILED.value}
    )

    val_reports = (
        db.query(ValidationReport).filter(ValidationReport.task_id.in_(task_ids)).all() if task_ids else []
    )
    val_passed = sum(1 for v in val_reports if v.overall_passed)
    val_failed = len(val_reports) - val_passed
    val_success_rate = round((val_passed / len(val_reports)) * 100.0, 1) if val_reports else 0.0

    # Latest quality score per task
    latest_scores: List[TaskQualityScore] = []
    for t in tasks:
        if t.quality_scores:
            latest_scores.append(t.quality_scores[0])

    avg_quality = (
        round(sum(s.overall_score for s in latest_scores) / len(latest_scores), 2)
        if latest_scores
        else 0.0
    )

    completed_wfs = [w for w in workflows if w.duration_ms is not None]
    avg_gen_ms = (
        int(sum(w.duration_ms or 0 for w in completed_wfs) / len(completed_wfs))
        if completed_wfs
        else 0
    )

    test_execs = (
        db.query(TestExecution).filter(TestExecution.task_id.in_(task_ids)).all() if task_ids else []
    )
    total_tests_passed = sum(e.passed_count for e in test_execs if e.phase in {"patched_feature", "patched_regression"})
    total_tests_failed = sum(e.failed_count + e.error_count for e in test_execs if e.phase in {"patched_feature", "patched_regression"})

    # Quality distribution histogram buckets
    buckets = {"90-100": 0, "80-89": 0, "70-79": 0, "<70": 0}
    for s in latest_scores:
        if s.overall_score >= 90:
            buckets["90-100"] += 1
        elif s.overall_score >= 80:
            buckets["80-89"] += 1
        elif s.overall_score >= 70:
            buckets["70-79"] += 1
        else:
            buckets["<70"] += 1

    # Complexity & category distribution
    complexity_dist: Dict[str, int] = {"low": 0, "medium": 0, "high": 0}
    category_dist: Dict[str, int] = {}
    status_dist: Dict[str, int] = {}
    duplicate_flagged = 0
    for t in tasks:
        complexity_dist[t.complexity] = complexity_dist.get(t.complexity, 0) + 1
        category_dist[t.category] = category_dist.get(t.category, 0) + 1
        status_dist[t.status] = status_dist.get(t.status, 0) + 1
        if t.max_similarity is not None and t.max_similarity >= 0.78:
            duplicate_flagged += 1

    # Agent performance aggregation
    wf_ids = [w.id for w in workflows]
    agent_rows = (
        db.query(AgentExecution).filter(AgentExecution.workflow_id.in_(wf_ids)).all() if wf_ids else []
    )
    agent_stats_map: Dict[str, Dict[str, Any]] = {}
    for row in agent_rows:
        st = agent_stats_map.setdefault(
            row.agent_name,
            {"agent_name": row.agent_name, "runs": 0, "succeeded": 0, "failed": 0, "total_ms": 0, "retries": 0},
        )
        st["runs"] += 1
        if row.status == "SUCCEEDED":
            st["succeeded"] += 1
        elif row.status == "FAILED":
            st["failed"] += 1
        st["total_ms"] += row.duration_ms or 0
        st["retries"] += max(0, row.attempt - 1)

    agent_performance = [
        {
            "agent_name": v["agent_name"],
            "runs": v["runs"],
            "succeeded": v["succeeded"],
            "failed": v["failed"],
            "success_rate": round((v["succeeded"] / max(1, v["runs"])) * 100.0, 1),
            "avg_duration_ms": int(v["total_ms"] / max(1, v["runs"])),
            "retries": v["retries"],
        }
        for v in agent_stats_map.values()
    ]

    # Average per-dimension scores
    avg_dimensions: Dict[str, float] = {}
    if latest_scores:
        for dim in (
            "requirement_clarity",
            "solvability",
            "testability",
            "test_quality",
            "regression_safety",
            "diversity",
            "reproducibility",
        ):
            avg_dimensions[dim] = round(
                sum(getattr(s, dim) for s in latest_scores) / len(latest_scores), 1
            )

    return {
        "kpis": {
            "total_repositories": total_repos,
            "analyzed_repositories": analyzed_repos,
            "total_tasks_generated": total_tasks,
            "tasks_approved": approved_tasks,
            "tasks_rejected": rejected_tasks,
            "validation_success_rate": val_success_rate,
            "average_quality_score": avg_quality,
            "average_generation_time_ms": avg_gen_ms,
            "test_executions_count": len(test_execs),
            "feature_and_regression_tests_passed": total_tests_passed,
            "feature_and_regression_tests_failed": total_tests_failed,
            "duplicates_detected": duplicate_flagged,
        },
        "validation_breakdown": {"passed": val_passed, "failed": val_failed},
        "quality_distribution": [{"bucket": k, "count": v} for k, v in buckets.items()],
        "complexity_distribution": [{"complexity": k, "count": v} for k, v in complexity_dist.items()],
        "category_distribution": [{"category": k, "count": v} for k, v in category_dist.items()],
        "status_distribution": [{"status": k, "count": v} for k, v in status_dist.items()],
        "average_dimension_scores": avg_dimensions,
        "agent_performance": agent_performance,
    }


# ==================== SYSTEM CONFIGURATION ====================
@router.get("/config")
def get_system_config(settings: Settings = Depends(get_settings)) -> Dict[str, Any]:
    from app.services.sandbox import DockerSandboxExecutor

    docker_ok = DockerSandboxExecutor(settings).is_docker_available()
    effective_backend = (
        "docker" if (settings.execution_backend == "docker" and docker_ok) else "local_dev_subprocess"
    )
    return {
        "app_name": settings.app_name,
        "app_env": settings.app_env,
        "llm": {
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "has_api_key": bool(
                (settings.llm_provider == "openai" and settings.openai_api_key)
                or (settings.llm_provider == "gemini" and settings.effective_gemini_api_key)
                or (settings.llm_provider == "anthropic" and settings.anthropic_api_key)
            ),
            "is_local_dev_mode": settings.llm_provider == "local_dev"
            or not bool(
                settings.openai_api_key
                or settings.effective_gemini_api_key
                or settings.anthropic_api_key
            ),
        },
        "sandbox": {
            "configured_backend": settings.execution_backend,
            "effective_backend": effective_backend,
            "docker_daemon_available": docker_ok,
            "is_fully_isolated": effective_backend == "docker",
            "docker_image": settings.sandbox_docker_image,
            "cpu_limit": settings.sandbox_cpu_limit,
            "memory_limit": settings.sandbox_memory_limit,
            "pids_limit": settings.sandbox_pids_limit,
            "timeout_seconds": settings.sandbox_timeout_seconds,
            "network_disabled": settings.sandbox_network_disabled,
        },
        "scoring_policy": settings.scoring_policy.model_dump(),
        "security_limitations": [
            "When Docker daemon is unavailable in development mode, execution degrades to local_dev_subprocess and is visibly tagged is_fully_isolated=false.",
            "Team isolation uses X-Team-ID header scoping; production internet-facing deployments should add an OIDC/JWT gateway.",
            "Standard Docker containers share the host Linux kernel; use gVisor (runsc) or Firecracker for adversarial public multi-tenant execution.",
        ],
    }


@router.put("/config/scoring-policy")
def update_scoring_policy(
    payload: ScoringPolicyUpdateRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    updates = payload.model_dump(exclude_none=True)
    for k, v in updates.items():
        setattr(settings.scoring_policy, k, v)
    return {"scoring_policy": settings.scoring_policy.model_dump()}


@router.post("/config/test-llm")
def test_llm_connection(settings: Settings = Depends(get_settings)) -> Dict[str, Any]:
    from app.llm.provider import build_llm_provider

    provider = build_llm_provider(settings)
    if provider.is_local_dev:
        return {
            "connected": False,
            "provider": provider.provider_name,
            "model": settings.llm_model,
            "message": "No external API key configured; currently running in explicit local_dev mode.",
        }
    resp = provider.complete_json(
        system_prompt="Return valid JSON only.",
        user_prompt='Respond with {"status": "ok", "provider": "connected"}.',
        temperature=0.0,
    )
    return {
        "connected": True,
        "provider": provider.provider_name,
        "model": settings.llm_model,
        "response": resp,
    }
