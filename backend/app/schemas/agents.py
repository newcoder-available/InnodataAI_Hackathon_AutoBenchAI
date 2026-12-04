"""Strict Pydantic v2 schemas for all 7 specialised AutoBench AI agents."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


# --- Agent 1: Repository Intelligence ---
class SymbolInfo(BaseModel):
    name: str
    kind: Literal["class", "function", "method"]
    signature: str = ""
    docstring: str = ""


class ModuleInfo(BaseModel):
    path: str
    loc: int
    imports: List[str] = Field(default_factory=list)
    symbols: List[SymbolInfo] = Field(default_factory=list)
    is_test: bool = False
    is_entry_point: bool = False


class ReadmeVerification(BaseModel):
    readme_present: bool
    documented_features: List[str] = Field(default_factory=list)
    verified_against_code: List[str] = Field(default_factory=list)
    discrepancies: List[str] = Field(default_factory=list)


class RepoIntelligenceReport(BaseModel):
    repo_name: str
    baseline_commit_sha: str
    branch: str
    primary_language: str
    framework: str
    architecture_summary: str
    directory_tree: List[str] = Field(default_factory=list)
    entry_points: List[str] = Field(default_factory=list)
    dependencies: List[str] = Field(default_factory=list)
    modules: List[ModuleInfo] = Field(default_factory=list)
    existing_tests: List[str] = Field(default_factory=list)
    existing_test_functions: int = 0
    readme_verification: ReadmeVerification
    baseline_health: Dict[str, Any] = Field(default_factory=dict)
    task_opportunities: List[str] = Field(default_factory=list)


# --- Agent 2: Coding Task Generation ---
class AcceptanceCriterionSpec(BaseModel):
    criterion_code: str = Field(..., examples=["AC-1"])
    description: str
    verification_type: Literal["functional", "edge_case", "error_handling", "regression", "non_functional"] = "functional"


class CandidateTaskSpec(BaseModel):
    task_code: str
    title: str
    category: str = Field(..., description="e.g. pricing_logic, inventory_policy, workflow_analytics, error_recovery, integration")
    complexity: Literal["low", "medium", "high"]
    business_scenario: str
    problem_statement: str
    functional_requirements: List[str] = Field(min_length=2)
    non_functional_requirements: List[str] = Field(default_factory=list)
    acceptance_criteria: List[AcceptanceCriterionSpec] = Field(min_length=2)
    expected_io_behavior: Dict[str, Any] = Field(default_factory=dict)
    edge_cases: List[str] = Field(min_length=1)
    technical_constraints: List[str] = Field(default_factory=list)
    relevant_modules: List[str] = Field(min_length=1)
    template_key: Optional[str] = None


class TaskGenerationOutput(BaseModel):
    tasks: List[CandidateTaskSpec]
    generation_mode: str


# --- Agent 6: Diversity & Quality Review ---
class TaskDiversityVerdict(BaseModel):
    task_code: str
    accepted: bool
    diversity_score: float = Field(ge=0.0, le=100.0)
    clarity_score: float = Field(ge=0.0, le=100.0)
    max_semantic_similarity: float = Field(ge=0.0, le=1.0)
    structural_overlap: float = Field(ge=0.0, le=1.0)
    combined_similarity: float = Field(ge=0.0, le=1.0)
    most_similar_task_code: Optional[str] = None
    ambiguity_flags: List[str] = Field(default_factory=list)
    rejection_reasons: List[str] = Field(default_factory=list)
    improvement_suggestions: List[str] = Field(default_factory=list)


class DiversityReviewResult(BaseModel):
    verdicts: List[TaskDiversityVerdict]
    accepted_count: int
    rejected_count: int
    complexity_distribution: Dict[str, int] = Field(default_factory=dict)
    category_distribution: Dict[str, int] = Field(default_factory=dict)


# --- Agent 3: Reference Implementation ---
class ReferenceImplementationOutput(BaseModel):
    task_code: str
    baseline_commit_sha: str
    patch_diff: str
    modified_files: List[str]
    explanation: str
    execution_logs: str = ""
    status: Literal["GENERATED", "FAILED"] = "GENERATED"
    generation_mode: str


# --- Agent 4: Independent Test Generation (Blinded) ---
class TestCaseDescription(BaseModel):
    test_name: str
    category: Literal["positive", "negative", "boundary", "edge_case", "feature", "regression", "input_validation", "failure_handling"]
    criterion_codes: List[str]
    description: str
    expected_outcome: str


class TestSuiteOutput(BaseModel):
    task_code: str
    blinded_from_implementation: bool = True
    test_files: Dict[str, str]
    test_case_descriptions: List[TestCaseDescription]
    requirement_to_test_map: Dict[str, List[str]]
    expected_outcomes: Dict[str, str]
    coverage_report: Dict[str, Any] = Field(default_factory=dict)
    total_tests: int
    generation_mode: str


# --- Agent 5: Independent Validation ---
class SandboxExecutionRecord(BaseModel):
    phase: str
    command: str
    sandbox_backend: str
    is_fully_isolated: bool
    exit_code: int
    passed_count: int = 0
    failed_count: int = 0
    error_count: int = 0
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    timed_out: bool = False


class ValidationEvidence(BaseModel):
    task_code: str
    baseline_reproducible: bool
    baseline_tests_failed_as_expected: bool
    patch_applied_cleanly: bool
    feature_tests_passed: bool
    regression_tests_passed: bool
    static_analysis_passed: bool
    mutation_check_passed: bool
    is_fully_isolated: bool
    sandbox_backend: str
    overall_passed: bool
    failure_reasons: List[str] = Field(default_factory=list)
    static_analysis_findings: List[Dict[str, Any]] = Field(default_factory=list)
    executions: List[SandboxExecutionRecord] = Field(default_factory=list)
    evidence: Dict[str, Any] = Field(default_factory=dict)


# --- Quality Scoring Engine ---
class QualityScoreResult(BaseModel):
    policy_version: str
    requirement_clarity: float
    solvability: float
    testability: float
    test_quality: float
    regression_safety: float
    diversity: float
    reproducibility: float
    overall_score: float
    mandatory_gate_passed: bool
    mandatory_override_reasons: List[str] = Field(default_factory=list)
    dimension_explanations: Dict[str, str] = Field(default_factory=dict)
    verdict: Literal["APPROVED", "REJECTED", "VALIDATION_FAILED"]


# --- Agent 7: Task Packaging ---
class PackageResult(BaseModel):
    task_code: str
    package_name: str
    file_path: str
    sha256: str
    size_bytes: int
    manifest: List[str]
