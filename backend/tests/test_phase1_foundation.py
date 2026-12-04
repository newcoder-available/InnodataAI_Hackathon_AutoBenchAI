"""Unit tests for Phase 1 Foundation: security guards, GitService, and DB schema."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.errors import SecurityViolationError
from app.core.security import (
    safe_extract_zip,
    validate_git_ref,
    validate_repository_url,
    validate_team_id,
)
from app.db.base import Base
from app.db.session import build_engine
from app.services.git_service import GitService


def test_security_rejects_unsafe_urls() -> None:
    assert validate_repository_url("https://github.com/org/repo.git") == "https://github.com/org/repo.git"
    assert validate_repository_url("demo://orderflow", allow_local_demo=True) == "demo://orderflow"

    for bad in [
        "file:///etc/passwd",
        "ssh://git@github.com/org/repo.git",
        "git://github.com/org/repo.git",
        "ext::sh -c touch /tmp/pwned",
        "-u ./malicious",
        "https://127.0.0.1/repo.git",
        "https://169.254.169.254/latest/meta-data",
        "https://user:secret@github.com/org/repo.git",
    ]:
        with pytest.raises(SecurityViolationError):
            validate_repository_url(bad, allow_local_demo=True)


def test_security_rejects_unsafe_git_refs_and_team_ids() -> None:
    assert validate_git_ref("main") == "main"
    assert validate_git_ref("feature/task-1") == "feature/task-1"
    for bad_ref in ["--upload-pack=sh", "../escape", "main;rm -rf /"]:
        with pytest.raises(SecurityViolationError):
            validate_git_ref(bad_ref)

    assert validate_team_id("team_alpha-1") == "team_alpha-1"
    with pytest.raises(SecurityViolationError):
        validate_team_id("bad/team;drop")


def test_zip_slip_traversal_blocked(tmp_path: Path) -> None:
    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../../escaped.txt", "malicious")

    with pytest.raises(SecurityViolationError):
        safe_extract_zip(evil_zip, tmp_path / "extract")


def test_git_service_demo_snapshot_and_patch_roundtrip(tmp_path: Path) -> None:
    settings = Settings(
        DATA_DIR=str(tmp_path / "data"),
        WORKSPACES_DIR=str(tmp_path / "data" / "workspaces"),
        ARTIFACTS_DIR=str(tmp_path / "data" / "artifacts"),
        DEMO_REPO_SOURCE_DIR=str(Path(__file__).resolve().parents[2] / "demo_repo"),
        ALLOW_LOCAL_DEMO_REPO=True,
    )
    git_svc = GitService(settings=settings)
    snap = git_svc.onboard_from_url(repo_id="repo1", url="demo://orderflow")
    assert snap.repo_name == "orderflow"
    assert len(snap.commit_sha) == 40
    assert snap.file_count >= 7

    # Isolated copy + diff + apply roundtrip on a fresh copy
    work1 = git_svc.create_isolated_copy(snap.snapshot_path, prefix="impl")
    git_svc.write_files_safely(work1, {"orderflow/extra.py": "def ping() -> str:\n    return 'pong'\n"})
    diff, modified = git_svc.generate_diff(work1)
    assert "orderflow/extra.py" in modified
    assert "def ping()" in diff

    work2 = git_svc.create_isolated_copy(snap.snapshot_path, prefix="val")
    ok, msg = git_svc.apply_patch(work2, diff)
    assert ok, msg
    assert (work2 / "orderflow" / "extra.py").exists()
    # Original snapshot must never be mutated
    assert not (snap.snapshot_path / "orderflow" / "extra.py").exists()


def test_all_13_database_tables_created(tmp_path: Path) -> None:
    import app.db.models  # noqa: F401

    engine = build_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(bind=engine)
    expected_tables = {
        "repositories",
        "repository_snapshots",
        "workflows",
        "agent_executions",
        "coding_tasks",
        "acceptance_criteria",
        "reference_implementations",
        "test_suites",
        "test_executions",
        "validation_reports",
        "task_quality_scores",
        "artifacts",
        "audit_events",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))
