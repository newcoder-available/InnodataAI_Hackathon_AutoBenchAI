"""Registry of the three officially approved Innodata Track 1 starter repositories."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from app.core.errors import ValidationFailureError


@dataclass(frozen=True)
class ApprovedRepositorySpec:
    repo_key: str
    full_name: str
    url: str
    language: str
    domain: str
    license_spdx: str
    test_runner: str
    install_command: str
    build_command: str
    test_command: str
    docker_base_image: str
    default_stable_tag: str
    default_base_commit: str
    source_roots: tuple[str, ...]
    test_roots: tuple[str, ...]


APPROVED_REPOSITORIES: Dict[str, ApprovedRepositorySpec] = {
    "pallets/click": ApprovedRepositorySpec(
        repo_key="pallets/click",
        full_name="pallets/click",
        url="https://github.com/pallets/click.git",
        language="Python",
        domain="Command-line interface toolkit",
        license_spdx="BSD-3-Clause",
        test_runner="pytest",
        install_command="pip install -e .",
        build_command="pip install --no-build-isolation -e .",
        test_command="pytest",
        docker_base_image="python:3.12-slim",
        default_stable_tag="8.5.1",
        default_base_commit="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        source_roots=("src/click",),
        test_roots=("tests",),
    ),
    "colinhacks/zod": ApprovedRepositorySpec(
        repo_key="colinhacks/zod",
        full_name="colinhacks/zod",
        url="https://github.com/colinhacks/zod.git",
        language="TypeScript",
        domain="Schema-validation library",
        license_spdx="MIT",
        test_runner="vitest",
        install_command="pnpm install",
        build_command="pnpm build",
        test_command="pnpm test",
        docker_base_image="node:22-slim",
        default_stable_tag="v3.24.2",
        default_base_commit="",
        source_roots=("src", "packages/zod/src"),
        test_roots=("src/__tests__", "packages/zod/src"),
    ),
    "open-source-parsers/jsoncpp": ApprovedRepositorySpec(
        repo_key="open-source-parsers/jsoncpp",
        full_name="open-source-parsers/jsoncpp",
        url="https://github.com/open-source-parsers/jsoncpp.git",
        language="C++",
        domain="JSON parsing and serialization library",
        license_spdx="MIT",
        test_runner="ctest",
        install_command="cmake -B build -DCMAKE_BUILD_TYPE=Release -DJSONCPP_WITH_TESTS=ON",
        build_command="cmake --build build -j",
        test_command="ctest --test-dir build --output-on-failure",
        docker_base_image="gcc:14",
        default_stable_tag="1.9.6",
        default_base_commit="",
        source_roots=("include/json", "src/lib_json"),
        test_roots=("src/test_lib_json",),
    ),
}


def get_approved_repository(repo_key: str) -> ApprovedRepositorySpec:
    normalized = repo_key.strip().lower()
    for key, spec in APPROVED_REPOSITORIES.items():
        if key.lower() == normalized or spec.url.lower().rstrip(".git") == normalized.rstrip(".git"):
            return spec
    raise ValidationFailureError(
        f"Repository '{repo_key}' is not an approved Track 1 starter repository. "
        f"Allowed options: {', '.join(APPROVED_REPOSITORIES.keys())}."
    )


def list_approved_repositories() -> List[ApprovedRepositorySpec]:
    return list(APPROVED_REPOSITORIES.values())
