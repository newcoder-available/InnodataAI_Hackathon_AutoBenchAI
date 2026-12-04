"""Agent 7: Task Packaging Agent — builds reproducible, self-contained challenge ZIP bundles."""

from __future__ import annotations

import hashlib
import json
import platform
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.agents.base import BaseAgent
from app.core.config import Settings, get_settings
from app.core.errors import ValidationFailureError
from app.core.logging import get_correlation_id
from app.schemas.agents import (
    CandidateTaskSpec,
    PackageResult,
    QualityScoreResult,
    ReferenceImplementationOutput,
    TestSuiteOutput,
    ValidationEvidence,
)


@dataclass
class TaskPackagingInput:
    repo_name: str
    branch: str
    baseline_commit_sha: str
    dependencies: List[str]
    task: CandidateTaskSpec
    reference_impl: ReferenceImplementationOutput
    test_suite: TestSuiteOutput
    validation: ValidationEvidence
    quality_score: QualityScoreResult
    generation_mode: str


class TaskPackagingAgent(BaseAgent[TaskPackagingInput, PackageResult]):
    """Packages APPROVED coding tasks into standardized, reproducible ZIP challenge archives.

    Required package contents:
    - task.json
    - README.md
    - requirements.md
    - acceptance_criteria.json
    - reference_solution.patch
    - tests/...
    - validation_report.json
    - execution_logs/...
    - metadata.json
    """

    agent_name = "TaskPackagingAgent"
    prompt_version = "v1.0.0"

    def __init__(self, settings: Optional[Settings] = None) -> None:
        super().__init__(max_retries=1, timeout_seconds=60)
        self.settings = settings or get_settings()
        self.settings.ensure_directories()

    def _summarize_input(self, payload: TaskPackagingInput) -> Dict[str, Any]:
        return {
            "task_code": payload.task.task_code,
            "verdict": payload.quality_score.verdict,
            "overall_score": payload.quality_score.overall_score,
        }

    def _summarize_output(self, result: PackageResult) -> Dict[str, Any]:
        return {
            "package_name": result.package_name,
            "size_bytes": result.size_bytes,
            "sha256": result.sha256[:16],
            "files_count": len(result.manifest),
        }

    def _execute(self, payload: TaskPackagingInput) -> PackageResult:
        if payload.quality_score.verdict != "APPROVED" or not payload.validation.overall_passed:
            raise ValidationFailureError(
                f"Cannot package task {payload.task.task_code}: verdict is '{payload.quality_score.verdict}', not APPROVED."
            )

        pkg_name = f"{payload.task.task_code}_{payload.repo_name}.zip".replace(" ", "_")
        pkg_path = (self.settings.artifacts_path / pkg_name).resolve()
        pkg_path.parent.mkdir(parents=True, exist_ok=True)

        files_map: Dict[str, str] = {}

        # 1. task.json
        files_map["task.json"] = payload.task.model_dump_json(indent=2)

        # 2. acceptance_criteria.json
        ac_payload = {
            "task_code": payload.task.task_code,
            "baseline_commit_sha": payload.baseline_commit_sha,
            "criteria": [
                {
                    **ac.model_dump(),
                    "mapped_tests": payload.test_suite.requirement_to_test_map.get(ac.criterion_code, []),
                }
                for ac in payload.task.acceptance_criteria
            ],
            "requirement_to_test_map": payload.test_suite.requirement_to_test_map,
        }
        files_map["acceptance_criteria.json"] = json.dumps(ac_payload, indent=2)

        # 3. requirements.md
        req_lines = [
            f"# {payload.task.title}",
            "",
            f"- **Task ID:** `{payload.task.task_code}`",
            f"- **Repository:** `{payload.repo_name}` (`{payload.branch}` @ `{payload.baseline_commit_sha}`)",
            f"- **Category:** `{payload.task.category}` | **Complexity:** `{payload.task.complexity}`",
            "",
            "## Business Scenario",
            payload.task.business_scenario,
            "",
            "## Problem Statement",
            payload.task.problem_statement,
            "",
            "## Functional Requirements",
            *[f"- {r}" for r in payload.task.functional_requirements],
            "",
            "## Non-Functional Requirements",
            *([f"- {r}" for r in payload.task.non_functional_requirements] or ["- Preserve existing architecture and coding standards."]),
            "",
            "## Acceptance Criteria",
            *[f"- **{ac.criterion_code}** ({ac.verification_type}): {ac.description}" for ac in payload.task.acceptance_criteria],
            "",
            "## Edge Cases",
            *[f"- {e}" for e in payload.task.edge_cases],
            "",
            "## Technical Constraints",
            *([f"- {c}" for c in payload.task.technical_constraints] or ["- Maintain backward compatibility."]),
            "",
            "## Relevant Modules",
            *[f"- `{m}`" for m in payload.task.relevant_modules],
            "",
        ]
        files_map["requirements.md"] = "\n".join(req_lines)

        # 4. README.md
        test_paths = " ".join(sorted(payload.test_suite.test_files.keys()))
        readme_lines = [
            f"# AutoBench AI Evaluation Package — `{payload.task.task_code}`",
            "",
            f"## {payload.task.title}",
            "",
            "This package is a self-contained, reproducible software engineering evaluation task generated and independently validated by **AutoBench AI**.",
            "",
            "### Baseline Environment",
            f"- **Repository:** `{payload.repo_name}`",
            f"- **Branch:** `{payload.branch}`",
            f"- **Baseline Commit SHA:** `{payload.baseline_commit_sha}`",
            f"- **Validation Status:** `APPROVED` (Overall Score: **{payload.quality_score.overall_score}/100**)",
            f"- **Sandbox Backend:** `{payload.validation.sandbox_backend}` (fully_isolated={payload.validation.is_fully_isolated})",
            f"- **Generation Mode:** `{payload.generation_mode}`",
            "",
            "### How to Evaluate an External Coding Agent",
            "1. Check out the target repository at the exact baseline commit SHA:",
            "   ```bash",
            f"   git checkout {payload.baseline_commit_sha}",
            "   ```",
            "2. Provide `requirements.md` and `acceptance_criteria.json` to the candidate coding agent (do NOT share `reference_solution.patch` or `tests/`).",
            "3. After the candidate implements the feature, copy `tests/` into the repository and run:",
            "   ```bash",
            f"   python -m pytest -v {test_paths}",
            "   python -m pytest -v",
            "   ```",
            "4. To reproduce the verified reference solution locally:",
            "   ```bash",
            "   git apply reference_solution.patch",
            f"   python -m pytest -v {test_paths}",
            "   ```",
            "",
            "### Package Contents",
            "- `task.json` — Complete structured task specification",
            "- `requirements.md` — Human/agent-readable engineering specification",
            "- `acceptance_criteria.json` — Criteria with traceability to independent tests",
            "- `reference_solution.patch` — Verified unified Git diff against baseline",
            "- `tests/` — Independently generated feature & edge-case pytest suite",
            "- `validation_report.json` — Deterministic validation evidence & 7-dimension quality score",
            "- `execution_logs/` — Raw stdout/stderr logs from every validation phase",
            "- `metadata.json` — Environment, dependencies, commands, and provenance metadata",
            "",
        ]
        files_map["README.md"] = "\n".join(readme_lines)

        # 5. reference_solution.patch
        files_map["reference_solution.patch"] = payload.reference_impl.patch_diff

        # 6. tests/
        for rel_test, content in payload.test_suite.test_files.items():
            clean = rel_test.lstrip("/")
            if not clean.startswith("tests/"):
                clean = f"tests/{clean}"
            files_map[clean] = content

        # 7. validation_report.json
        val_report = {
            "validation": payload.validation.model_dump(exclude={"executions"}),
            "quality_score": payload.quality_score.model_dump(),
            "test_suite_metadata": {
                "blinded_from_implementation": payload.test_suite.blinded_from_implementation,
                "total_tests": payload.test_suite.total_tests,
                "coverage_report": payload.test_suite.coverage_report,
                "test_case_descriptions": [d.model_dump() for d in payload.test_suite.test_case_descriptions],
            },
            "reference_implementation_summary": {
                "modified_files": payload.reference_impl.modified_files,
                "explanation": payload.reference_impl.explanation,
            },
        }
        files_map["validation_report.json"] = json.dumps(val_report, indent=2)

        # 8. execution_logs/
        for idx, rec in enumerate(payload.validation.executions, start=1):
            log_text = (
                f"Phase: {rec.phase}\n"
                f"Command: {rec.command}\n"
                f"Sandbox Backend: {rec.sandbox_backend} (fully_isolated={rec.is_fully_isolated})\n"
                f"Exit Code: {rec.exit_code} | Passed: {rec.passed_count} | Failed: {rec.failed_count} | Errors: {rec.error_count}\n"
                f"Duration: {rec.duration_ms}ms | Timed Out: {rec.timed_out}\n"
                f"\n--- STDOUT ---\n{rec.stdout}\n"
                f"\n--- STDERR ---\n{rec.stderr}\n"
            )
            files_map[f"execution_logs/{idx:02d}_{rec.phase}.log"] = log_text

        # 9. metadata.json
        metadata = {
            "schema_version": "1.0.0",
            "task_code": payload.task.task_code,
            "repository": payload.repo_name,
            "branch": payload.branch,
            "baseline_commit_sha": payload.baseline_commit_sha,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "correlation_id": get_correlation_id(),
            "generation_mode": payload.generation_mode,
            "validation_status": payload.quality_score.verdict,
            "overall_quality_score": payload.quality_score.overall_score,
            "environment": {
                "python_version": sys.version.split()[0],
                "platform": platform.platform(),
                "sandbox_backend": payload.validation.sandbox_backend,
                "is_fully_isolated": payload.validation.is_fully_isolated,
            },
            "dependencies": payload.dependencies,
            "execution_commands": {
                "apply_patch": "git apply reference_solution.patch",
                "run_feature_tests": f"python -m pytest -v {test_paths}",
                "run_all_tests": "python -m pytest -v",
            },
        }
        files_map["metadata.json"] = json.dumps(metadata, indent=2)

        manifest = sorted(files_map.keys())
        with zipfile.ZipFile(pkg_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel_name in manifest:
                zf.writestr(rel_name, files_map[rel_name])

        sha256 = hashlib.sha256(pkg_path.read_bytes()).hexdigest()
        size_bytes = pkg_path.stat().st_size

        return PackageResult(
            task_code=payload.task.task_code,
            package_name=pkg_name,
            file_path=str(pkg_path),
            sha256=sha256,
            size_bytes=size_bytes,
            manifest=manifest,
        )
