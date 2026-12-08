"""Official Track 1 Coding Task Factory REST API endpoints (/api/v1/track1/*)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError, SecurityViolationError
from app.track1.approved_repos import get_approved_repository, list_approved_repositories
from app.track1.baseline_engine import BaselineIntegrityEngine
from app.track1.harbor_packager import get_harbor_version
from app.track1.harbor_validator import HarborValidationEngine
from app.track1.orchestrator import Track1FactoryOrchestrator

router = APIRouter(prefix="/track1", tags=["track1-factory"])

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_PACKAGES_DIR = REPO_ROOT / "harbor_tasks"
DEFAULT_EVIDENCE_DIR = REPO_ROOT / "validation_evidence"


def _writable_dir(default_dir: Path, tmp_subdir: str) -> Path:
    if os.environ.get("VERCEL"):
        target = Path("/tmp/autobench") / tmp_subdir
        target.mkdir(parents=True, exist_ok=True)
        return target
    return default_dir


def _readable_dir(default_dir: Path, tmp_subdir: str) -> Path:
    if os.environ.get("VERCEL"):
        tmp_dir = Path("/tmp/autobench") / tmp_subdir
        if tmp_dir.exists() and any(tmp_dir.iterdir()):
            return tmp_dir
    return default_dir


class BaselineValidateRequest(BaseModel):
    repo_key: str = "pallets/click"
    base_ref: Optional[str] = None
    use_docker: bool = True


class Track1RunRequest(BaseModel):
    repo_key: str = "pallets/click"
    base_ref: Optional[str] = None
    run_harbor_validation: bool = True
    run_mutation_tests: bool = True


@router.get("/repositories")
def get_approved_repos() -> Dict[str, Any]:
    repos = list_approved_repositories()
    return {
        "harbor_version": get_harbor_version(),
        "items": [
            {
                "repo_key": r.repo_key,
                "full_name": r.full_name,
                "url": r.url,
                "language": r.language,
                "domain": r.domain,
                "license_spdx": r.license_spdx,
                "test_runner": r.test_runner,
                "install_command": r.install_command,
                "build_command": r.build_command,
                "test_command": r.test_command,
                "docker_base_image": r.docker_base_image,
                "default_stable_tag": r.default_stable_tag,
                "default_base_commit": r.default_base_commit,
            }
            for r in repos
        ],
    }


@router.get("/commits")
def discover_commits(
    repo_key: str = Query(default="pallets/click"),
    limit: int = Query(default=6, ge=1, le=20),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    spec = get_approved_repository(repo_key)
    engine = BaselineIntegrityEngine(settings)
    commits = engine.discover_stable_commits(spec.repo_key, limit=limit)
    return {
        "repo_key": spec.repo_key,
        "url": spec.url,
        "commits": [c.model_dump() for c in commits],
    }


@router.post("/baseline/validate")
def validate_baseline(
    payload: BaselineValidateRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    engine = BaselineIntegrityEngine(settings)
    report = engine.validate_baseline(
        repo_key=payload.repo_key,
        ref=payload.base_ref,
        use_docker=payload.use_docker,
        save_logs_dir=_writable_dir(DEFAULT_EVIDENCE_DIR, "validation_evidence") / "baseline",
    )
    return report.model_dump()


@router.post("/runs")
def execute_track1_run(
    payload: Track1RunRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    orch = Track1FactoryOrchestrator(settings=settings)
    run = orch.run_factory(
        repo_key=payload.repo_key,
        base_ref=payload.base_ref,
        packages_root=_writable_dir(DEFAULT_PACKAGES_DIR, "harbor_tasks"),
        evidence_root=_writable_dir(DEFAULT_EVIDENCE_DIR, "validation_evidence"),
        run_harbor_validation=payload.run_harbor_validation,
        run_mutation_tests=payload.run_mutation_tests,
    )
    return run.model_dump()


@router.get("/runs/latest")
def get_latest_track1_run() -> Dict[str, Any]:
    evidence_dir = _readable_dir(DEFAULT_EVIDENCE_DIR, "validation_evidence")
    record_path = evidence_dir / "run_record.json"
    if not record_path.exists():
        return {"has_run": False, "run": None, "comparison_markdown": ""}
    data = json.loads(record_path.read_text(encoding="utf-8"))
    comp_path = evidence_dir / "comparison_report.md"
    comp_md = comp_path.read_text(encoding="utf-8") if comp_path.exists() else ""
    return {
        "has_run": True,
        "run": data,
        "comparison_markdown": comp_md,
    }


@router.post("/tasks/{task_id}/validate")
def revalidate_harbor_task(task_id: str) -> Dict[str, Any]:
    if not task_id.startswith("task_") or "/" in task_id or ".." in task_id:
        raise SecurityViolationError(f"Invalid task_id '{task_id}'.")
    task_dir = (_readable_dir(DEFAULT_PACKAGES_DIR, "harbor_tasks") / task_id).resolve()
    if not task_dir.exists():
        raise NotFoundError(f"Harbor task directory '{task_id}' not found.")

    validator = HarborValidationEngine()
    summary = validator.validate_task_package(
        task_id=task_id,
        task_dir=task_dir,
        evidence_dir=_writable_dir(DEFAULT_EVIDENCE_DIR, "validation_evidence") / "harbor_trials",
    )
    return summary.model_dump()


@router.get("/tasks/{task_id}/files")
def inspect_harbor_task_files(task_id: str) -> Dict[str, Any]:
    if not task_id.startswith("task_") or "/" in task_id or ".." in task_id:
        raise SecurityViolationError(f"Invalid task_id '{task_id}'.")
    task_dir = (_readable_dir(DEFAULT_PACKAGES_DIR, "harbor_tasks") / task_id).resolve()
    if not task_dir.exists():
        raise NotFoundError(f"Harbor task directory '{task_id}' not found.")

    files: Dict[str, str] = {}
    for fpath in sorted(task_dir.rglob("*")):
        if fpath.is_file():
            rel = fpath.relative_to(task_dir).as_posix()
            files[rel] = fpath.read_text(encoding="utf-8", errors="replace")
    return {
        "task_id": task_id,
        "task_dir": str(task_dir),
        "files": files,
    }
