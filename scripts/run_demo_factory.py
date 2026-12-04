"""End-to-end AutoBench AI demonstration & sample artifact exporter.

Demonstrates all 8 verification criteria from the AutoBench AI specification:
1. Analyze the deterministic OrderFlow repository (including README discrepancy detection).
2. Generate diverse feature-level coding tasks across complexity levels.
3. Produce isolated Git diff reference implementations.
4. Generate blinded independent tests mapped to acceptance criteria.
5. Execute tests deterministically (baseline, baseline-fail proof, feature, regression, mutation).
6. Verify passing reference solutions and compute 7-dimension quality scores.
7. Detect and REJECT an intentionally broken implementation.
8. Export reproducible ZIP task packages and human-readable validation reports into `samples/`.
"""

from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.models import CodingTask  # noqa: E402
from app.db.session import build_engine  # noqa: E402
from app.orchestration.workflow import WorkflowOrchestrator  # noqa: E402


def main() -> None:
    configure_logging("WARNING")
    samples_dir = ROOT / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)
    run_data = ROOT / "backend" / "data" / "demo_run"
    if run_data.exists():
        shutil.rmtree(run_data, ignore_errors=True)

    settings = Settings(
        DATA_DIR=str(run_data),
        WORKSPACES_DIR=str(run_data / "workspaces"),
        ARTIFACTS_DIR=str(run_data / "artifacts"),
        DEMO_REPO_SOURCE_DIR=str(ROOT / "demo_repo"),
        ALLOW_LOCAL_DEMO_REPO=True,
        EXECUTION_BACKEND="local_dev_subprocess",
        LLM_PROVIDER="local_dev",
        DATABASE_URL=f"sqlite:///{run_data / 'demo.db'}",
    )
    settings.ensure_directories()

    engine = build_engine(settings.database_url)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    orch = WorkflowOrchestrator(settings=settings)

    with SessionLocal() as db:
        print("=== STEP 1 & 2: Onboard & Analyze OrderFlow Demo Repository ===")
        repo = orch.onboard_repository_url(
            db, team_id="demo", url="demo://orderflow", target_language="python", auto_analyze=True
        )
        snap = repo.snapshots[0]
        intel = snap.intelligence_report
        print(f"Repository: {repo.name} | Commit: {snap.commit_sha[:12]} | Baseline Tests Passed: {snap.baseline_tests_passed}")
        print(f"README Discrepancies Caught: {intel['readme_verification']['discrepancies']}")

        print("\n=== STEP 3–9: Generate, Independently Test, Validate & Package 3 Diverse Tasks ===")
        wf = orch.run_task_generation_workflow(
            db, team_id="demo", repository_id=repo.id, num_tasks=3, complexity_preference="mixed"
        )
        print(f"Workflow {wf.correlation_id}: status={wf.status}, duration={wf.duration_ms}ms")
        print(f"Summary: {json.dumps(wf.summary, indent=2)}")

        tasks = db.query(CodingTask).filter(CodingTask.workflow_id == wf.id).all()
        exported = []
        for idx, t in enumerate(tasks, start=1):
            score = t.quality_scores[0]
            art = t.artifacts[0] if t.artifacts else None
            print(
                f"  [{idx}] {t.task_code} | {t.complexity:6s} | {t.category:20s} | "
                f"status={t.status} | score={score.overall_score}/100 | package={art.package_name if art else 'none'}"
            )
            if art:
                dest_zip = samples_dir / f"sample_task_{idx}_{t.category}.zip"
                shutil.copy2(art.file_path, dest_zip)
                # Also unpack the first task's validation report & README for instant inspection
                if idx == 1:
                    with zipfile.ZipFile(dest_zip, "r") as zf:
                        (samples_dir / "sample_validation_report.json").write_bytes(
                            zf.read("validation_report.json")
                        )
                        (samples_dir / "sample_requirements.md").write_bytes(zf.read("requirements.md"))
                exported.append(dest_zip.name)

        print("\n=== NEGATIVE VALIDATION PROOF: Intentionally Broken Implementation ===")
        target_task = tasks[0]
        good_patch = target_task.reference_implementations[0].patch_diff
        broken_patch = good_patch.replace("CustomerTier.GOLD: 0.10,", "CustomerTier.GOLD: 0.99,")
        if broken_patch == good_patch:
            broken_patch = good_patch.replace("round(", "round(0 * ")
        orch.validate_task(db, task_id=target_task.id, team_id="demo", override_patch=broken_patch)
        db.refresh(target_task)
        neg_val = target_task.validation_reports[0]
        print(f"Broken Patch Validation Passed? {neg_val.overall_passed} (expected: False)")
        print(f"Rejection Reasons: {neg_val.failure_reasons}")
        assert neg_val.overall_passed is False, "Broken implementation MUST be rejected!"

        (samples_dir / "negative_validation_proof.json").write_text(
            json.dumps(
                {
                    "task_code": target_task.task_code,
                    "title": target_task.title,
                    "overall_passed": neg_val.overall_passed,
                    "patch_applied_cleanly": neg_val.patch_applied_cleanly,
                    "feature_tests_passed": neg_val.feature_tests_passed,
                    "failure_reasons": neg_val.failure_reasons,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        print(f"\nExported sample artifacts to {samples_dir}: {exported}")


if __name__ == "__main__":
    main()
