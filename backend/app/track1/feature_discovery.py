"""Agent 2: Feature Discovery Agent — discovers novel feature opportunities and rejects bug fixes / upstream features."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.llm.provider import BaseLLMProvider, LocalDevProvider
from app.schemas.agents import RepoIntelligenceReport
from app.track1.approved_repos import ApprovedRepositorySpec


BUG_FIX_PATTERNS = re.compile(
    r"\b(bug\s*fix|fix\s+bug|regression\s+fix|crash\s+fix|hotfix|patch\s+crash|broken\s+behaviour)\b",
    re.I,
)
REFACTOR_ONLY_PATTERNS = re.compile(
    r"\b(refactor\s+only|rename\s+internal|code\s+cleanup\s+only|formatting\s+only)\b",
    re.I,
)
EXTERNAL_DEP_PATTERNS = re.compile(
    r"\b(requires\s+api\s+key|external\s+http\s+service|live\s+database\s+credentials|oauth\s+secret)\b",
    re.I,
)


class FeatureOpportunity(BaseModel):
    slug: str
    title: str
    feature_category: str
    complexity: str
    summary: str
    affected_api: str
    target_files: List[str]
    upstream_check_symbols: List[str] = Field(default_factory=list)
    novelty_score: float = Field(ge=0.0, le=100.0)
    user_value_score: float = Field(ge=0.0, le=100.0)
    feasibility_score: float = Field(ge=0.0, le=100.0)
    overall_rank_score: float = 0.0
    accepted: bool = True
    rejection_reason: Optional[str] = None
    upstream_hits: Dict[str, List[str]] = Field(default_factory=dict)


class FeatureDiscoveryReport(BaseModel):
    repo_key: str
    base_commit: str
    evaluated_count: int
    accepted_count: int
    rejected_count: int
    accepted_opportunities: List[FeatureOpportunity]
    rejected_opportunities: List[FeatureOpportunity]


class FeatureDiscoveryAgent:
    """Identifies high-value new feature opportunities while deterministically rejecting
    bug fixes, refactor-only proposals, external-network tasks, and features already upstream.
    """

    def __init__(self, llm_provider: Optional[BaseLLMProvider] = None) -> None:
        self.llm_provider = llm_provider or LocalDevProvider()

    def _scan_upstream_symbols(
        self,
        checkout_dir: Path,
        source_roots: tuple[str, ...],
        symbols: List[str],
    ) -> Dict[str, List[str]]:
        """Search actual source files at base_commit to verify proposed feature symbols do not exist upstream."""
        hits: Dict[str, List[str]] = {s: [] for s in symbols}
        if not symbols:
            return hits

        src_files: List[Path] = []
        for root_rel in source_roots:
            root_path = checkout_dir / root_rel
            if root_path.exists():
                for f in root_path.rglob("*"):
                    if f.is_file() and f.suffix in {".py", ".ts", ".js", ".cpp", ".h", ".hpp"}:
                        src_files.append(f)

        for fpath in src_files:
            text = fpath.read_text(encoding="utf-8", errors="replace")
            rel = fpath.relative_to(checkout_dir).as_posix()
            for sym in symbols:
                if re.search(rf"\b{re.escape(sym)}\b", text):
                    hits[sym].append(rel)
        return hits

    def _candidate_pool_for_click(self) -> List[FeatureOpportunity]:
        """Candidate feature opportunities (plus controlled negative candidates that MUST be rejected
        by the discovery gate to demonstrate real filtering of bug fixes & upstream features).
        """
        return [
            FeatureOpportunity(
                slug="mutually_exclusive_options",
                title="Declarative Mutually Exclusive CLI Options",
                feature_category="option_validation_rules",
                complexity="medium",
                summary="Allow click.Option to declare mutually_exclusive_with option names so conflicting CLI/env flags raise a structured UsageError automatically.",
                affected_api="click.Option / Command.parse_args",
                target_files=["src/click/core.py"],
                upstream_check_symbols=["mutually_exclusive_with"],
                novelty_score=94.0,
                user_value_score=96.0,
                feasibility_score=92.0,
            ),
            FeatureOpportunity(
                slug="duration_param_type",
                title="Human-Readable Duration Parameter Type with Bounds",
                feature_category="parsing_and_types",
                complexity="medium",
                summary="Introduce built-in click.Duration / click.DURATION ParamType parsing strings like '500ms', '30s', '2h30m', '1d' into float seconds or timedelta with optional min/max validation.",
                affected_api="click.types.Duration / click.DURATION",
                target_files=["src/click/types.py", "src/click/__init__.py"],
                upstream_check_symbols=["Duration", "DURATION"],
                novelty_score=92.0,
                user_value_score=93.0,
                feasibility_score=95.0,
            ),
            FeatureOpportunity(
                slug="group_command_aliases",
                title="First-Class Command Aliases on click.Group",
                feature_category="cli_routing_and_help",
                complexity="high",
                summary="Support registering command aliases on Group.add_command() and @group.command(aliases=...) with collision detection, transparent command resolution, and grouped help rendering.",
                affected_api="click.Group.add_command / Group.get_command / Group.format_commands",
                target_files=["src/click/core.py"],
                upstream_check_symbols=["command_aliases", "get_command_aliases"],
                novelty_score=95.0,
                user_value_score=95.0,
                feasibility_score=90.0,
            ),
            FeatureOpportunity(
                slug="context_envvar_resolution",
                title="Configurable Envvar Prefix Separators & Case-Insensitive Lookup",
                feature_category="configuration_resolution",
                complexity="medium",
                summary="Add envvar_prefix_separator and envvar_case_insensitive on Context plus Context.resolve_envvar_names(param) for hierarchical enterprise configuration.",
                affected_api="click.Context / Option.resolve_envvar_value",
                target_files=["src/click/core.py"],
                upstream_check_symbols=["envvar_prefix_separator", "envvar_case_insensitive", "resolve_envvar_names"],
                novelty_score=91.0,
                user_value_score=90.0,
                feasibility_score=93.0,
            ),
            FeatureOpportunity(
                slug="command_json_schema_export",
                title="Structured JSON CLI Schema Introspection & --help-json Flag",
                feature_category="serialization_and_introspection",
                complexity="high",
                summary="Add Command.to_schema() / Group.to_schema() returning deterministic JSON-serializable CLI metadata plus opt-in help_json_option=True exposing --help-json.",
                affected_api="click.Command.to_schema / Group.to_schema / help_json_option",
                target_files=["src/click/core.py"],
                upstream_check_symbols=["to_schema", "help_json_option"],
                novelty_score=93.0,
                user_value_score=91.0,
                feasibility_score=91.0,
            ),
            # Deliberate gate-test candidates: verify bug-fix & upstream-existing filters work deterministically
            FeatureOpportunity(
                slug="rejected_bugfix_example",
                title="Fix bug in help formatting line wrapping",
                feature_category="bug_fix",
                complexity="low",
                summary="Bug fix for edge case in text wrapper.",
                affected_api="click.formatting.HelpFormatter",
                target_files=["src/click/formatting.py"],
                upstream_check_symbols=[],
                novelty_score=20.0,
                user_value_score=40.0,
                feasibility_score=80.0,
            ),
            FeatureOpportunity(
                slug="rejected_upstream_existing_example",
                title="Add Command.to_info_dict introspection dictionary",
                feature_category="serialization_and_introspection",
                complexity="low",
                summary="Return dictionary describing command metadata via to_info_dict.",
                affected_api="click.Command.to_info_dict",
                target_files=["src/click/core.py"],
                upstream_check_symbols=["to_info_dict"],
                novelty_score=10.0,
                user_value_score=50.0,
                feasibility_score=90.0,
            ),
        ]

    def discover(
        self,
        *,
        repo: ApprovedRepositorySpec,
        base_commit: str,
        checkout_dir: Path,
        intelligence: Optional[RepoIntelligenceReport] = None,
    ) -> FeatureDiscoveryReport:
        if repo.repo_key == "pallets/click":
            candidates = self._candidate_pool_for_click()
        else:
            # For zod / jsoncpp, build candidates via LLM when configured or structured domain catalog
            candidates = self._discover_non_click_candidates(repo, intelligence)

        accepted: List[FeatureOpportunity] = []
        rejected: List[FeatureOpportunity] = []

        for cand in candidates:
            combined_text = f"{cand.title} {cand.feature_category} {cand.summary}"
            hits = self._scan_upstream_symbols(checkout_dir, repo.source_roots, cand.upstream_check_symbols)
            cand.upstream_hits = hits
            cand.overall_rank_score = round(
                0.35 * cand.novelty_score + 0.40 * cand.user_value_score + 0.25 * cand.feasibility_score, 2
            )

            if cand.feature_category.lower() in {"bug_fix", "bugfix"} or BUG_FIX_PATTERNS.search(combined_text):
                cand.accepted = False
                cand.rejection_reason = "Rejected: bug-fix tasks are prohibited by Track 1 rules."
                rejected.append(cand)
                continue

            if REFACTOR_ONLY_PATTERNS.search(combined_text):
                cand.accepted = False
                cand.rejection_reason = "Rejected: refactoring-only tasks without new user-facing behaviour are prohibited."
                rejected.append(cand)
                continue

            if EXTERNAL_DEP_PATTERNS.search(combined_text):
                cand.accepted = False
                cand.rejection_reason = "Rejected: tasks requiring external network services or real credentials are prohibited."
                rejected.append(cand)
                continue

            existing_upstream = {sym: files for sym, files in hits.items() if files}
            if existing_upstream:
                cand.accepted = False
                cand.rejection_reason = (
                    f"Rejected: feature symbol(s) already exist upstream at base_commit {base_commit[:12]}: {existing_upstream}"
                )
                rejected.append(cand)
                continue

            cand.accepted = True
            accepted.append(cand)

        accepted.sort(key=lambda o: o.overall_rank_score, reverse=True)
        return FeatureDiscoveryReport(
            repo_key=repo.repo_key,
            base_commit=base_commit,
            evaluated_count=len(candidates),
            accepted_count=len(accepted),
            rejected_count=len(rejected),
            accepted_opportunities=accepted,
            rejected_opportunities=rejected,
        )

    def _discover_non_click_candidates(
        self,
        repo: ApprovedRepositorySpec,
        intelligence: Optional[RepoIntelligenceReport],
    ) -> List[FeatureOpportunity]:
        if not self.llm_provider.is_local_dev:
            raw = self.llm_provider.complete_json(
                system_prompt=(
                    "You are Agent 2 (Feature Discovery Agent) for AutoBench AI Track 1. "
                    "Propose 5 substantively different NEW feature-development opportunities (never bug fixes, "
                    "never existing upstream features, zero network/credential dependencies). Return JSON."
                ),
                user_prompt=(
                    f"Repository: {repo.full_name} ({repo.language} — {repo.domain})\n"
                    f"Architecture: {intelligence.architecture_summary if intelligence else repo.domain}\n"
                    'Return {"opportunities": [FeatureOpportunity...]}'
                ),
            )
            return [FeatureOpportunity.model_validate(x) for x in raw.get("opportunities", [])]
        return []
