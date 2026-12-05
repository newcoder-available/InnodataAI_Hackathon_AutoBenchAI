"""Agent 3 (Task Generation) & Agent 7 (Substantive Diversity Gate) for Track 1 five-task runs."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, List, Set

from pydantic import BaseModel, Field

from app.core.errors import ValidationFailureError
from app.track1.feature_discovery import FeatureOpportunity
from app.track1.harbor_packager import Track1TaskSpec


STOP_WORDS: Set[str] = {
    "the", "and", "for", "with", "that", "this", "from", "into", "must", "should", "when", "where",
    "have", "will", "their", "them", "they", "also", "only", "been", "being", "than", "then",
    "are", "was", "were", "can", "all", "any", "not", "but", "use", "using", "support", "add", "click",
}


def _tokens(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z][a-z0-9_]{2,}", text.lower()) if t not in STOP_WORDS]


def _cosine(a: str, b: str, corpus: List[str]) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    n = len(corpus)
    df: Counter[str] = Counter()
    for doc in corpus:
        for w in set(_tokens(doc)):
            df[w] += 1

    def vec(toks: List[str]) -> Dict[str, float]:
        c = Counter(toks)
        tot = len(toks)
        return {w: (cnt / tot) * (math.log((1 + n) / (1 + df.get(w, 0))) + 1.0) for w, cnt in c.items()}

    va, vb = vec(ta), vec(tb)
    dot = sum(va[k] * vb[k] for k in set(va) & set(vb))
    na = math.sqrt(sum(v * v for v in va.values()))
    nb = math.sqrt(sum(v * v for v in vb.values()))
    return round(dot / (na * nb), 4) if na and nb else 0.0


class DiversityAssessmentItem(BaseModel):
    task_id: str
    slug: str
    feature_category: str
    max_pairwise_similarity: float
    distinct_api_surface: bool
    distinct_category: bool
    clarity_score: float
    diversity_score: float
    passed_gate: bool
    notes: List[str] = Field(default_factory=list)


class FiveTaskDiversityReport(BaseModel):
    total_tasks: int
    unique_categories: int
    unique_api_surfaces: int
    max_pairwise_similarity: float
    all_passed_diversity_gate: bool
    items: List[DiversityAssessmentItem]


class Track1TaskGenerator:
    """Generates five substantively different feature specifications from discovered opportunities."""

    def generate_five_tasks(self, opportunities: List[FeatureOpportunity]) -> List[Track1TaskSpec]:
        spec_builders = {
            "mutually_exclusive_options": self._spec_mutually_exclusive_options,
            "duration_param_type": self._spec_duration_param_type,
            "group_command_aliases": self._spec_group_command_aliases,
            "context_envvar_resolution": self._spec_context_envvar_resolution,
            "command_json_schema_export": self._spec_command_json_schema_export,
        }

        tasks: List[Track1TaskSpec] = []
        for opp in opportunities:
            if opp.slug in spec_builders:
                idx = len(tasks) + 1
                tasks.append(spec_builders[opp.slug](f"task_{idx:03d}"))
            if len(tasks) == 5:
                break

        if len(tasks) != 5:
            raise ValidationFailureError(
                f"Track 1 requires exactly 5 substantively different feature tasks, but only {len(tasks)} were generated."
            )
        return tasks

    def evaluate_substantive_diversity(self, tasks: List[Track1TaskSpec]) -> FiveTaskDiversityReport:
        """Agent 7 diversity gate: enforces 5 unique categories, distinct API surfaces, low semantic/structural overlap, and clarity."""
        docs = [
            f"{t.title} {t.feature_category} {t.behaviour_introduced} {t.affected_api} "
            f"{t.problem_statement} {' '.join(t.functional_requirements)}"
            for t in tasks
        ]
        cats = [t.feature_category for t in tasks]
        apis = [t.affected_api for t in tasks]

        items: List[DiversityAssessmentItem] = []
        global_max_sim = 0.0

        for i, task in enumerate(tasks):
            max_sim = 0.0
            for j, other in enumerate(tasks):
                if i == j:
                    continue
                sem = _cosine(docs[i], docs[j], docs)
                req_a = set(_tokens(" ".join(task.functional_requirements)))
                req_b = set(_tokens(" ".join(other.functional_requirements)))
                req_jacc = len(req_a & req_b) / max(1, len(req_a | req_b))
                cat_eq = 1.0 if task.feature_category == other.feature_category else 0.0
                combined = round(0.50 * sem + 0.30 * req_jacc + 0.20 * cat_eq, 4)
                max_sim = max(max_sim, combined)
            global_max_sim = max(global_max_sim, max_sim)

            distinct_cat = cats.count(task.feature_category) == 1
            distinct_api = apis.count(task.affected_api) == 1
            clarity = 100.0
            notes: List[str] = []
            if len(task.acceptance_criteria) < 4:
                clarity -= 20.0
                notes.append("Fewer than 4 acceptance criteria.")
            if len(task.edge_cases) < 3:
                clarity -= 15.0
                notes.append("Fewer than 3 edge cases specified.")
            if not distinct_cat:
                notes.append(f"Duplicate feature category '{task.feature_category}'.")
            if not distinct_api:
                notes.append(f"Duplicate affected API surface '{task.affected_api}'.")
            if max_sim >= 0.55:
                notes.append(f"Excessive pairwise similarity ({max_sim:.2f}).")

            div_score = round((1.0 - max_sim) * 100.0, 2)
            passed = distinct_cat and distinct_api and max_sim < 0.55 and clarity >= 75.0
            items.append(
                DiversityAssessmentItem(
                    task_id=task.task_id,
                    slug=task.slug,
                    feature_category=task.feature_category,
                    max_pairwise_similarity=max_sim,
                    distinct_api_surface=distinct_api,
                    distinct_category=distinct_cat,
                    clarity_score=clarity,
                    diversity_score=div_score,
                    passed_gate=passed,
                    notes=notes,
                )
            )

        return FiveTaskDiversityReport(
            total_tasks=len(tasks),
            unique_categories=len(set(cats)),
            unique_api_surfaces=len(set(apis)),
            max_pairwise_similarity=round(global_max_sim, 4),
            all_passed_diversity_gate=(len(tasks) == 5 and all(it.passed_gate for it in items)),
            items=items,
        )

    def _spec_mutually_exclusive_options(self, task_id: str) -> Track1TaskSpec:
        return Track1TaskSpec(
            task_id=task_id,
            slug="mutually_exclusive_options",
            title="Declarative Mutually Exclusive CLI Options on click.Option",
            feature_category="option_validation_rules",
            complexity="medium",
            problem_statement=(
                "Click currently lacks built-in declarative support for mutually exclusive options, forcing "
                "CLI authors to write boilerplate custom Option subclasses or callback checks. Extend "
                "click.Option and Command argument parsing so options can declare `mutually_exclusive_with` "
                "and automatically reject conflicting invocations with a descriptive UsageError."
            ),
            user_facing_purpose=(
                "Enable CLI developers to declare incompatible options (e.g., `--json` vs `--yaml`, "
                "`--quiet` vs `--verbose`) directly in `@click.option(...)` with automatic runtime validation "
                "and clear help-text annotation."
            ),
            behaviour_introduced=(
                "Cross-option mutual exclusivity validation triggered during Command.parse_args based on "
                "explicit parameter sources, plus metadata exposure in to_info_dict() and help output."
            ),
            affected_api="click.Option(mutually_exclusive_with=...) / Command.parse_args",
            functional_requirements=[
                "Add optional `mutually_exclusive_with: Sequence[str] | None = None` parameter to `click.Option.__init__`, stored as a tuple of normalized option parameter names (converting leading dashes and hyphens to underscores, e.g., `'--yaml-output'` or `'yaml_output'` -> `'yaml_output'`).",
                "During `Command.parse_args`, after all parameters are processed (and when not in `ctx.resilient_parsing`), detect conflicts where an option and any option listed in its `mutually_exclusive_with` were BOTH explicitly provided by the user via `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`.",
                "Symmetric enforcement: if Option A declares `mutually_exclusive_with=['b']`, passing both `--a` and `--b` MUST raise `click.UsageError` regardless of argument order and even if Option B did not declare Option A.",
                "The raised `click.UsageError` message must clearly state that the two options are mutually exclusive and include the primary option flags (e.g., `'Illegal usage: --json is mutually exclusive with --yaml.'`).",
                "Include `mutually_exclusive_with` in `Option.to_info_dict()` and display a concise conflict hint (e.g., `[mutually exclusive with: --yaml]`) in `Option.get_help_extra()` / help text when configured.",
            ],
            expected_behaviour=[
                "Passing only one of two mutually exclusive options succeeds normally.",
                "Passing neither option (falling back to defaults or default_map) succeeds normally and does NOT trigger a conflict.",
                "Providing one option via CLI and a conflicting option via environment variable raises `click.UsageError` (exit code 2).",
                "Providing an option with an explicit default value alongside a mutually exclusive CLI option succeeds when the defaulted option was NOT passed on the CLI or env.",
            ],
            public_interfaces=[
                "click.Option(..., mutually_exclusive_with: Sequence[str] | None = None)",
                "@click.option(..., mutually_exclusive_with=...)",
                "Option.mutually_exclusive_with -> tuple[str, ...]",
                "Option.to_info_dict() -> includes 'mutually_exclusive_with'",
            ],
            acceptance_criteria=[
                "Option accepts `mutually_exclusive_with` as a sequence of parameter names or CLI flag strings and normalizes them into a tuple.",
                "Supplying both conflicting options on the command line raises `click.UsageError` (exit code 2) in either argument order.",
                "Conflict enforcement is symmetric even when declared on only one of the two options.",
                "Options populated solely from `ParameterSource.DEFAULT` or `ParameterSource.DEFAULT_MAP` do not falsely trigger mutual-exclusivity errors.",
                "Supplying one option via `envvar` and a conflicting option on the command line raises `click.UsageError`.",
                "All existing Click option and command regression tests continue to pass.",
            ],
            edge_cases=[
                "Boolean flag with `default=False` vs conflicting flag passed on CLI must NOT conflict because the default flag has source DEFAULT.",
                "Option referencing itself in `mutually_exclusive_with` must be ignored rather than conflicting with itself.",
                "Option referencing an unknown/non-existent parameter name must not crash when no conflict occurs.",
                "Resilient parsing (shell completion mode) must not abort on mutual exclusivity errors.",
            ],
            constraints=[
                "Keep all existing Option parameters and defaults unchanged.",
                "Do not add external dependencies.",
            ],
            compatibility_expectations=[
                "Options without `mutually_exclusive_with` behave identically to baseline Click 8.5.1.",
                "Existing `Option.to_info_dict()` keys remain intact.",
            ],
            target_files=["src/click/core.py"],
            upstream_check_symbols=["mutually_exclusive_with"],
            novelty_rationale="Introduces declarative cross-parameter constraint validation absent in upstream Click.",
            diversity_dimension="Cross-parameter parse-time constraint validation",
        )

    def _spec_duration_param_type(self, task_id: str) -> Track1TaskSpec:
        return Track1TaskSpec(
            task_id=task_id,
            slug="duration_param_type",
            title="Human-Readable Duration Parameter Type (click.Duration / click.DURATION)",
            feature_category="parsing_and_types",
            complexity="medium",
            problem_statement=(
                "CLI applications frequently accept timeout, TTL, retry-backoff, or retention durations such as "
                "`30s`, `5m`, `2h30m`, or `1d12h`. Click includes `DateTime`, `IntRange`, and `UUID`, but no "
                "built-in `Duration` parameter type. Implement `click.Duration` and singleton `click.DURATION`."
            ),
            user_facing_purpose=(
                "Provide a reusable, validated duration parser in Click's standard type system supporting "
                "compound units, float seconds or `datetime.timedelta` output, and configurable min/max bounds."
            ),
            behaviour_introduced=(
                "New `Duration(ParamType)` class and `DURATION` singleton exported from `click` and `click.types` "
                "that parses unit-suffixed duration strings with optional range validation."
            ),
            affected_api="click.types.Duration / click.Duration / click.DURATION",
            functional_requirements=[
                "Add `Duration(ParamType)` in `src/click/types.py` with `name = 'duration'` and constructor `Duration(min_seconds: float | None = None, max_seconds: float | None = None, as_timedelta: bool = False)`.",
                "Support case-insensitive duration units: `ms` (0.001s), `s` (1s), `m` (60s), `h` (3600s), `d` (86400s), `w` (604800s), including decimal numbers (e.g., `'1.5h'`, `'250ms'`) and compound sequences (e.g., `'1h30m15s'`, `'1d 2h'`).",
                "Support bare non-negative numeric strings (e.g., `'45'`, `'2.5'`) interpreted as seconds, and pass through `int`, `float`, or `datetime.timedelta` values cleanly.",
                "Return `float` total seconds by default, or `datetime.timedelta(seconds=total)` when `as_timedelta=True`.",
                "Validate `min_seconds` and `max_seconds` bounds (and reject invalid constructor bounds where `min_seconds > max_seconds` or negative bounds with `ValueError`), calling `self.fail(...)` (raising `BadParameter`) when parsed duration falls outside range.",
                "Reject empty/whitespace strings, negative durations, unknown units, duplicate units in one compound string (e.g., `'5s10s'`), and malformed tokens via `self.fail(...)`.",
                "Export `Duration` and default instance `DURATION = Duration()` from both `click.types` and top-level `click.__init__`, and implement `to_info_dict()`.",
            ],
            expected_behaviour=[
                "`Duration().convert('2h30m', None, None)` returns `9000.0`.",
                "`Duration(as_timedelta=True).convert('1d12h', None, None)` returns `datetime.timedelta(days=1, hours=12)`.",
                "`Duration(min_seconds=10, max_seconds=60).convert('5s', None, None)` raises `click.BadParameter`.",
                "`@click.option('--timeout', type=click.DURATION, default='30s')` converts default and CLI inputs seamlessly.",
            ],
            public_interfaces=[
                "click.Duration(min_seconds=None, max_seconds=None, as_timedelta=False)",
                "click.DURATION",
                "click.types.Duration / click.types.DURATION",
                "Duration.to_info_dict()",
            ],
            acceptance_criteria=[
                "`click.Duration` and `click.DURATION` are importable from both `click` and `click.types`.",
                "Single, decimal, compound, and bare-numeric duration strings convert to exact float seconds.",
                "`as_timedelta=True` returns an accurate `datetime.timedelta` instance.",
                "`min_seconds` and `max_seconds` bounds accept boundary values inclusively and reject out-of-range values with `BadParameter`.",
                "Negative durations, unknown units, empty strings, and duplicate units raise `BadParameter`.",
                "All existing Click type and option regression tests pass.",
            ],
            edge_cases=[
                "Zero duration `'0s'` or `'0'` returns `0.0` (unless `min_seconds > 0`).",
                "Compound strings with whitespace between segments (e.g., `'1h 30m'`) parse cleanly.",
                "Passing an already-parsed `datetime.timedelta` when `as_timedelta=False` converts to `float` seconds (and vice versa), while rejecting negative `timedelta`.",
                "Constructor raises `ValueError` if `min_seconds` and `max_seconds` are both set and `min_seconds > max_seconds`.",
            ],
            constraints=[
                "Use Python standard library only (`re`, `datetime`).",
                "Integrate cleanly with Click's `ParamType` contract (`convert`, `to_info_dict`, `name`).",
            ],
            compatibility_expectations=[
                "Does not alter behavior of any existing `ParamType` (`DateTime`, `IntRange`, `FloatRange`, etc.).",
            ],
            target_files=["src/click/types.py", "src/click/__init__.py"],
            upstream_check_symbols=["Duration", "DURATION"],
            novelty_rationale="Adds a new first-class built-in ParamType for duration parsing missing in Click.",
            diversity_dimension="New ParamType parser and range validation",
        )

    def _spec_group_command_aliases(self, task_id: str) -> Track1TaskSpec:
        return Track1TaskSpec(
            task_id=task_id,
            slug="group_command_aliases",
            title="First-Class Command Aliases on click.Group",
            feature_category="cli_routing_and_help",
            complexity="high",
            problem_statement=(
                "Multi-command CLIs frequently expose short aliases for subcommands (e.g., `checkout` -> `co`, "
                "`delete` -> `rm`, `del`). Currently Click users must subclass `Group` and override `get_command` "
                "and `format_commands` manually. Add native alias support directly to `click.Group`."
            ),
            user_facing_purpose=(
                "Allow CLI authors to attach aliases via `group.add_command(cmd, aliases=[...])` or "
                "`@group.command(aliases=[...])` / `@group.group(aliases=[...])`, with automatic routing, "
                "collision protection, and clean help formatting."
            ),
            behaviour_introduced=(
                "Group alias registry, collision validation, alias-aware command resolution, `get_command_aliases()`, "
                "and grouped alias display in `--help` output."
            ),
            affected_api="click.Group.add_command / Group.command / Group.get_command / Group.format_commands",
            functional_requirements=[
                "Extend `Group.__init__` to initialize an alias mapping (`_command_aliases: dict[str, str]` mapping alias -> canonical command name, and `_aliases_by_command: dict[str, tuple[str, ...]]`).",
                "Extend `Group.add_command(self, cmd: Command, name: str | None = None, aliases: Sequence[str] | None = None)` so aliases are validated and registered alongside the canonical command.",
                "Support passing `aliases=...` in `@group.command(aliases=...)` and `@group.group(aliases=...)` without breaking `Command.__init__`.",
                "Raise `ValueError` if an alias is empty/whitespace, duplicates the canonical command name, conflicts with an already-registered command name, or conflicts with an alias already registered for another command. Also raise `ValueError` if a newly added command's canonical name collides with an existing alias.",
                "Update `Group.get_command(ctx, cmd_name)` to resolve both canonical names and registered aliases (supporting `ctx.token_normalize_func` consistently when set), while keeping `Group.list_commands(ctx)` returning ONLY canonical command names.",
                "Add `Group.get_command_aliases(self, cmd_name: str) -> tuple[str, ...]` returning the registered aliases for a canonical command name in declaration order (empty tuple if none).",
                "Update `Group.format_commands(ctx, formatter)` so commands with aliases display as `<name> (<alias1>, <alias2>)` in `--help` without creating duplicate command rows, and include aliases in `Group.to_info_dict(ctx)`.",
            ],
            expected_behaviour=[
                "Invoking `cli co` runs the `checkout` subcommand with all its options and arguments.",
                "`cli --help` renders `checkout (co, chk)` on a single line under Commands rather than listing `co` and `chk` separately.",
                "Registering two commands with the same alias raises `ValueError` immediately at registration time.",
                "Nested subgroups attached via `@group.group(aliases=['cfg'])` work identically when invoked via their alias.",
            ],
            public_interfaces=[
                "Group.add_command(cmd, name=None, aliases=None)",
                "@group.command(..., aliases=[...])",
                "@group.group(..., aliases=[...])",
                "Group.get_command_aliases(cmd_name: str) -> tuple[str, ...]",
            ],
            acceptance_criteria=[
                "Commands registered with `aliases` via `add_command`, `@group.command`, or `@group.group` execute identically when invoked by any alias.",
                "`Group.list_commands(ctx)` returns only canonical command names (no duplicate alias entries).",
                "`Group.format_commands` displays `name (alias1, alias2)` in `--help` output for aliased commands and plain `name` for commands without aliases.",
                "Duplicate aliases, empty aliases, self-aliases, and alias-vs-command collisions raise `ValueError`.",
                "`Group.get_command_aliases(name)` returns the exact tuple of aliases for that command.",
                "All existing Click Group, chain, and command regression tests pass.",
            ],
            edge_cases=[
                "Passing duplicate entries inside the same `aliases=['co', 'co']` deduplicates cleanly preserving order.",
                "Hidden commands with aliases remain hidden in `--help` output while still invocable by alias.",
                "Chained groups (`chain=True`) can invoke multiple commands using their aliases in one invocation.",
                "Commands without aliases produce zero formatting changes in existing `--help` output.",
            ],
            constraints=[
                "Do not break `Group` subclasses that directly inspect `self.commands`.",
                "Do not pass `aliases` keyword into `Command.__init__` where it is unexpected.",
            ],
            compatibility_expectations=[
                "Groups without aliases render identical help output and `to_info_dict()` structure.",
            ],
            target_files=["src/click/core.py"],
            upstream_check_symbols=["command_aliases", "get_command_aliases"],
            novelty_rationale="Adds native subcommand alias routing, collision guards, and grouped help formatting.",
            diversity_dimension="Multi-command routing, registration collision checking, and help layout",
        )

    def _spec_context_envvar_resolution(self, task_id: str) -> Track1TaskSpec:
        return Track1TaskSpec(
            task_id=task_id,
            slug="context_envvar_resolution",
            title="Configurable Envvar Prefix Separators & Case-Insensitive Lookup on Context",
            feature_category="configuration_resolution",
            complexity="medium",
            problem_statement=(
                "Click's `auto_envvar_prefix` hardcodes `'_'` as the hierarchy separator and performs strictly "
                "case-sensitive `os.environ.get()` lookups. Enterprise deployments frequently use double-underscore "
                "separators (`MYAPP__DEPLOY__PORT`) to distinguish hierarchy levels from snake_case option names, "
                "or require case-insensitive environment variable matching across mixed CI/container platforms."
            ),
            user_facing_purpose=(
                "Allow applications to configure `envvar_prefix_separator` and `envvar_case_insensitive` via "
                "`Context` / `context_settings`, inherited automatically by subcontexts, and inspect resolved "
                "candidate envvar names via `Context.resolve_envvar_names(param)`."
            ),
            behaviour_introduced=(
                "Customizable hierarchy separator and case-insensitive environment lookup inherited across "
                "parent-child Click Contexts, plus deterministic envvar-name introspection."
            ),
            affected_api="click.Context(envvar_prefix_separator=..., envvar_case_insensitive=...) / Context.resolve_envvar_names",
            functional_requirements=[
                "Add optional `envvar_prefix_separator: str | None = None` (defaulting to `'_'` if root context, or inherited from `parent.envvar_prefix_separator`) and `envvar_case_insensitive: bool | None = None` (defaulting to `False` if root context, or inherited from `parent.envvar_case_insensitive`) to `Context.__init__`.",
                "Validate that `envvar_prefix_separator` is a non-empty string (raise `ValueError` if empty or whitespace-only).",
                "Use `self.envvar_prefix_separator` when deriving child `auto_envvar_prefix` (`f'{parent.auto_envvar_prefix}{sep}{self.info_name.upper()}'`) and when `Option` derives auto-envvar names (`f'{ctx.auto_envvar_prefix}{sep}{self.name.upper()}'`) in both `Option.resolve_envvar_value` and `Option.get_help_extra`.",
                "When `ctx.envvar_case_insensitive` is `True`, both `Parameter.resolve_envvar_value` and `Option.resolve_envvar_value` must match environment variables case-insensitively: check exact name first, and if unset/empty, search `os.environ` keys matching `name.casefold()` in sorted key order returning the first non-empty value.",
                "Add `Context.resolve_envvar_names(self, param: Parameter) -> tuple[str, ...]` returning all candidate environment variable names (explicit `param.envvar` entries followed by auto-envvar name if applicable, deduplicated in order).",
                "Include `envvar_prefix_separator` and `envvar_case_insensitive` in `Context.to_info_dict()`.",
            ],
            expected_behaviour=[
                "With `auto_envvar_prefix='APP'` and `envvar_prefix_separator='__'`, option `--max-retries` under subcommand `deploy` resolves from `APP__DEPLOY__MAX_RETRIES`.",
                "With `envvar_case_insensitive=True`, setting `app_port=8080` in `os.environ` satisfies `envvar='APP_PORT'` or `auto_envvar_prefix='APP'`.",
                "When both exact-case `APP_PORT='9000'` and lowercase `app_port='8080'` exist, exact-case `APP_PORT` takes precedence.",
                "Subcommands automatically inherit `envvar_prefix_separator` and `envvar_case_insensitive` from their parent `Context` unless explicitly overridden.",
            ],
            public_interfaces=[
                "click.Context(..., envvar_prefix_separator=None, envvar_case_insensitive=None)",
                "Context.resolve_envvar_names(param: Parameter) -> tuple[str, ...]",
                "Context.to_info_dict()",
            ],
            acceptance_criteria=[
                "Custom `envvar_prefix_separator` (e.g., `'__'`) joins parent prefix, subcommand name, and option name consistently across nested Groups and help text (`show_envvar=True`).",
                "Empty or whitespace `envvar_prefix_separator` raises `ValueError`.",
                "`envvar_case_insensitive=True` resolves lowercase/mixed-case environment variables while prioritizing exact-case matches when present.",
                "When `envvar_case_insensitive=False` (default), case-sensitive lookup behavior is preserved.",
                "`Context.resolve_envvar_names(param)` returns accurate ordered candidate envvar names for both explicit and auto-envvar options.",
                "All existing Click envvar, context, and option regression tests pass.",
            ],
            edge_cases=[
                "Empty-string environment variable value (`APP_PORT=''`) is treated as unset, continuing fallback search just like standard Click.",
                "Subcommand explicitly overriding `envvar_case_insensitive=False` overrides a parent `True` setting.",
                "Parameter with `allow_from_autoenv=False` does not include the auto-envvar name in `resolve_envvar_names`.",
                "Explicit list of multiple envvars (`envvar=['PRIMARY', 'FALLBACK']`) respects priority order under case-insensitive matching.",
            ],
            constraints=[
                "Preserve existing default separator `'_'` and case-sensitive behavior when new parameters are omitted.",
                "No external dependencies.",
            ],
            compatibility_expectations=[
                "Zero regressions across all existing `test_options.py` and `test_context.py` tests.",
            ],
            target_files=["src/click/core.py"],
            upstream_check_symbols=["envvar_prefix_separator", "envvar_case_insensitive", "resolve_envvar_names"],
            novelty_rationale="Extends Click Context configuration resolution with custom hierarchy separators and case-insensitive lookup.",
            diversity_dimension="Hierarchical environment variable resolution and Context inheritance",
        )

    def _spec_command_json_schema_export(self, task_id: str) -> Track1TaskSpec:
        return Track1TaskSpec(
            task_id=task_id,
            slug="command_json_schema_export",
            title="Structured JSON CLI Schema Introspection (to_schema & --help-json)",
            feature_category="serialization_and_introspection",
            complexity="high",
            problem_statement=(
                "Developer platforms, AI tool-calling frameworks, and documentation generators need a clean, "
                "machine-readable JSON schema of a Click CLI tree. Click's `to_info_dict()` contains non-JSON-safe "
                "Python objects (callables, Sentinels, ParamType internals) and no CLI flag to emit JSON help. "
                "Add `Command.to_schema()` / `Group.to_schema()` and opt-in `help_json_option=True` (`--help-json`)."
            ),
            user_facing_purpose=(
                "Enable CLI tools and agent platforms to export a deterministic, JSON-serializable specification "
                "of commands, options, arguments, types, defaults, and nested subcommands programmatically or via `--help-json`."
            ),
            behaviour_introduced=(
                "Recursive JSON-safe CLI schema serialization via `to_schema()` plus an opt-in eager `--help-json` "
                "option that prints formatted JSON schema and exits cleanly with code 0."
            ),
            affected_api="click.Command.to_schema / Group.to_schema / Command(help_json_option=True)",
            functional_requirements=[
                "Add optional `help_json_option: bool = False` parameter to `Command.__init__` (inherited by `Group`).",
                "Implement `Command.to_schema(self, ctx: Context | None = None, *, include_hidden: bool = False) -> dict[str, Any]` returning a strictly `json.dumps()`-serializable dictionary with keys: `name`, `kind` (`'command'` or `'group'`), `help`, `short_help`, `deprecated`, `hidden`, and `params`.",
                "Each entry in `params` must include: `name`, `param_type` (`'option'` or `'argument'`), `opts`, `secondary_opts`, `type_name` (from `param.type.name`), `required`, `multiple`, `is_flag`, `default` (JSON-safe: primitives/lists/dicts/None, falling back to `str(...)` for non-JSON objects, converting `UNSET`/callables safely), `envvar`, `help`, and `choices` (list of strings when `param.type` is `click.Choice`, else `None`). Exclude hidden parameters unless `include_hidden=True`, and exclude internal default help/help-json options.",
                "Override `Group.to_schema(self, ctx: Context | None = None, *, include_hidden: bool = False)` setting `kind='group'` and adding `chain: bool` and `subcommands: dict[str, dict[str, Any]]` (recursively serialized in sorted command order, skipping hidden subcommands unless `include_hidden=True`).",
                "When `help_json_option=True`, register an eager `--help-json` option on the command (unless a user parameter already declares `--help-json`) whose callback prints `json.dumps(cmd.to_schema(ctx), indent=2, sort_keys=True)` via `click.echo` and calls `ctx.exit(0)`.",
            ],
            expected_behaviour=[
                "`json.dumps(cmd.to_schema())` always succeeds even when parameters have callable defaults, `UNSET` defaults, `Path`, `IntRange`, or `Choice` types.",
                "Running `cli --help-json` on a command with `help_json_option=True` outputs valid JSON matching `cmd.to_schema()` and exits with status 0 without running the command body.",
                "Nested `Group` hierarchies serialize recursively into `subcommands`.",
                "Commands with `help_json_option=False` (default) do NOT add `--help-json` to `--help` or `get_params()`.",
            ],
            public_interfaces=[
                "Command(..., help_json_option: bool = False)",
                "Command.to_schema(ctx=None, *, include_hidden=False) -> dict[str, Any]",
                "Group.to_schema(ctx=None, *, include_hidden=False) -> dict[str, Any]",
                "--help-json CLI flag when help_json_option=True",
            ],
            acceptance_criteria=[
                "`Command.to_schema()` works both with an explicit `Context` and with `ctx=None`.",
                "Output of `to_schema()` is 100% JSON-serializable via `json.dumps()` even with callable defaults, `Choice`, `IntRange`, and custom objects.",
                "`Group.to_schema()` recursively includes subcommands and respects `include_hidden` for both params and subcommands.",
                "`help_json_option=True` adds an eager `--help-json` flag that outputs valid JSON and exits with code 0 without invoking the command callback.",
                "If a command already defines its own `--help-json` option, the built-in one is skipped cleanly without duplicate-option warnings or collisions.",
                "All existing Click command, help, and formatting regression tests pass.",
            ],
            edge_cases=[
                "Hidden options and hidden subcommands are omitted by default (`include_hidden=False`) and included when `include_hidden=True`.",
                "Callable default (e.g., `default=lambda: 42`) does not crash JSON serialization.",
                "Command with `required=True` arguments still succeeds when invoked with `--help-json` because `--help-json` is eager.",
                "Command with `help_json_option=False` rejects `--help-json` as an unknown option (preserving baseline behavior).",
            ],
            constraints=[
                "Use Python stdlib `json` only.",
                "Preserve `Command.to_info_dict()` unchanged.",
            ],
            compatibility_expectations=[
                "Default `help_json_option=False` ensures zero impact on existing CLIs or existing `--help` text.",
            ],
            target_files=["src/click/core.py"],
            upstream_check_symbols=["to_schema", "help_json_option"],
            novelty_rationale="Provides JSON-safe recursive CLI schema export and eager --help-json introspection.",
            diversity_dimension="Recursive CLI schema serialization and eager introspection flag",
        )
