"""End-to-end API, Workflow, ZIP archive upload, team isolation, retry, and packaging tests."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.v1.router import get_orchestrator
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import build_engine, get_db
from app.main import create_app
from app.orchestration.workflow import WorkflowOrchestrator


def _build_test_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        DATA_DIR=str(tmp_path / "data"),
        WORKSPACES_DIR=str(tmp_path / "data" / "workspaces"),
        ARTIFACTS_DIR=str(tmp_path / "data" / "artifacts"),
        DEMO_REPO_SOURCE_DIR=str(Path(__file__).resolve().parents[2] / "demo_repo"),
        ALLOW_LOCAL_DEMO_REPO=True,
        EXECUTION_BACKEND="local_dev_subprocess",
        LLM_PROVIDER="local_dev",
        DATABASE_URL=f"sqlite:///{tmp_path / 'e2e.db'}",
    )
    settings.ensure_directories()
    engine = build_engine(settings.database_url)
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_orchestrator] = lambda: WorkflowOrchestrator(settings=settings)
    return TestClient(app)


def test_full_end_to_end_factory_workflow_and_package_download(tmp_path: Path) -> None:
    client = _build_test_client(tmp_path)
    headers = {"X-Team-ID": "team-alpha"}

    # 1. Onboard demo repo
    r_repo = client.post(
        "/api/v1/repositories",
        json={"url": "demo://orderflow", "target_language": "python", "auto_analyze": True},
        headers=headers,
    )
    assert r_repo.status_code == 201, r_repo.text
    repo = r_repo.json()
    assert repo["status"] == "ANALYZED"
    assert repo["detected_language"] == "python"
    assert repo["latest_snapshot"]["baseline_tests_passed"] is True

    # Team isolation check: team-beta must NOT see team-alpha's repository
    r_other = client.get(f"/api/v1/repositories/{repo['id']}", headers={"X-Team-ID": "team-beta"})
    assert r_other.status_code == 404

    # 2. Generate 3 diverse tasks end-to-end (with idempotency key)
    r_gen = client.post(
        "/api/v1/tasks/generate",
        json={"repository_id": repo["id"], "num_tasks": 3, "complexity_preference": "mixed"},
        headers={**headers, "Idempotency-Key": "idem-demo-001"},
    )
    assert r_gen.status_code == 200, r_gen.text
    gen_data = r_gen.json()
    wf = gen_data["workflow"]
    tasks = gen_data["tasks"]
    assert wf["status"] == "COMPLETED"
    assert len(tasks) == 3
    assert all(t["status"] == "APPROVED" for t in tasks)
    assert all(t["has_package"] is True for t in tasks)
    assert all(t["overall_quality_score"] >= 80.0 for t in tasks)

    # Idempotency check returns same workflow
    r_gen_repeat = client.post(
        "/api/v1/tasks/generate",
        json={"repository_id": repo["id"], "num_tasks": 3, "complexity_preference": "mixed"},
        headers={**headers, "Idempotency-Key": "idem-demo-001"},
    )
    assert r_gen_repeat.json()["workflow"]["id"] == wf["id"]

    # 3. Inspect task details, report, and workflow events
    task_id = tasks[0]["id"]
    r_detail = client.get(f"/api/v1/tasks/{task_id}", headers=headers)
    assert r_detail.status_code == 200
    detail = r_detail.json()
    assert detail["reference_implementation"]["status"] == "VALIDATED"
    assert detail["test_suite"]["blinded_from_implementation"] is True
    assert detail["validation_report"]["overall_passed"] is True
    assert detail["quality_score"]["verdict"] == "APPROVED"

    r_events = client.get(f"/api/v1/workflows/{wf['id']}/events", headers=headers)
    assert r_events.status_code == 200
    assert len(r_events.json()["events"]) >= 10

    # 4. Negative validation demonstration via API: submit intentionally broken patch
    good_patch = detail["reference_implementation"]["patch_diff"]
    broken_patch = good_patch.replace("CustomerTier.GOLD: 0.10,", "CustomerTier.GOLD: 0.99,")
    if broken_patch == good_patch:
        broken_patch = good_patch.replace("round(", "round(0 * ")
    r_neg = client.post(
        f"/api/v1/tasks/{task_id}/validate",
        json={"override_patch": broken_patch},
        headers=headers,
    )
    assert r_neg.status_code == 200
    assert r_neg.json()["validation_report"]["overall_passed"] is False

    # 5. Task-level retry restores APPROVED validation cleanly
    r_retry = client.post(
        f"/api/v1/tasks/{task_id}/retry",
        json={"regenerate_implementation": True, "regenerate_tests": False},
        headers=headers,
    )
    assert r_retry.status_code == 200
    assert r_retry.json()["status"] == "APPROVED"

    # 6. Download and verify all 9 required artifacts inside the reproducible ZIP package
    r_dl = client.get(f"/api/v1/tasks/{task_id}/download", headers=headers)
    assert r_dl.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r_dl.content), "r") as zf:
        names = set(zf.namelist())
        for required in [
            "task.json",
            "README.md",
            "requirements.md",
            "acceptance_criteria.json",
            "reference_solution.patch",
            "validation_report.json",
            "metadata.json",
        ]:
            assert required in names, f"Missing {required} in package"
        assert any(n.startswith("tests/") for n in names)
        assert any(n.startswith("execution_logs/") for n in names)
        meta = json.loads(zf.read("metadata.json").decode("utf-8"))
        assert meta["baseline_commit_sha"] == detail["baseline_commit_sha"]
        assert meta["validation_status"] == "APPROVED"

    # 7. Live database-backed Analytics Overview
    r_ana = client.get("/api/v1/analytics/overview", headers=headers)
    assert r_ana.status_code == 200
    kpis = r_ana.json()["kpis"]
    assert kpis["total_repositories"] == 1
    assert kpis["total_tasks_generated"] == 3
    assert kpis["tasks_approved"] == 3
    assert kpis["average_quality_score"] >= 80.0


def test_archive_upload_onboarding_and_generation(tmp_path: Path) -> None:
    client = _build_test_client(tmp_path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("miniapp/README.md", "# MiniApp\n- Basic arithmetic calculator\n")
        zf.writestr("miniapp/calc.py", "def add(a: int, b: int) -> int:\n    return a + b\n")
        zf.writestr("miniapp/tests/test_calc.py", "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")
    buf.seek(0)

    r_up = client.post(
        "/api/v1/repositories/upload",
        files={"file": ("miniapp.zip", buf.getvalue(), "application/zip")},
        data={"name": "miniapp", "target_language": "python", "auto_analyze": "true"},
    )
    assert r_up.status_code == 201, r_up.text
    repo = r_up.json()
    assert repo["source_type"] == "archive"
    assert repo["status"] == "ANALYZED"

    # Generate and validate a task on the arbitrary uploaded Python repo!
    r_gen = client.post(
        "/api/v1/tasks/generate",
        json={"repository_id": repo["id"], "num_tasks": 1, "complexity_preference": "medium"},
    )
    assert r_gen.status_code == 200, r_gen.text
    assert r_gen.json()["tasks"][0]["status"] == "APPROVED"
