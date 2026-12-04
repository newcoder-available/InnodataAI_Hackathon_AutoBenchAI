"""SQLAlchemy 2.0 ORM models for all 13 AutoBench AI enterprise entities."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RepositoryStatus(str, Enum):
    ONBOARDED = "ONBOARDED"
    ANALYZING = "ANALYZING"
    ANALYZED = "ANALYZED"
    FAILED = "FAILED"


class WorkflowStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    FAILED = "FAILED"


class AgentExecutionStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    RETRYING = "RETRYING"


class TaskLifecycleStatus(str, Enum):
    GENERATED = "GENERATED"
    UNDER_REVIEW = "UNDER_REVIEW"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    VALIDATION_PASSED = "VALIDATION_PASSED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class TaskComplexity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# 1. Repository
class Repository(Base):
    __tablename__ = "repositories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    team_id: Mapped[str] = mapped_column(String(64), default="default", index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="git_url")  # git_url | archive | demo
    source_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    default_branch: Mapped[str] = mapped_column(String(128), default="main")
    target_language: Mapped[str] = mapped_column(String(64), default="python")
    detected_language: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    detected_framework: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=RepositoryStatus.ONBOARDED.value)
    local_mirror_path: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    snapshots: Mapped[List["RepositorySnapshot"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan", order_by="RepositorySnapshot.created_at.desc()"
    )
    workflows: Mapped[List["Workflow"]] = relationship(back_populates="repository", cascade="all, delete-orphan")
    tasks: Mapped[List["CodingTask"]] = relationship(back_populates="repository", cascade="all, delete-orphan")


# 2. RepositorySnapshot
class RepositorySnapshot(Base):
    __tablename__ = "repository_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    repository_id: Mapped[str] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"), index=True)
    branch: Mapped[str] = mapped_column(String(128), default="main")
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    snapshot_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    existing_test_count: Mapped[int] = mapped_column(Integer, default=0)
    baseline_tests_passed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    test_coverage_estimate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    intelligence_report: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    repository: Mapped["Repository"] = relationship(back_populates="snapshots")
    tasks: Mapped[List["CodingTask"]] = relationship(back_populates="snapshot")


# 3. Workflow
class Workflow(Base):
    __tablename__ = "workflows"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    team_id: Mapped[str] = mapped_column(String(64), default="default", index=True)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    repository_id: Mapped[str] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"), index=True)
    snapshot_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("repository_snapshots.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default=WorkflowStatus.PENDING.value)
    current_step: Mapped[str] = mapped_column(String(64), default="INITIALIZED")
    generation_mode: Mapped[str] = mapped_column(String(32), default="local_dev")
    execution_backend: Mapped[str] = mapped_column(String(32), default="docker")
    config: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    summary: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    repository: Mapped["Repository"] = relationship(back_populates="workflows")
    agent_executions: Mapped[List["AgentExecution"]] = relationship(
        back_populates="workflow", cascade="all, delete-orphan", order_by="AgentExecution.started_at.asc()"
    )
    tasks: Mapped[List["CodingTask"]] = relationship(back_populates="workflow")


# 4. AgentExecution
class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workflow_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workflows.id", ondelete="CASCADE"), nullable=True, index=True
    )
    task_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("coding_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    step_name: Mapped[str] = mapped_column(String(128), default="")
    status: Mapped[str] = mapped_column(String(32), default=AgentExecutionStatus.PENDING.value)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    generation_mode: Mapped[str] = mapped_column(String(32), default="local_dev")
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1.0.0")
    input_summary: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    output_summary: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    error_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    workflow: Mapped[Optional["Workflow"]] = relationship(back_populates="agent_executions")


# 5. CodingTask
class CodingTask(Base):
    __tablename__ = "coding_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    team_id: Mapped[str] = mapped_column(String(64), default="default", index=True)
    repository_id: Mapped[str] = mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"), index=True)
    snapshot_id: Mapped[str] = mapped_column(ForeignKey("repository_snapshots.id", ondelete="CASCADE"), index=True)
    workflow_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workflows.id", ondelete="SET NULL"), nullable=True, index=True
    )
    baseline_commit_sha: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="feature")
    complexity: Mapped[str] = mapped_column(String(32), default=TaskComplexity.MEDIUM.value)
    status: Mapped[str] = mapped_column(String(32), default=TaskLifecycleStatus.GENERATED.value, index=True)
    generation_mode: Mapped[str] = mapped_column(String(32), default="local_dev")

    business_scenario: Mapped[str] = mapped_column(Text, nullable=False)
    problem_statement: Mapped[str] = mapped_column(Text, nullable=False)
    functional_requirements: Mapped[List[str]] = mapped_column(JSON, default=list)
    non_functional_requirements: Mapped[List[str]] = mapped_column(JSON, default=list)
    expected_io_behavior: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    edge_cases: Mapped[List[str]] = mapped_column(JSON, default=list)
    technical_constraints: Mapped[List[str]] = mapped_column(JSON, default=list)
    relevant_modules: Mapped[List[str]] = mapped_column(JSON, default=list)
    template_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    # Diversity metadata populated by Agent 6
    diversity_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_similarity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    diversity_feedback: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    repository: Mapped["Repository"] = relationship(back_populates="tasks")
    snapshot: Mapped["RepositorySnapshot"] = relationship(back_populates="tasks")
    workflow: Mapped[Optional["Workflow"]] = relationship(back_populates="tasks")
    acceptance_criteria: Mapped[List["AcceptanceCriterion"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="AcceptanceCriterion.criterion_code.asc()"
    )
    reference_implementations: Mapped[List["ReferenceImplementation"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="ReferenceImplementation.created_at.desc()"
    )
    test_suites: Mapped[List["TestSuite"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="TestSuite.created_at.desc()"
    )
    test_executions: Mapped[List["TestExecution"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="TestExecution.executed_at.desc()"
    )
    validation_reports: Mapped[List["ValidationReport"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="ValidationReport.created_at.desc()"
    )
    quality_scores: Mapped[List["TaskQualityScore"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="TaskQualityScore.created_at.desc()"
    )
    artifacts: Mapped[List["Artifact"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="Artifact.created_at.desc()"
    )


# 6. AcceptanceCriterion
class AcceptanceCriterion(Base):
    __tablename__ = "acceptance_criteria"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("coding_tasks.id", ondelete="CASCADE"), index=True)
    criterion_code: Mapped[str] = mapped_column(String(32), nullable=False)  # e.g. AC-1
    description: Mapped[str] = mapped_column(Text, nullable=False)
    verification_type: Mapped[str] = mapped_column(String(64), default="functional")
    mapped_tests: Mapped[List[str]] = mapped_column(JSON, default=list)

    task: Mapped["CodingTask"] = relationship(back_populates="acceptance_criteria")


# 7. ReferenceImplementation
class ReferenceImplementation(Base):
    __tablename__ = "reference_implementations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("coding_tasks.id", ondelete="CASCADE"), index=True)
    baseline_commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    patch_diff: Mapped[str] = mapped_column(Text, nullable=False)
    modified_files: Mapped[List[str]] = mapped_column(JSON, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    execution_logs: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="GENERATED")  # GENERATED | VALIDATED | FAILED
    generation_mode: Mapped[str] = mapped_column(String(32), default="local_dev")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    task: Mapped["CodingTask"] = relationship(back_populates="reference_implementations")


# 8. TestSuite
class TestSuite(Base):
    __tablename__ = "test_suites"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("coding_tasks.id", ondelete="CASCADE"), index=True)
    blinded_from_implementation: Mapped[bool] = mapped_column(Boolean, default=True)
    test_files: Mapped[Dict[str, str]] = mapped_column(JSON, default=dict)  # path -> code
    test_case_descriptions: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    requirement_to_test_map: Mapped[Dict[str, List[str]]] = mapped_column(JSON, default=dict)
    expected_outcomes: Mapped[Dict[str, str]] = mapped_column(JSON, default=dict)
    coverage_report: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    total_tests: Mapped[int] = mapped_column(Integer, default=0)
    generation_mode: Mapped[str] = mapped_column(String(32), default="local_dev")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    task: Mapped["CodingTask"] = relationship(back_populates="test_suites")


# 9. TestExecution
class TestExecution(Base):
    __tablename__ = "test_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("coding_tasks.id", ondelete="CASCADE"), index=True)
    test_suite_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("test_suites.id", ondelete="SET NULL"), nullable=True
    )
    phase: Mapped[str] = mapped_column(String(64), nullable=False)
    # baseline_existing | baseline_new_tests | patched_feature | patched_regression | negative_mutation
    command: Mapped[str] = mapped_column(String(500), nullable=False)
    sandbox_backend: Mapped[str] = mapped_column(String(32), default="docker")
    is_fully_isolated: Mapped[bool] = mapped_column(Boolean, default=True)
    exit_code: Mapped[int] = mapped_column(Integer, nullable=False)
    passed_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    stdout: Mapped[str] = mapped_column(Text, default="")
    stderr: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    timed_out: Mapped[bool] = mapped_column(Boolean, default=False)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    task: Mapped["CodingTask"] = relationship(back_populates="test_executions")


# 10. ValidationReport
class ValidationReport(Base):
    __tablename__ = "validation_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("coding_tasks.id", ondelete="CASCADE"), index=True)
    baseline_reproducible: Mapped[bool] = mapped_column(Boolean, default=False)
    baseline_tests_failed_as_expected: Mapped[bool] = mapped_column(Boolean, default=False)
    patch_applied_cleanly: Mapped[bool] = mapped_column(Boolean, default=False)
    feature_tests_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    regression_tests_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    static_analysis_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    mutation_check_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_fully_isolated: Mapped[bool] = mapped_column(Boolean, default=True)
    sandbox_backend: Mapped[str] = mapped_column(String(32), default="docker")
    overall_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    failure_reasons: Mapped[List[str]] = mapped_column(JSON, default=list)
    static_analysis_findings: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    evidence: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    task: Mapped["CodingTask"] = relationship(back_populates="validation_reports")


# 11. TaskQualityScore
class TaskQualityScore(Base):
    __tablename__ = "task_quality_scores"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("coding_tasks.id", ondelete="CASCADE"), index=True)
    policy_version: Mapped[str] = mapped_column(String(32), default="v1.0.0")
    requirement_clarity: Mapped[float] = mapped_column(Float, nullable=False)
    solvability: Mapped[float] = mapped_column(Float, nullable=False)
    testability: Mapped[float] = mapped_column(Float, nullable=False)
    test_quality: Mapped[float] = mapped_column(Float, nullable=False)
    regression_safety: Mapped[float] = mapped_column(Float, nullable=False)
    diversity: Mapped[float] = mapped_column(Float, nullable=False)
    reproducibility: Mapped[float] = mapped_column(Float, nullable=False)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    mandatory_gate_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    mandatory_override_reasons: Mapped[List[str]] = mapped_column(JSON, default=list)
    dimension_explanations: Mapped[Dict[str, str]] = mapped_column(JSON, default=dict)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)  # APPROVED | REJECTED | VALIDATION_FAILED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    task: Mapped["CodingTask"] = relationship(back_populates="quality_scores")


# 12. Artifact
class Artifact(Base):
    __tablename__ = "artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    team_id: Mapped[str] = mapped_column(String(64), default="default", index=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("coding_tasks.id", ondelete="CASCADE"), index=True)
    package_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    manifest: Mapped[List[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    task: Mapped["CodingTask"] = relationship(back_populates="artifacts")


# 13. AuditEvent
class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    team_id: Mapped[str] = mapped_column(String(64), default="default", index=True)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    workflow_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    task_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(128), default="system")
    severity: Mapped[str] = mapped_column(String(16), default="INFO")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
