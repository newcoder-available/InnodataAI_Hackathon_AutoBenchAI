"""Unit, contract, and packaging tests for the official Track 1 Harbor 0.25.x Coding Task Factory."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from harbor.models.task.config import TaskConfig

from app.core.errors import ValidationFailureError
from app.main import app
from app.track1.approved_repos import get_approved_repository, list_approved_repositories
from app.track1.feature_discovery import FeatureDiscoveryAgent
from app.track1.harbor_packager import HarborTaskPackager
from app.track1.task_generator import Track1TaskGenerator
from app.track1.test_generator import Track1IndependentTestGenerator


def test_approved_repository_registry_enforces_official_track1_targets() -> None:
    repos = list_approved_repositories()
    keys = {r.repo_key for r in repos}
    assert keys == {"pallets/click", "colinhacks/zod", "open-source-parsers/jsoncpp"}

    assert get_approved_repository("pallets/click").language == "Python"
    assert get_approved_repository("colinhacks/zod").language == "TypeScript"
    assert get_approved_repository("open-source-parsers/jsoncpp").language == "C++"

    for disallowed in ["django/django", "tiangolo/fastapi", "pallets/flask", "demo://orderflow"]:
        with pytest.raises(ValidationFailureError):
            get_approved_repository(disallowed)


def test_feature_discovery_rejects_bugfixes_and_upstream_existing_features(tmp_path: Path) -> None:
    # Build a tiny fake Click source tree containing `to_info_dict` (existing upstream)
    src_dir = tmp_path / "src" / "click"
    src_dir.mkdir(parents=True)
    (src_dir / "core.py").write_text("class Command:\n    def to_info_dict(self): return {}\n", encoding="utf-8")

    repo = get_approved_repository("pallets/click")
    report = FeatureDiscoveryAgent().discover(
        repo=repo,
        base_commit="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        checkout_dir=tmp_path,
    )
    assert report.accepted_count == 5
    assert report.rejected_count == 2
    reasons = " ".join(o.rejection_reason or "" for o in report.rejected_opportunities)
    assert "bug-fix" in reasons.lower()
    assert "already exist upstream" in reasons.lower()


def test_five_task_generation_diversity_gate_and_harbor_025_packaging(tmp_path: Path) -> None:
    src_dir = tmp_path / "repo" / "src" / "click"
    src_dir.mkdir(parents=True)
    (src_dir / "core.py").write_text("class Command:\n    def to_info_dict(self): return {}\n", encoding="utf-8")

    repo = get_approved_repository("pallets/click")
    base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
    disc = FeatureDiscoveryAgent().discover(repo=repo, base_commit=base_commit, checkout_dir=tmp_path / "repo")

    gen = Track1TaskGenerator()
    tasks = gen.generate_five_tasks(disc.accepted_opportunities)
    assert len(tasks) == 5

    div = gen.evaluate_substantive_diversity(tasks)
    assert div.all_passed_diversity_gate is True
    assert div.unique_categories == 5
    assert div.unique_api_surfaces == 5
    assert div.max_pairwise_similarity < 0.55

    # Verify Harbor 0.25.x packaging structure & strict TaskConfig validation
    test_gen = Track1IndependentTestGenerator()
    packager = HarborTaskPackager()
    tb = test_gen.generate(spec=tasks[0], existing_test_files=["tests/test_options.py", "tests/test_basic.py"])
    assert tb.blinded_from_reference_patch is True
    assert tb.total_feature_tests >= 5

    pkg = packager.package_task(
        output_root=tmp_path / "harbor_out",
        spec=tasks[0],
        repo=repo,
        base_commit=base_commit,
        patch_diff="diff --git a/a.py b/a.py\n",
        feature_test_files=tb.feature_test_files,
        fail_to_pass_nodeids=tb.fail_to_pass_nodeids,
        pass_to_pass_targets=tb.pass_to_pass_targets,
    )
    tdir = Path(pkg.task_dir)
    assert (tdir / "instruction.md").exists()
    assert (tdir / "solution" / "patch.diff").exists()
    assert (tdir / "solution" / "solve.sh").exists()
    assert (tdir / "tests" / "test.sh").exists()
    assert (tdir / "tests" / "fail_to_pass.json").exists()
    assert (tdir / "tests" / "pass_to_pass.json").exists()
    assert (tdir / "environment" / "Dockerfile").exists()
    assert (tdir / "task.toml").exists()

    # Validate task.toml parses cleanly with Harbor 0.25.x TaskConfig and stores exact 40-char base_commit
    parsed_toml = tomllib.loads((tdir / "task.toml").read_text(encoding="utf-8"))
    cfg = TaskConfig.model_validate(parsed_toml)
    assert cfg.metadata["base_commit"] == base_commit
    assert cfg.metadata["repository"] == "pallets/click"

    f2p = json.loads((tdir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
    p2p = json.loads((tdir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))
    assert len(f2p["tests"]) == tb.total_feature_tests
    assert "tests/test_options.py" in p2p["tests"]


def test_track1_api_endpoints_registered() -> None:
    client = TestClient(app)
    r = client.get("/api/v1/track1/repositories")
    assert r.status_code == 200
    data = r.json()
    assert data["harbor_version"].startswith("0.25.")
    assert len(data["items"]) == 3
