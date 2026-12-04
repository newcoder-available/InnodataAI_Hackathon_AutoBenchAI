"""Typed Pydantic v2 request and response contracts for AutoBench AI REST API v1."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class RepositoryCreateRequest(BaseModel):
    url: str = Field(..., description="HTTPS GitHub URL or 'demo://orderflow' for the bundled demo repo.")
    name: Optional[str] = None
    target_language: str = "python"
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    auto_analyze: bool = True


class SnapshotSummaryResponse(BaseModel):
    id: str
    branch: str
    commit_sha: str
    file_count: int
    existing_test_count: int
    baseline_tests_passed: Optional[bool]
    test_coverage_estimate: Optional[float]
    intelligence_report: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class RepositoryResponse(BaseModel):
    id: str
    team_id: str
    name: str
    source_type: str
    source_url: Optional[str]
    default_branch: str
    target_language: str
    detected_language: Optional[str]
    detected_framework: Optional[str]
    status: str
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime
    latest_snapshot: Optional[SnapshotSummaryResponse] = None


class PaginatedRepositoriesResponse(BaseModel):
    items: List[RepositoryResponse]
    total: int
    page: int
    page_size: int


class TaskGenerateRequest(BaseModel):
    repository_id: str
    num_tasks: int = Field(default=3, ge=1, le=5)
    complexity_preference: Literal["mixed", "low", "medium", "high"] = "mixed"


class TaskValidateRequest(BaseModel):
    override_patch: Optional[str] = Field(
        default=None,
        description="Optional unified Git diff patch to test negative/broken or third-party candidate solutions.",
    )


class TaskRetryRequest(BaseModel):
    regenerate_implementation: bool = True
    regenerate_tests: bool = False


class ScoringPolicyUpdateRequest(BaseModel):
    weight_requirement_clarity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    weight_solvability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    weight_testability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    weight_test_quality: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    weight_regression_safety: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    weight_diversity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    weight_reproducibility: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    min_overall_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    min_clarity_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    min_diversity_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    max_duplicate_similarity: Optional[float] = Field(default=None, ge=0.1, le=1.0)


class PaginatedTasksResponse(BaseModel):
    items: List[Dict[str, Any]]
    total: int
    page: int
    page_size: int
