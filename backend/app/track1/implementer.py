"""Agent 4: Track 1 Reference Implementation Agent — produces clean, minimal patches against exact base_commit."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel

from app.core.errors import AgentExecutionError
from app.core.security import build_sanitized_subprocess_env
from app.llm.provider import BaseLLMProvider, LocalDevProvider
from app.services.git_service import safe_rmtree
from app.track1.harbor_packager import Track1TaskSpec


class Track1ReferencePatch(BaseModel):
    task_id: str
    slug: str
    base_commit: str
    patch_diff: str
    modified_files: List[str]
    explanation: str
    patch_verified_clean_apply: bool
    generation_mode: str


class Track1ReferenceImplementer:
    """Implements each Track 1 feature inside an isolated copy of the clean baseline checkout,
    producing a verified unified Git diff patch without ever modifying the baseline repository.
    """

    def __init__(self, llm_provider: Optional[BaseLLMProvider] = None) -> None:
        self.llm_provider = llm_provider or LocalDevProvider()

    def _run_git(self, args: List[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        env = build_sanitized_subprocess_env()
        env["GIT_TERMINAL_PROMPT"] = "0"
        return subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    def _make_isolated_worktree(self, baseline_checkout: Path) -> Path:
        work_dir = Path(tempfile.mkdtemp(prefix="track1_impl_"))
        shutil.copytree(
            baseline_checkout,
            work_dir,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
        )
        self._run_git(["config", "core.autocrlf", "false"], cwd=work_dir)
        return work_dir

    def _replace_once(self, text: str, old: str, new: str, label: str) -> str:
        if old not in text:
            raise AgentExecutionError(
                message=f"Expected anchor not found in baseline source for '{label}'.",
                error_category="PATCH_ANCHOR_MISSING",
            )
        return text.replace(old, new, 1)

    def implement(
        self,
        *,
        spec: Track1TaskSpec,
        baseline_checkout: Path,
        base_commit: str,
    ) -> Track1ReferencePatch:
        work_dir = self._make_isolated_worktree(baseline_checkout)
        try:
            if not self.llm_provider.is_local_dev and spec.slug not in {
                "mutually_exclusive_options",
                "duration_param_type",
                "group_command_aliases",
                "context_envvar_resolution",
                "command_json_schema_export",
            }:
                explanation = self._apply_llm_implementation(spec, work_dir)
                gen_mode = self.llm_provider.provider_name
            else:
                explanation = self._apply_click_feature(spec.slug, work_dir)
                gen_mode = "local_dev" if self.llm_provider.is_local_dev else self.llm_provider.provider_name

            self._run_git(["add", "-N", "."], cwd=work_dir)
            diff_proc = self._run_git(["diff", "--no-color"], cwd=work_dir)
            status_proc = self._run_git(["status", "--porcelain"], cwd=work_dir)
            patch_diff = diff_proc.stdout.replace("\r\n", "\n")
            if not patch_diff.strip():
                raise AgentExecutionError(f"Empty patch generated for {spec.task_id}.", error_category="EMPTY_PATCH")

            modified = sorted(
                {
                    ln[3:].strip().strip('"').replace("\\", "/")
                    for ln in status_proc.stdout.splitlines()
                    if len(ln) >= 4
                }
            )
        finally:
            safe_rmtree(work_dir)

        # Verify patch applies cleanly to a fresh untouched copy of base_commit
        verify_dir = self._make_isolated_worktree(baseline_checkout)
        try:
            patch_file = verify_dir / ".verify.patch"
            patch_file.write_bytes((patch_diff if patch_diff.endswith("\n") else patch_diff + "\n").encode("utf-8"))
            chk = self._run_git(["apply", "--check", "--whitespace=nowarn", str(patch_file)], cwd=verify_dir)
            clean_apply = chk.returncode == 0
            if not clean_apply:
                raise AgentExecutionError(
                    f"Generated patch for {spec.task_id} failed git apply --check: {chk.stderr.strip()}",
                    error_category="PATCH_APPLY_FAILED",
                )
        finally:
            safe_rmtree(verify_dir)

        return Track1ReferencePatch(
            task_id=spec.task_id,
            slug=spec.slug,
            base_commit=base_commit,
            patch_diff=patch_diff,
            modified_files=modified,
            explanation=explanation,
            patch_verified_clean_apply=clean_apply,
            generation_mode=gen_mode,
        )

    def _apply_llm_implementation(self, spec: Track1TaskSpec, work_dir: Path) -> str:
        ctx_files: Dict[str, str] = {}
        for rel in spec.target_files:
            p = work_dir / rel
            if p.exists():
                ctx_files[rel] = p.read_text(encoding="utf-8", errors="replace")
        raw = self.llm_provider.complete_json(
            system_prompt=(
                "You are Agent 4 (Reference Implementation Agent). Implement the exact Track 1 feature "
                "against the baseline files with minimal changes and 100% backward compatibility. Return JSON."
            ),
            user_prompt=(
                f"Specification:\n{spec.model_dump_json(indent=2)}\n\n"
                f"Files:\n{json.dumps(ctx_files)}\n\n"
                'Return {"files": {"path": "full_content"}, "explanation": "..."}'
            ),
            temperature=0.1,
        )
        for rel, content in raw.get("files", {}).items():
            target = work_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(str(content).replace("\r\n", "\n").encode("utf-8"))
        return str(raw.get("explanation", "LLM-generated reference implementation."))

    def _apply_click_feature(self, slug: str, work_dir: Path) -> str:
        if slug == "mutually_exclusive_options":
            return self._impl_click_mutually_exclusive(work_dir)
        if slug == "duration_param_type":
            return self._impl_click_duration(work_dir)
        if slug == "group_command_aliases":
            return self._impl_click_group_aliases(work_dir)
        if slug == "context_envvar_resolution":
            return self._impl_click_envvar_resolution(work_dir)
        if slug == "command_json_schema_export":
            return self._impl_click_json_schema(work_dir)
        raise AgentExecutionError(f"Unknown Click feature slug '{slug}'.")

    # --- Task 001: Mutually Exclusive Options ---
    def _impl_click_mutually_exclusive(self, work_dir: Path) -> str:
        core_path = work_dir / "src/click/core.py"
        src = core_path.read_text(encoding="utf-8")

        # 1. Accept mutually_exclusive_with on Option.__init__
        src = self._replace_once(
            src,
            "        show_envvar: bool = False,\n        deprecated: bool | str = False,\n        **attrs: t.Any,\n    ) -> None:",
            "        show_envvar: bool = False,\n        deprecated: bool | str = False,\n        mutually_exclusive_with: cabc.Sequence[str] | None = None,\n        **attrs: t.Any,\n    ) -> None:",
            "option_init_sig",
        )
        src = self._replace_once(
            src,
            "        self.show_choices = show_choices\n        self.show_envvar = show_envvar",
            (
                "        self.show_choices = show_choices\n"
                "        self.show_envvar = show_envvar\n"
                "        normalized_excl: list[str] = []\n"
                "        if mutually_exclusive_with:\n"
                "            for raw_name in mutually_exclusive_with:\n"
                "                norm = str(raw_name).lstrip('-').replace('-', '_').strip()\n"
                "                if norm and norm != self.name and norm not in normalized_excl:\n"
                "                    normalized_excl.append(norm)\n"
                "        self.mutually_exclusive_with: tuple[str, ...] = tuple(normalized_excl)"
            ),
            "option_init_body",
        )

        # 2. Expose in Option.to_info_dict() only when configured (preserves upstream test_info_dict exact match)
        src = self._replace_once(
            src,
            "            count=self.count,\n            hidden=self.hidden,\n        )\n        return info_dict",
            (
                "            count=self.count,\n"
                "            hidden=self.hidden,\n"
                "        )\n"
                "        if self.mutually_exclusive_with:\n"
                '            info_dict["mutually_exclusive_with"] = self.mutually_exclusive_with\n'
                "        return info_dict"
            ),
            "option_to_info_dict",
        )

        # 3. Render & expose conflict hint in Option.get_help_record() and Option.get_help_extra()
        src = self._replace_once(
            src,
            '        if "required" in extra:\n            extra_items.append(_(extra["required"]))',
            (
                '        if "required" in extra:\n'
                '            extra_items.append(_(extra["required"]))\n'
                '        if "mutually_exclusive" in extra:\n'
                '            extra_items.append(extra["mutually_exclusive"])'
            ),
            "option_get_help_record",
        )
        src = self._replace_once(
            src,
            '        if self.required:\n            extra["required"] = "required"\n\n        return extra',
            (
                '        if self.required:\n'
                '            extra["required"] = "required"\n\n'
                '        if self.mutually_exclusive_with:\n'
                '            param_map = {p.name: p for p in ctx.command.get_params(ctx) if p.name}\n'
                '            labels = [\n'
                '                (param_map[n].opts[0] if n in param_map and param_map[n].opts else f"--{n.replace(\'_\', \'-\')}")\n'
                '                for n in self.mutually_exclusive_with\n'
                '            ]\n'
                '            extra["mutually_exclusive"] = _("mutually exclusive with: {names}").format(\n'
                '                names=", ".join(labels)\n'
                '            )\n\n'
                '        return extra'
            ),
            "option_get_help_extra",
        )

        # 4. Enforce symmetric conflict validation in Command.parse_args()
        src = self._replace_once(
            src,
            "        for name, value in ctx.params.items():\n            if value is UNSET:\n                ctx.params[name] = None",
            (
                "        for name, value in ctx.params.items():\n"
                "            if value is UNSET:\n"
                "                ctx.params[name] = None\n\n"
                "        if not ctx.resilient_parsing:\n"
                "            self._validate_mutually_exclusive_options(ctx)"
            ),
            "command_parse_args_hook",
        )

        helper_method = (
            "    def _validate_mutually_exclusive_options(self, ctx: Context) -> None:\n"
            "        explicit_sources = {ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT}\n"
            "        params_by_name: dict[str, Option] = {\n"
            "            p.name: p\n"
            "            for p in self.get_params(ctx)\n"
            "            if isinstance(p, Option) and p.name is not None\n"
            "        }\n"
            "        alias_to_name: dict[str, str] = {}\n"
            "        for pname, popt in params_by_name.items():\n"
            "            alias_to_name[pname] = pname\n"
            "            for flag in (*popt.opts, *popt.secondary_opts):\n"
            "                norm_flag = flag.lstrip('-').replace('-', '_').strip()\n"
            "                if norm_flag:\n"
            "                    alias_to_name[norm_flag] = pname\n"
            "        provided = {\n"
            "            name\n"
            "            for name in params_by_name\n"
            "            if ctx.get_parameter_source(name) in explicit_sources\n"
            "        }\n"
            "        for name, opt in params_by_name.items():\n"
            "            if name not in provided or not opt.mutually_exclusive_with:\n"
            "                continue\n"
            "            for raw_conflict in opt.mutually_exclusive_with:\n"
            "                conflict_name = alias_to_name.get(raw_conflict, raw_conflict)\n"
            "                if conflict_name != name and conflict_name in provided and conflict_name in params_by_name:\n"
            "                    conflict_opt = params_by_name[conflict_name]\n"
            "                    opt_label = opt.opts[0] if opt.opts else name\n"
            "                    conflict_label = conflict_opt.opts[0] if conflict_opt.opts else conflict_name\n"
            "                    raise UsageError(\n"
            "                        _(\n"
            '                            "Illegal usage: {opt} is mutually exclusive with {other}."\n'
            "                        ).format(opt=opt_label, other=conflict_label),\n"
            "                        ctx,\n"
            "                    )\n\n"
            "    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:"
        )
        src = self._replace_once(
            src,
            "    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:",
            helper_method,
            "command_add_mutex_helper",
        )

        # Also add OptionHelpExtra key in types.py so type checkers stay clean
        types_path = work_dir / "src/click/types.py"
        tsrc = types_path.read_text(encoding="utf-8")
        tsrc = self._replace_once(
            tsrc,
            "    required: str\n",
            "    required: str\n    mutually_exclusive: str\n",
            "types_option_help_extra",
        )

        core_path.write_bytes(src.replace("\r\n", "\n").encode("utf-8"))
        types_path.write_bytes(tsrc.replace("\r\n", "\n").encode("utf-8"))
        return (
            "Added mutually_exclusive_with on Option, exposed metadata in to_info_dict() and get_help_extra(), "
            "and enforced symmetric COMMANDLINE/ENVIRONMENT conflict checks in Command.parse_args()."
        )

    # --- Task 002: Duration ParamType ---
    def _impl_click_duration(self, work_dir: Path) -> str:
        types_path = work_dir / "src/click/types.py"
        tsrc = types_path.read_text(encoding="utf-8")

        if "import re\n" not in tsrc:
            tsrc = self._replace_once(tsrc, "import os\n", "import os\nimport re\n", "types_import_re")
        if "from datetime import datetime\n" in tsrc:
            tsrc = self._replace_once(
                tsrc,
                "from datetime import datetime\n",
                "from datetime import datetime, timedelta\n",
                "types_import_timedelta",
            )

        duration_cls = '''

class Duration(ParamType):
    """Parse human-readable duration strings into float seconds or ``datetime.timedelta``.

    Supported units (case-insensitive): ``ms``, ``s``, ``m``, ``h``, ``d``, ``w``.
    Supports decimals (``"1.5h"``), compound values (``"2h30m15s"``), and bare numeric
    seconds (``"45"``).
    """

    name = "duration"

    _UNIT_SECONDS: t.ClassVar[dict[str, float]] = {
        "ms": 0.001,
        "s": 1.0,
        "m": 60.0,
        "h": 3600.0,
        "d": 86400.0,
        "w": 604800.0,
    }
    _TOKEN_RE: t.ClassVar[re.Pattern[str]] = re.compile(
        r"(?P<value>(?:\\d+\\.\\d+|\\d+|\\.\\d+))\\s*(?P<unit>ms|[smhdw])",
        re.IGNORECASE,
    )

    def __init__(
        self,
        min_seconds: float | None = None,
        max_seconds: float | None = None,
        as_timedelta: bool = False,
    ) -> None:
        if min_seconds is not None and min_seconds < 0:
            raise ValueError("min_seconds must be non-negative.")
        if max_seconds is not None and max_seconds < 0:
            raise ValueError("max_seconds must be non-negative.")
        if (
            min_seconds is not None
            and max_seconds is not None
            and min_seconds > max_seconds
        ):
            raise ValueError("min_seconds cannot be greater than max_seconds.")
        self.min_seconds = float(min_seconds) if min_seconds is not None else None
        self.max_seconds = float(max_seconds) if max_seconds is not None else None
        self.as_timedelta = as_timedelta

    def to_info_dict(self) -> dict[str, t.Any]:
        info_dict = super().to_info_dict()
        info_dict.update(
            min_seconds=self.min_seconds,
            max_seconds=self.max_seconds,
            as_timedelta=self.as_timedelta,
        )
        return info_dict

    def _parse_seconds(
        self,
        value: t.Any,
        param: Parameter | None,
        ctx: Context | None,
    ) -> float:
        if isinstance(value, bool):
            self.fail(
                _("{value!r} is not a valid duration.").format(value=value),
                param,
                ctx,
            )
        if isinstance(value, timedelta):
            total = value.total_seconds()
            if total < 0:
                self.fail(
                    _("Duration {value!r} cannot be negative.").format(value=value),
                    param,
                    ctx,
                )
            return float(total)
        if isinstance(value, (int, float)):
            if value < 0:
                self.fail(
                    _("Duration {value!r} cannot be negative.").format(value=value),
                    param,
                    ctx,
                )
            return float(value)

        if not isinstance(value, str):
            self.fail(
                _("{value!r} is not a valid duration.").format(value=value),
                param,
                ctx,
            )

        raw = value.strip()
        if not raw:
            self.fail(
                _("{value!r} is not a valid duration.").format(value=value),
                param,
                ctx,
            )
        if raw.startswith("-"):
            self.fail(
                _("Duration {value!r} cannot be negative.").format(value=value),
                param,
                ctx,
            )

        # Bare numeric string interpreted as seconds
        try:
            bare = float(raw)
        except ValueError:
            bare = None
        if bare is not None:
            if bare < 0:
                self.fail(
                    _("Duration {value!r} cannot be negative.").format(value=value),
                    param,
                    ctx,
                )
            return float(bare)

        pos = 0
        total = 0.0
        seen_units: set[str] = set()
        for match in self._TOKEN_RE.finditer(raw):
            gap = raw[pos : match.start()]
            if gap.strip():
                self.fail(
                    _("{value!r} is not a valid duration.").format(value=value),
                    param,
                    ctx,
                )
            unit = match.group("unit").lower()
            if unit in seen_units:
                self.fail(
                    _("Duplicate unit {unit!r} in duration {value!r}.").format(
                        unit=unit, value=value
                    ),
                    param,
                    ctx,
                )
            seen_units.add(unit)
            num = float(match.group("value"))
            total += num * self._UNIT_SECONDS[unit]
            pos = match.end()

        if not seen_units or raw[pos:].strip():
            self.fail(
                _("{value!r} is not a valid duration.").format(value=value),
                param,
                ctx,
            )
        return round(total, 6)

    def convert(
        self,
        value: t.Any,
        param: Parameter | None,
        ctx: Context | None,
    ) -> float | timedelta:
        total = self._parse_seconds(value, param, ctx)
        if self.min_seconds is not None and total < self.min_seconds:
            self.fail(
                _("Duration {value!r} ({total}s) is less than minimum {min_s}s.").format(
                    value=value, total=total, min_s=self.min_seconds
                ),
                param,
                ctx,
            )
        if self.max_seconds is not None and total > self.max_seconds:
            self.fail(
                _("Duration {value!r} ({total}s) exceeds maximum {max_s}s.").format(
                    value=value, total=total, max_s=self.max_seconds
                ),
                param,
                ctx,
            )
        if self.as_timedelta:
            return timedelta(seconds=total)
        return total

    def __repr__(self) -> str:
        return "DURATION"
'''

        tsrc = self._replace_once(
            tsrc,
            "#: A UUID parameter.\nUUID: t.Final[UUIDParameterType] = UUIDParameterType()\n",
            (
                "#: A UUID parameter.\n"
                "UUID: t.Final[UUIDParameterType] = UUIDParameterType()\n"
                + duration_cls
                + "\n#: A human-readable duration parameter.\n"
                "DURATION: t.Final[Duration] = Duration()\n"
            ),
            "types_add_duration",
        )
        types_path.write_bytes(tsrc.replace("\r\n", "\n").encode("utf-8"))

        init_path = work_dir / "src/click/__init__.py"
        isrc = init_path.read_text(encoding="utf-8")
        isrc = self._replace_once(
            isrc,
            "from .types import DateTime as DateTime\n",
            "from .types import DateTime as DateTime\nfrom .types import Duration as Duration\nfrom .types import DURATION as DURATION\n",
            "init_export_duration",
        )
        init_path.write_bytes(isrc.replace("\r\n", "\n").encode("utf-8"))
        return "Implemented Duration(ParamType) and DURATION singleton in click.types and exported both from click.__init__."

    # --- Task 003: Group Command Aliases ---
    def _impl_click_group_aliases(self, work_dir: Path) -> str:
        core_path = work_dir / "src/click/core.py"
        src = core_path.read_text(encoding="utf-8")

        # 1. Initialize alias registries on Group.__init__
        src = self._replace_once(
            src,
            "        #: The registered subcommands by their exported names.\n        self.commands = commands",
            (
                "        #: The registered subcommands by their exported names.\n"
                "        self.commands = commands\n"
                "        self._command_aliases: dict[str, str] = {}\n"
                "        self._aliases_by_command: dict[str, tuple[str, ...]] = {}"
            ),
            "group_init_aliases",
        )

        # 2. Include aliases in Group.to_info_dict()
        src = self._replace_once(
            src,
            "        info_dict.update(commands=commands, chain=self.chain)\n        return info_dict",
            (
                "        if self._aliases_by_command:\n"
                "            info_dict.update(\n"
                "                commands=commands,\n"
                "                chain=self.chain,\n"
                "                command_aliases={k: list(v) for k, v in self._aliases_by_command.items()},\n"
                "            )\n"
                "        else:\n"
                "            info_dict.update(commands=commands, chain=self.chain)\n"
                "        return info_dict"
            ),
            "group_to_info_dict_aliases",
        )

        # 3. Extend Group.add_command with aliases + collision guards + get_command_aliases()
        src = self._replace_once(
            src,
            (
                "    def add_command(self, cmd: Command, name: str | None = None) -> None:\n"
                '        """Registers another :class:`Command` with this group.  If the name\n'
                '        is not provided, the name of the command is used.\n'
                '        """\n'
                "        name = name or cmd.name\n"
                "        if name is None:\n"
                '            raise TypeError("Command has no name.")\n'
                "        _check_nested_chain(self, name, cmd, register=True)\n"
                "        self.commands[name] = cmd"
            ),
            (
                "    def add_command(\n"
                "        self,\n"
                "        cmd: Command,\n"
                "        name: str | None = None,\n"
                "        aliases: cabc.Sequence[str] | None = None,\n"
                "    ) -> None:\n"
                '        """Registers another :class:`Command` with this group, optionally with\n'
                '        one or more command aliases. If the name is not provided, the name of\n'
                '        the command is used.\n'
                '        """\n'
                "        name = name or cmd.name\n"
                "        if name is None:\n"
                '            raise TypeError("Command has no name.")\n'
                "        if name in self._command_aliases and self._command_aliases[name] != name:\n"
                "            raise ValueError(\n"
                '                f"Command name {name!r} conflicts with existing alias for "\n'
                '                f"command {self._command_aliases[name]!r}."\n'
                "            )\n"
                "        cleaned_aliases: list[str] = []\n"
                "        if aliases is not None:\n"
                "            for raw_alias in aliases:\n"
                "                alias = str(raw_alias).strip()\n"
                "                if not alias:\n"
                '                    raise ValueError("Command alias must be a non-empty string.")\n'
                "                if alias == name:\n"
                "                    raise ValueError(\n"
                '                        f"Alias {alias!r} cannot be identical to command name {name!r}."\n'
                "                    )\n"
                "                if alias in self.commands:\n"
                "                    raise ValueError(\n"
                '                        f"Alias {alias!r} conflicts with existing command {alias!r}."\n'
                "                    )\n"
                "                if alias in self._command_aliases and self._command_aliases[alias] != name:\n"
                "                    raise ValueError(\n"
                '                        f"Alias {alias!r} is already registered for command "\n'
                '                        f"{self._command_aliases[alias]!r}."\n'
                "                    )\n"
                "                if alias not in cleaned_aliases:\n"
                "                    cleaned_aliases.append(alias)\n"
                "        _check_nested_chain(self, name, cmd, register=True)\n"
                "        self.commands[name] = cmd\n"
                "        # Clear prior aliases if replacing same command name\n"
                "        old_aliases = self._aliases_by_command.pop(name, ())\n"
                "        for old in old_aliases:\n"
                "            self._command_aliases.pop(old, None)\n"
                "        if cleaned_aliases:\n"
                "            self._aliases_by_command[name] = tuple(cleaned_aliases)\n"
                "            for alias in cleaned_aliases:\n"
                "                self._command_aliases[alias] = name\n\n"
                "    def get_command_aliases(self, cmd_name: str) -> tuple[str, ...]:\n"
                '        """Return registered aliases for a canonical command name."""\n'
                "        return self._aliases_by_command.get(cmd_name, ())"
            ),
            "group_add_command",
        )

        # 4. Pop aliases in Group.command() and Group.group() decorators
        src = self._replace_once(
            src,
            (
                "        if self.command_class and kwargs.get(\"cls\") is None:\n"
                "            kwargs[\"cls\"] = self.command_class\n\n"
                "        def decorator(f: t.Callable[..., t.Any]) -> Command:\n"
                "            cmd: Command = command(*args, **kwargs)(f)\n"
                "            self.add_command(cmd)\n"
                "            return cmd"
            ),
            (
                "        aliases = kwargs.pop(\"aliases\", None)\n"
                "        if self.command_class and kwargs.get(\"cls\") is None:\n"
                "            kwargs[\"cls\"] = self.command_class\n\n"
                "        def decorator(f: t.Callable[..., t.Any]) -> Command:\n"
                "            cmd: Command = command(*args, **kwargs)(f)\n"
                "            self.add_command(cmd, aliases=aliases)\n"
                "            return cmd"
            ),
            "group_command_decorator_aliases",
        )
        src = self._replace_once(
            src,
            (
                "        def decorator(f: t.Callable[..., t.Any]) -> Group:\n"
                "            cmd: Group = group(*args, **kwargs)(f)\n"
                "            self.add_command(cmd)\n"
                "            return cmd"
            ),
            (
                "        aliases = kwargs.pop(\"aliases\", None)\n\n"
                "        def decorator(f: t.Callable[..., t.Any]) -> Group:\n"
                "            cmd: Group = group(*args, **kwargs)(f)\n"
                "            self.add_command(cmd, aliases=aliases)\n"
                "            return cmd"
            ),
            "group_group_decorator_aliases",
        )

        # 5. Alias resolution in Group.get_command()
        src = self._replace_once(
            src,
            (
                "    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:\n"
                '        """Given a context and a command name, this returns a :class:`Command`\n'
                '        object if it exists or returns ``None``.\n'
                '        """\n'
                "        return self.commands.get(cmd_name)"
            ),
            (
                "    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:\n"
                '        """Given a context and a command name or registered alias, this returns\n'
                '        a :class:`Command` object if it exists or returns ``None``.\n'
                '        """\n'
                "        cmd = self.commands.get(cmd_name)\n"
                "        if cmd is not None:\n"
                "            return cmd\n"
                "        canonical = self._command_aliases.get(cmd_name)\n"
                "        if canonical is None and ctx.token_normalize_func is not None:\n"
                "            norm_target = ctx.token_normalize_func(cmd_name)\n"
                "            for alias, target in self._command_aliases.items():\n"
                "                if ctx.token_normalize_func(alias) == norm_target:\n"
                "                    canonical = target\n"
                "                    break\n"
                "        if canonical is not None:\n"
                "            return self.commands.get(canonical)\n"
                "        return None"
            ),
            "group_get_command_aliases",
        )

        # 6. Render aliases cleanly in Group.format_commands()
        src = self._replace_once(
            src,
            (
                "        if len(commands):\n"
                "            limit = formatter.width - 6 - max(len(cmd[0]) for cmd in commands)\n\n"
                "            rows = []\n"
                "            for subcommand, cmd in commands:\n"
                "                help = cmd.get_short_help_str(limit)\n"
                "                rows.append((subcommand, help))"
            ),
            (
                "        if len(commands):\n"
                "            display_commands = []\n"
                "            for subcommand, cmd in commands:\n"
                "                aliases = self.get_command_aliases(subcommand)\n"
                "                label = f\"{subcommand} ({', '.join(aliases)})\" if aliases else subcommand\n"
                "                display_commands.append((label, cmd))\n"
                "            limit = formatter.width - 6 - max(len(item[0]) for item in display_commands)\n\n"
                "            rows = []\n"
                "            for label, cmd in display_commands:\n"
                "                help = cmd.get_short_help_str(limit)\n"
                "                rows.append((label, help))"
            ),
            "group_format_commands_aliases",
        )

        core_path.write_bytes(src.replace("\r\n", "\n").encode("utf-8"))
        return (
            "Implemented command aliases on click.Group with collision validation, decorator support, "
            "get_command_aliases(), token-normalized resolution, and grouped help rendering."
        )

    # --- Task 004: Context Envvar Prefix Separator & Case-Insensitive Lookup ---
    def _impl_click_envvar_resolution(self, work_dir: Path) -> str:
        core_path = work_dir / "src/click/core.py"
        src = core_path.read_text(encoding="utf-8")

        # 1. Context.__init__ params & inheritance
        src = self._replace_once(
            src,
            "        color: bool | None = None,\n        show_default: bool | None = None,\n    ) -> None:",
            (
                "        color: bool | None = None,\n"
                "        show_default: bool | None = None,\n"
                "        envvar_prefix_separator: str | None = None,\n"
                "        envvar_case_insensitive: bool | None = None,\n"
                "    ) -> None:"
            ),
            "context_init_env_sig",
        )
        src = self._replace_once(
            src,
            (
                "        if auto_envvar_prefix is None:\n"
                "            if (\n"
                "                parent is not None\n"
                "                and parent.auto_envvar_prefix is not None\n"
                "                and self.info_name is not None\n"
                "            ):\n"
                "                auto_envvar_prefix = (\n"
                '                    f"{parent.auto_envvar_prefix}_{self.info_name.upper()}"\n'
                "                )\n"
                "        else:\n"
                "            auto_envvar_prefix = auto_envvar_prefix.upper()\n\n"
                "        if auto_envvar_prefix is not None:\n"
                '            auto_envvar_prefix = auto_envvar_prefix.replace("-", "_")\n\n'
                "        self.auto_envvar_prefix = auto_envvar_prefix"
            ),
            (
                "        if envvar_prefix_separator is None:\n"
                "            envvar_prefix_separator = (\n"
                '                parent.envvar_prefix_separator if parent is not None else "_"\n'
                "            )\n"
                "        if not isinstance(envvar_prefix_separator, str) or not envvar_prefix_separator.strip():\n"
                '            raise ValueError("envvar_prefix_separator must be a non-empty string.")\n'
                "        self.envvar_prefix_separator: str = envvar_prefix_separator\n\n"
                "        if envvar_case_insensitive is None:\n"
                "            envvar_case_insensitive = (\n"
                "                parent.envvar_case_insensitive if parent is not None else False\n"
                "            )\n"
                "        self.envvar_case_insensitive: bool = bool(envvar_case_insensitive)\n\n"
                "        if auto_envvar_prefix is None:\n"
                "            if (\n"
                "                parent is not None\n"
                "                and parent.auto_envvar_prefix is not None\n"
                "                and self.info_name is not None\n"
                "            ):\n"
                "                auto_envvar_prefix = (\n"
                '                    f"{parent.auto_envvar_prefix}{self.envvar_prefix_separator}"\n'
                '                    f"{self.info_name.upper()}"\n'
                "                )\n"
                "        else:\n"
                "            auto_envvar_prefix = auto_envvar_prefix.upper()\n\n"
                "        if auto_envvar_prefix is not None:\n"
                '            auto_envvar_prefix = auto_envvar_prefix.replace("-", "_")\n\n'
                "        self.auto_envvar_prefix = auto_envvar_prefix"
            ),
            "context_init_env_body",
        )

        # 2. Context.to_info_dict + Context.resolve_envvar_names + _lookup_envvar helper
        src = self._replace_once(
            src,
            '            "auto_envvar_prefix": self.auto_envvar_prefix,\n        }',
            (
                '            "auto_envvar_prefix": self.auto_envvar_prefix,\n'
                '            **(\n'
                '                {\n'
                '                    "envvar_prefix_separator": self.envvar_prefix_separator,\n'
                '                    "envvar_case_insensitive": self.envvar_case_insensitive,\n'
                '                }\n'
                '                if (self.envvar_prefix_separator != "_" or self.envvar_case_insensitive)\n'
                '                else {}\n'
                '            ),\n'
                '        }'
            ),
            "context_to_info_dict_env",
        )
        src = self._replace_once(
            src,
            "    def to_info_dict(self) -> dict[str, t.Any]:",
            (
                "    def _lookup_envvar(self, name: str) -> str | None:\n"
                "        rv = os.environ.get(name)\n"
                "        if rv:\n"
                "            return rv\n"
                "        if self.envvar_case_insensitive:\n"
                "            target = name.casefold()\n"
                "            for key in sorted(os.environ):\n"
                "                if key.casefold() == target:\n"
                "                    candidate = os.environ.get(key)\n"
                "                    if candidate:\n"
                "                        return candidate\n"
                "        return None\n\n"
                "    def resolve_envvar_names(self, param: Parameter) -> tuple[str, ...]:\n"
                '        """Return ordered candidate environment variable names for a parameter."""\n'
                "        names: list[str] = []\n"
                "        if param.envvar:\n"
                "            if isinstance(param.envvar, str):\n"
                "                names.append(param.envvar)\n"
                "            else:\n"
                "                names.extend(str(e) for e in param.envvar)\n"
                "        if (\n"
                "            isinstance(param, Option)\n"
                "            and param.allow_from_autoenv\n"
                "            and self.auto_envvar_prefix is not None\n"
                "            and param.name\n"
                "        ):\n"
                '            auto_name = f"{self.auto_envvar_prefix}{self.envvar_prefix_separator}{param.name.upper()}"\n'
                "            if auto_name not in names:\n"
                "                names.append(auto_name)\n"
                "        return tuple(dict.fromkeys(names))\n\n"
                "    def to_info_dict(self) -> dict[str, t.Any]:"
            ),
            "context_env_helpers",
        )

        # 3. Parameter.resolve_envvar_value -> use ctx._lookup_envvar
        src = self._replace_once(
            src,
            (
                "        if isinstance(self.envvar, str):\n"
                "            rv = os.environ.get(self.envvar)\n\n"
                "            if rv:\n"
                "                return rv\n"
                "        else:\n"
                "            for envvar in self.envvar:\n"
                "                rv = os.environ.get(envvar)\n\n"
                "                # Return the first non-empty value of the list of environment variables.\n"
                "                if rv:\n"
                "                    return rv"
            ),
            (
                "        if isinstance(self.envvar, str):\n"
                "            rv = ctx._lookup_envvar(self.envvar)\n\n"
                "            if rv:\n"
                "                return rv\n"
                "        else:\n"
                "            for envvar in self.envvar:\n"
                "                rv = ctx._lookup_envvar(envvar)\n\n"
                "                # Return the first non-empty value of the list of environment variables.\n"
                "                if rv:\n"
                "                    return rv"
            ),
            "param_resolve_envvar",
        )

        # 4. Option.get_help_extra & Option.resolve_envvar_value -> use ctx.envvar_prefix_separator & _lookup_envvar
        src = self._replace_once(
            src,
            '                envvar = f"{ctx.auto_envvar_prefix}_{self.name.upper()}"',
            '                envvar = f"{ctx.auto_envvar_prefix}{ctx.envvar_prefix_separator}{self.name.upper()}"',
            "option_help_envvar_sep",
        )
        src = self._replace_once(
            src,
            (
                "        if self.allow_from_autoenv and ctx.auto_envvar_prefix is not None and self.name:\n"
                '            envvar = f"{ctx.auto_envvar_prefix}_{self.name.upper()}"\n'
                "            rv = os.environ.get(envvar)"
            ),
            (
                "        if self.allow_from_autoenv and ctx.auto_envvar_prefix is not None and self.name:\n"
                '            envvar = f"{ctx.auto_envvar_prefix}{ctx.envvar_prefix_separator}{self.name.upper()}"\n'
                "            rv = ctx._lookup_envvar(envvar)"
            ),
            "option_resolve_envvar_sep",
        )

        core_path.write_bytes(src.replace("\r\n", "\n").encode("utf-8"))
        return (
            "Added envvar_prefix_separator, envvar_case_insensitive, and resolve_envvar_names() to Context "
            "with parent-child inheritance and updated Parameter/Option envvar resolution and help rendering."
        )

    # --- Task 005: JSON Schema Introspection & --help-json ---
    def _impl_click_json_schema(self, work_dir: Path) -> str:
        core_path = work_dir / "src/click/core.py"
        src = core_path.read_text(encoding="utf-8")

        if "import json\n" not in src:
            src = self._replace_once(src, "import os\n", "import json\nimport os\n", "core_import_json")

        # 1. Command.__init__ accept help_json_option
        src = self._replace_once(
            src,
            "        hidden: bool = False,\n        deprecated: bool | str = False,\n    ) -> None:",
            (
                "        hidden: bool = False,\n"
                "        deprecated: bool | str = False,\n"
                "        help_json_option: bool = False,\n"
                "    ) -> None:"
            ),
            "command_init_help_json_sig",
        )
        src = self._replace_once(
            src,
            "        self.hidden = hidden\n        self.deprecated = deprecated",
            (
                "        self.hidden = hidden\n"
                "        self.deprecated = deprecated\n"
                "        self.help_json_option = help_json_option\n"
                "        self._help_json_option: Option | None = None"
            ),
            "command_init_help_json_body",
        )

        # 2. Add _json_safe helper, Command.to_schema(), and get_help_json_option()
        schema_methods = '''    @staticmethod
    def _to_json_safe(value: t.Any) -> t.Any:
        if value is UNSET or value is None:
            return None
        if callable(value):
            return None
        if isinstance(value, (bool, int, float, str)):
            return value
        if isinstance(value, (list, tuple, set)):
            return [Command._to_json_safe(v) for v in value]
        if isinstance(value, dict):
            return {str(k): Command._to_json_safe(v) for k, v in value.items()}
        return str(value)

    def to_schema(
        self,
        ctx: Context | None = None,
        *,
        include_hidden: bool = False,
    ) -> dict[str, t.Any]:
        """Return a deterministic, JSON-serializable schema dictionary describing this command."""
        if ctx is None:
            ctx = Context(self, info_name=self.name)

        internal_names = {"_click_default_help", "_click_help_json"}
        params_schema: list[dict[str, t.Any]] = []
        for param in self.get_params(ctx):
            if param.name in internal_names:
                continue
            is_hidden = getattr(param, "hidden", False)
            if is_hidden and not include_hidden:
                continue
            choices = (
                [str(c) for c in param.type.choices]
                if isinstance(param.type, types.Choice)
                else None
            )
            envvar = param.envvar
            if isinstance(envvar, str):
                envvar_val: t.Any = envvar
            elif envvar is not None:
                envvar_val = [str(e) for e in envvar]
            else:
                envvar_val = None

            params_schema.append(
                {
                    "name": param.name,
                    "param_type": param.param_type_name,
                    "opts": list(param.opts),
                    "secondary_opts": list(param.secondary_opts),
                    "type_name": param.type.name,
                    "required": bool(param.required),
                    "multiple": bool(param.multiple),
                    "is_flag": bool(getattr(param, "is_flag", False)),
                    "default": self._to_json_safe(param.default),
                    "envvar": envvar_val,
                    "help": getattr(param, "help", None),
                    "choices": choices,
                }
            )

        return {
            "name": self.name,
            "kind": "command",
            "help": self.help,
            "short_help": self.short_help,
            "deprecated": self.deprecated,
            "hidden": bool(self.hidden),
            "params": params_schema,
        }

    def get_help_json_option(self, ctx: Context) -> Option | None:
        if not self.help_json_option:
            return None
        for param in self.params:
            if "--help-json" in param.opts or "--help-json" in param.secondary_opts:
                return None
        if self._help_json_option is None:
            def _show_help_json(c: Context, _param: Parameter, value: bool) -> None:
                if not value or c.resilient_parsing:
                    return
                echo(json.dumps(self.to_schema(c), indent=2, sort_keys=True), color=c.color)
                c.exit(0)

            self._help_json_option = Option(
                ["--help-json", "_click_help_json"],
                is_flag=True,
                is_eager=True,
                expose_value=False,
                callback=_show_help_json,
                help=_("Show command schema as JSON and exit."),
            )
        return self._help_json_option

    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:'''
        src = self._replace_once(
            src,
            "    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:",
            schema_methods,
            "command_add_to_schema",
        )

        # 3. Append help_json_option in Command.get_params()
        src = self._replace_once(
            src,
            "        if help_option is not None:\n            params = [*params, help_option]",
            (
                "        if help_option is not None:\n"
                "            params = [*params, help_option]\n"
                "        help_json_opt = self.get_help_json_option(ctx)\n"
                "        if help_json_opt is not None:\n"
                "            params = [*params, help_json_opt]"
            ),
            "command_get_params_help_json",
        )

        # 4. Override Group.to_schema() recursively
        group_schema = '''    def to_schema(
        self,
        ctx: Context | None = None,
        *,
        include_hidden: bool = False,
    ) -> dict[str, t.Any]:
        if ctx is None:
            ctx = Context(self, info_name=self.name)
        schema = super().to_schema(ctx, include_hidden=include_hidden)
        schema["kind"] = "group"
        schema["chain"] = bool(self.chain)
        subcommands: dict[str, t.Any] = {}
        for name in self.list_commands(ctx):
            cmd = self.get_command(ctx, name)
            if cmd is None:
                continue
            if cmd.hidden and not include_hidden:
                continue
            sub_ctx = ctx._make_sub_context(cmd)
            with sub_ctx.scope(cleanup=False):
                subcommands[name] = cmd.to_schema(sub_ctx, include_hidden=include_hidden)
        schema["subcommands"] = subcommands
        return schema

    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:'''
        src = self._replace_once(
            src,
            "    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:\n        info_dict = super().to_info_dict(ctx)",
            group_schema + "\n        info_dict = super().to_info_dict(ctx)",
            "group_add_to_schema",
        )

        core_path.write_bytes(src.replace("\r\n", "\n").encode("utf-8"))
        return (
            "Implemented JSON-safe Command.to_schema() and recursive Group.to_schema(), plus opt-in "
            "eager --help-json flag via help_json_option=True."
        )
