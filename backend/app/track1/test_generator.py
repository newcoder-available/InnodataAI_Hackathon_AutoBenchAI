"""Agent 5: Independent Test Generation Agent — STRICTLY BLINDED from Reference Implementation."""

from __future__ import annotations

import re
from typing import Dict, List

from pydantic import BaseModel, Field

from app.track1.harbor_packager import Track1TaskSpec


class Track1TestBundle(BaseModel):
    task_id: str
    slug: str
    blinded_from_reference_patch: bool = True
    feature_test_files: Dict[str, str]
    fail_to_pass_nodeids: List[str]
    pass_to_pass_targets: List[str]
    test_categories_covered: List[str] = Field(default_factory=list)
    total_feature_tests: int = 0


class Track1IndependentTestGenerator:
    """Generates independent feature, boundary, negative, and regression tests from task specs only."""

    def generate(
        self,
        *,
        spec: Track1TaskSpec,
        existing_test_files: List[str],
    ) -> Track1TestBundle:
        builders = {
            "mutually_exclusive_options": self._tests_mutually_exclusive,
            "duration_param_type": self._tests_duration,
            "group_command_aliases": self._tests_group_aliases,
            "context_envvar_resolution": self._tests_envvar_resolution,
            "command_json_schema_export": self._tests_json_schema,
        }
        filename, code, preferred_regressions = builders[spec.slug]()
        fn_names = re.findall(r"^def\s+(test_\w+)\s*\(", code, re.M)
        nodeids = [f"tests/{filename}::{fn}" for fn in fn_names]

        existing_set = set(existing_test_files)
        pass_to_pass = [t for t in preferred_regressions if t in existing_set]
        if not pass_to_pass:
            pass_to_pass = existing_test_files[:6]

        return Track1TestBundle(
            task_id=spec.task_id,
            slug=spec.slug,
            blinded_from_reference_patch=True,
            feature_test_files={filename: code},
            fail_to_pass_nodeids=nodeids,
            pass_to_pass_targets=pass_to_pass,
            test_categories_covered=["positive", "negative", "boundary", "edge_case", "regression_compatibility"],
            total_feature_tests=len(nodeids),
        )

    def _tests_mutually_exclusive(self) -> tuple[str, str, List[str]]:
        code = '''"""Independent specification-driven tests for declarative mutually exclusive options."""

import click
from click.testing import CliRunner


def test_single_mutually_exclusive_option_succeeds() -> None:
    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive_with=["as_yaml"])
    @click.option("--yaml", "as_yaml", is_flag=True, mutually_exclusive_with=["as_json"])
    def cli(as_json: bool, as_yaml: bool) -> None:
        click.echo(f"json={as_json},yaml={as_yaml}")

    runner = CliRunner()
    r1 = runner.invoke(cli, ["--json"])
    assert r1.exit_code == 0
    assert r1.output.strip() == "json=True,yaml=False"

    r2 = runner.invoke(cli, ["--yaml"])
    assert r2.exit_code == 0
    assert r2.output.strip() == "json=False,yaml=True"

    r3 = runner.invoke(cli, [])
    assert r3.exit_code == 0
    assert r3.output.strip() == "json=False,yaml=False"


def test_conflicting_options_fail_in_either_order() -> None:
    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive_with=["--yaml"])
    @click.option("--yaml", "as_yaml", is_flag=True)
    def cli(as_json: bool, as_yaml: bool) -> None:
        click.echo("ok")

    runner = CliRunner()
    for argv in (["--json", "--yaml"], ["--yaml", "--json"]):
        res = runner.invoke(cli, argv)
        assert res.exit_code == 2
        assert "mutually exclusive" in res.output.lower()
        assert "--json" in res.output
        assert "--yaml" in res.output


def test_symmetric_conflict_when_declared_on_one_option_only() -> None:
    @click.command()
    @click.option("--fast", is_flag=True, mutually_exclusive_with=["thorough"])
    @click.option("--thorough", is_flag=True)
    def cli(fast: bool, thorough: bool) -> None:
        click.echo("ok")

    runner = CliRunner()
    res = runner.invoke(cli, ["--thorough", "--fast"])
    assert res.exit_code == 2
    assert "mutually exclusive" in res.output.lower()


def test_default_and_default_map_do_not_trigger_false_conflict() -> None:
    @click.command()
    @click.option("--mode-a", default="alpha", mutually_exclusive_with=["mode_b"])
    @click.option("--mode-b", default="beta")
    def cli(mode_a: str, mode_b: str) -> None:
        click.echo(f"{mode_a}:{mode_b}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--mode-a", "custom"], default_map={"mode_b": "from_map"})
    assert res.exit_code == 0
    assert res.output.strip() == "custom:from_map"


def test_envvar_conflicts_with_cli_option() -> None:
    @click.command()
    @click.option("--token", envvar="APP_TOKEN", mutually_exclusive_with=["password"])
    @click.option("--password", default=None)
    def cli(token: str | None, password: str | None) -> None:
        click.echo("ok")

    runner = CliRunner()
    res = runner.invoke(cli, ["--password", "secret"], env={"APP_TOKEN": "tok-123"})
    assert res.exit_code == 2
    assert "mutually exclusive" in res.output.lower()


def test_self_reference_unknown_name_and_metadata() -> None:
    @click.command()
    @click.option("--alpha", is_flag=True, mutually_exclusive_with=["alpha", "nonexistent", "--beta"])
    @click.option("--beta", is_flag=True)
    def cli(alpha: bool, beta: bool) -> None:
        click.echo(f"alpha={alpha}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--alpha"])
    assert res.exit_code == 0
    assert res.output.strip() == "alpha=True"

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "mutually exclusive" in help_res.output.lower()

    with click.Context(cli) as ctx:
        info = cli.to_info_dict(ctx)
        alpha_info = next(p for p in info["params"] if p["name"] == "alpha")
        assert "beta" in alpha_info["mutually_exclusive_with"]
        assert "alpha" not in alpha_info["mutually_exclusive_with"]
'''
        return "test_feature_mutually_exclusive.py", code, [
            "tests/test_options.py",
            "tests/test_basic.py",
            "tests/test_info_dict.py",
        ]

    def _tests_duration(self) -> tuple[str, str, List[str]]:
        code = '''"""Independent specification-driven tests for click.Duration / click.DURATION."""

from datetime import timedelta
import pytest
import click
from click.testing import CliRunner


def test_duration_exports_and_single_units() -> None:
    assert hasattr(click, "Duration")
    assert hasattr(click, "DURATION")
    assert click.DURATION.name == "duration"
    assert click.DURATION.convert("500ms", None, None) == pytest.approx(0.5)
    assert click.DURATION.convert("30s", None, None) == pytest.approx(30.0)
    assert click.DURATION.convert("5m", None, None) == pytest.approx(300.0)
    assert click.DURATION.convert("1.5h", None, None) == pytest.approx(5400.0)
    assert click.DURATION.convert("1d", None, None) == pytest.approx(86400.0)
    assert click.DURATION.convert("1w", None, None) == pytest.approx(604800.0)


def test_duration_compound_case_insensitive_and_bare_numbers() -> None:
    assert click.DURATION.convert("2h30m15s", None, None) == pytest.approx(9015.0)
    assert click.DURATION.convert("1D 2H 500MS", None, None) == pytest.approx(93600.5)
    assert click.DURATION.convert("45", None, None) == pytest.approx(45.0)
    assert click.DURATION.convert("0s", None, None) == pytest.approx(0.0)
    assert click.DURATION.convert(12, None, None) == pytest.approx(12.0)


def test_duration_as_timedelta_and_passthrough() -> None:
    td_type = click.Duration(as_timedelta=True)
    res = td_type.convert("1d12h", None, None)
    assert isinstance(res, timedelta)
    assert res == timedelta(days=1, hours=12)

    # Passthrough timedelta into float mode and vice versa
    assert click.DURATION.convert(timedelta(minutes=2), None, None) == pytest.approx(120.0)
    assert td_type.convert(timedelta(seconds=90), None, None) == timedelta(seconds=90)


def test_duration_bounds_and_constructor_validation() -> None:
    bounded = click.Duration(min_seconds=10, max_seconds=60)
    assert bounded.convert("10s", None, None) == pytest.approx(10.0)
    assert bounded.convert("1m", None, None) == pytest.approx(60.0)

    with pytest.raises(click.BadParameter):
        bounded.convert("9.9s", None, None)
    with pytest.raises(click.BadParameter):
        bounded.convert("61s", None, None)

    with pytest.raises(ValueError):
        click.Duration(min_seconds=100, max_seconds=10)
    with pytest.raises(ValueError):
        click.Duration(min_seconds=-1)


def test_duration_invalid_inputs_rejected() -> None:
    for bad in ["", "   ", "-5s", "10x", "5s10s", "abc", "1h-5m", timedelta(seconds=-5)]:
        with pytest.raises(click.BadParameter):
            click.DURATION.convert(bad, None, None)


def test_duration_cli_integration_and_info_dict() -> None:
    @click.command()
    @click.option("--timeout", type=click.Duration(min_seconds=1, max_seconds=300), default="30s")
    def cli(timeout: float) -> None:
        click.echo(f"{timeout:.1f}")

    runner = CliRunner()
    r1 = runner.invoke(cli, [])
    assert r1.exit_code == 0
    assert r1.output.strip() == "30.0"

    r2 = runner.invoke(cli, ["--timeout", "2m30s"])
    assert r2.exit_code == 0
    assert r2.output.strip() == "150.0"

    r3 = runner.invoke(cli, ["--timeout", "10m"])
    assert r3.exit_code == 2

    info = click.Duration(min_seconds=5, max_seconds=60, as_timedelta=True).to_info_dict()
    assert info["name"] == "duration"
    assert info["min_seconds"] == 5.0
    assert info["max_seconds"] == 60.0
    assert info["as_timedelta"] is True
'''
        return "test_feature_duration_type.py", code, [
            "tests/test_types.py",
            "tests/test_options.py",
            "tests/test_info_dict.py",
        ]

    def _tests_group_aliases(self) -> tuple[str, str, List[str]]:
        code = '''"""Independent specification-driven tests for first-class Group command aliases."""

import pytest
import click
from click.testing import CliRunner


def test_command_decorator_and_add_command_aliases_resolve() -> None:
    @click.group()
    def cli() -> None:
        pass

    @cli.command(aliases=["co", "chk"])
    @click.argument("branch")
    def checkout(branch: str) -> None:
        click.echo(f"checked out {branch}")

    @click.command()
    def status() -> None:
        click.echo("clean")

    cli.add_command(status, aliases=["st"])

    runner = CliRunner()
    for invocation in (["checkout", "main"], ["co", "main"], ["chk", "main"]):
        res = runner.invoke(cli, invocation)
        assert res.exit_code == 0
        assert res.output.strip() == "checked out main"

    res_st = runner.invoke(cli, ["st"])
    assert res_st.exit_code == 0
    assert res_st.output.strip() == "clean"
    assert cli.get_command_aliases("checkout") == ("co", "chk")
    assert cli.get_command_aliases("status") == ("st",)
    assert cli.get_command_aliases("unknown") == ()


def test_list_commands_canonical_only_and_help_groups_aliases() -> None:
    @click.group()
    def cli() -> None:
        pass

    @cli.command(aliases=["rm", "del"])
    def delete() -> None:
        """Delete a resource."""

    @cli.command()
    def list_items() -> None:
        """List resources."""

    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["delete", "list-items"]

    runner = CliRunner()
    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "delete (rm, del)" in help_res.output
    # Aliases must NOT appear as standalone duplicate rows
    lines = [ln.strip() for ln in help_res.output.splitlines()]
    assert not any(ln.startswith("rm ") or ln == "rm" for ln in lines)


def test_subgroup_aliases_and_chain_mode() -> None:
    @click.group(chain=True)
    def cli() -> None:
        pass

    @cli.command(aliases=["b"])
    def build() -> None:
        click.echo("build")

    @cli.command(aliases=["t"])
    def test() -> None:
        click.echo("test")

    runner = CliRunner()
    res = runner.invoke(cli, ["b", "t"])
    assert res.exit_code == 0
    assert res.output.splitlines() == ["build", "test"]

    @click.group()
    def root() -> None:
        pass

    @root.group(aliases=["cfg"])
    def config() -> None:
        pass

    @config.command(aliases=["g"])
    def get() -> None:
        click.echo("value=42")

    r_sub = runner.invoke(root, ["cfg", "g"])
    assert r_sub.exit_code == 0
    assert r_sub.output.strip() == "value=42"


def test_alias_collision_and_validation_errors() -> None:
    @click.group()
    def cli() -> None:
        pass

    @cli.command(aliases=["co"])
    def checkout() -> None:
        pass

    # Duplicate alias across commands
    with pytest.raises(ValueError):
        @cli.command(aliases=["co"])
        def commit() -> None:
            pass

    # Alias colliding with existing command name
    with pytest.raises(ValueError):
        @cli.command(aliases=["checkout"])
        def clone() -> None:
            pass

    # New command name colliding with existing alias
    with pytest.raises(ValueError):
        @cli.command(name="co")
        def conflicting_cmd() -> None:
            pass

    # Self-alias and empty alias
    with pytest.raises(ValueError):
        @cli.command(aliases=["push"])
        def push() -> None:
            pass

    with pytest.raises(ValueError):
        @cli.command(aliases=["   "])
        def pull() -> None:
            pass


def test_duplicate_within_same_alias_list_and_hidden_command() -> None:
    @click.group()
    def cli() -> None:
        pass

    @cli.command(aliases=["s", "s"], hidden=True)
    def secret() -> None:
        click.echo("hidden-ok")

    assert cli.get_command_aliases("secret") == ("s",)
    runner = CliRunner()
    assert runner.invoke(cli, ["s"]).output.strip() == "hidden-ok"
    assert "secret" not in runner.invoke(cli, ["--help"]).output
'''
        return "test_feature_group_aliases.py", code, [
            "tests/test_commands.py",
            "tests/test_chain.py",
            "tests/test_formatting.py",
        ]

    def _tests_envvar_resolution(self) -> tuple[str, str, List[str]]:
        code = '''"""Independent specification-driven tests for Context envvar prefix separators & case-insensitive lookup."""

import pytest
import click
from click.testing import CliRunner


def test_custom_envvar_prefix_separator_with_nested_group() -> None:
    @click.group(
        context_settings={
            "auto_envvar_prefix": "MYAPP",
            "envvar_prefix_separator": "__",
        }
    )
    def cli() -> None:
        pass

    @cli.command()
    @click.option("--max-retries", type=int, default=1, show_envvar=True)
    def deploy(max_retries: int) -> None:
        click.echo(f"retries={max_retries}")

    runner = CliRunner()
    res = runner.invoke(cli, ["deploy"], env={"MYAPP__DEPLOY__MAX_RETRIES": "7"})
    assert res.exit_code == 0
    assert res.output.strip() == "retries=7"

    help_res = runner.invoke(cli, ["deploy", "--help"])
    assert help_res.exit_code == 0
    assert "MYAPP__DEPLOY__MAX_RETRIES" in help_res.output


def test_case_insensitive_envvar_lookup_and_exact_case_precedence() -> None:
    @click.command(context_settings={"envvar_case_insensitive": True})
    @click.option("--port", type=int, envvar="SERVICE_PORT", default=8000)
    def cli(port: int) -> None:
        click.echo(f"port={port}")

    runner = CliRunner()
    # Lowercase envvar matches when case-insensitive enabled
    r_lower = runner.invoke(cli, [], env={"service_port": "9090"})
    assert r_lower.exit_code == 0
    assert r_lower.output.strip() == "port=9090"

    # Exact case wins when both exact and different-case exist
    r_exact = runner.invoke(cli, [], env={"service_port": "9090", "SERVICE_PORT": "7070"})
    assert r_exact.exit_code == 0
    assert r_exact.output.strip() == "port=7070"


def test_default_case_sensitive_unchanged_and_subcommand_override() -> None:
    @click.group(context_settings={"envvar_case_insensitive": True})
    def cli() -> None:
        pass

    @cli.command(context_settings={"envvar_case_insensitive": False})
    @click.option("--host", envvar="APP_HOST", default="localhost")
    def strict(host: str) -> None:
        click.echo(host)

    @cli.command()
    @click.option("--host", envvar="APP_HOST", default="localhost")
    def inherited(host: str) -> None:
        click.echo(host)

    runner = CliRunner()
    assert runner.invoke(cli, ["strict"], env={"app_host": "10.0.0.1"}).output.strip() == "localhost"
    assert runner.invoke(cli, ["inherited"], env={"app_host": "10.0.0.1"}).output.strip() == "10.0.0.1"


def test_resolve_envvar_names_and_info_dict() -> None:
    @click.command(
        context_settings={
            "auto_envvar_prefix": "SVC",
            "envvar_prefix_separator": "__",
            "envvar_case_insensitive": True,
        }
    )
    @click.option("--token", envvar=["CUSTOM_TOK", "ALT_TOK"])
    @click.option("--no-auto", envvar="ONLY_EXPLICIT", allow_from_autoenv=False)
    def cli(token: str | None, no_auto: str | None) -> None:
        pass

    with click.Context(cli, **cli.context_settings) as ctx:
        tok_param = next(p for p in cli.params if p.name == "token")
        no_auto_param = next(p for p in cli.params if p.name == "no_auto")
        assert ctx.resolve_envvar_names(tok_param) == ("CUSTOM_TOK", "ALT_TOK", "SVC__TOKEN")
        assert ctx.resolve_envvar_names(no_auto_param) == ("ONLY_EXPLICIT",)
        info = ctx.to_info_dict()
        assert info["envvar_prefix_separator"] == "__"
        assert info["envvar_case_insensitive"] is True


def test_invalid_envvar_separator_and_empty_env_fallback() -> None:
    @click.command()
    def dummy() -> None:
        pass

    with pytest.raises(ValueError):
        click.Context(dummy, envvar_prefix_separator="")
    with pytest.raises(ValueError):
        click.Context(dummy, envvar_prefix_separator="   ")

    @click.command(context_settings={"envvar_case_insensitive": True})
    @click.option("--key", envvar=["PRIMARY_KEY", "FALLBACK_KEY"], default="none")
    def cli(key: str) -> None:
        click.echo(key)

    runner = CliRunner()
    res = runner.invoke(cli, [], env={"PRIMARY_KEY": "", "fallback_key": "found-it"})
    assert res.exit_code == 0
    assert res.output.strip() == "found-it"
'''
        return "test_feature_envvar_resolution.py", code, [
            "tests/test_options.py",
            "tests/test_context.py",
            "tests/test_info_dict.py",
        ]

    def _tests_json_schema(self) -> tuple[str, str, List[str]]:
        code = '''"""Independent specification-driven tests for Command.to_schema / Group.to_schema / --help-json."""

import json
import click
from click.testing import CliRunner


def test_command_to_schema_is_json_serializable_with_callable_and_choice() -> None:
    @click.command(name="deploy")
    @click.option("--env", type=click.Choice(["dev", "prod"]), required=True, help="Target env.")
    @click.option("--count", type=click.IntRange(1, 10), default=lambda: 3)
    @click.option("--secret", hidden=True, default="xyz")
    @click.argument("artifact")
    def deploy(env: str, count: int, secret: str, artifact: str) -> None:
        """Deploy an artifact."""

    schema = deploy.to_schema()
    dumped = json.dumps(schema)
    parsed = json.loads(dumped)

    assert parsed["name"] == "deploy"
    assert parsed["kind"] == "command"
    names = [p["name"] for p in parsed["params"]]
    assert names == ["env", "count", "artifact"]
    assert "secret" not in names

    env_param = parsed["params"][0]
    assert env_param["choices"] == ["dev", "prod"]
    assert env_param["required"] is True

    # include_hidden=True reveals hidden options
    schema_all = deploy.to_schema(include_hidden=True)
    assert "secret" in [p["name"] for p in schema_all["params"]]


def test_group_to_schema_recursively_serializes_subcommands() -> None:
    @click.group(name="root")
    def root() -> None:
        """Root CLI."""

    @root.command()
    @click.option("--verbose", is_flag=True)
    def run(verbose: bool) -> None:
        """Run workload."""

    @root.command(hidden=True)
    def internal() -> None:
        """Hidden command."""

    schema = root.to_schema()
    assert schema["kind"] == "group"
    assert "run" in schema["subcommands"]
    assert "internal" not in schema["subcommands"]
    assert schema["subcommands"]["run"]["params"][0]["is_flag"] is True

    schema_hidden = root.to_schema(include_hidden=True)
    assert "internal" in schema_hidden["subcommands"]


def test_help_json_option_prints_schema_and_exits_zero_eagerly() -> None:
    called = []

    @click.command(name="tool", help_json_option=True)
    @click.argument("required_arg")
    @click.option("--flag", is_flag=True)
    def tool(required_arg: str, flag: bool) -> None:
        called.append(required_arg)

    runner = CliRunner()
    res = runner.invoke(tool, ["--help-json"])
    assert res.exit_code == 0
    assert called == []
    payload = json.loads(res.output)
    assert payload["name"] == "tool"
    assert [p["name"] for p in payload["params"]] == ["required_arg", "flag"]


def test_help_json_disabled_by_default_and_user_collision_safe() -> None:
    @click.command()
    def plain() -> None:
        click.echo("plain")

    runner = CliRunner()
    res = runner.invoke(plain, ["--help-json"])
    assert res.exit_code == 2

    @click.command(help_json_option=True)
    @click.option("--help-json", "custom_flag", is_flag=True)
    def custom(custom_flag: bool) -> None:
        click.echo(f"custom={custom_flag}")

    r_custom = runner.invoke(custom, ["--help-json"])
    assert r_custom.exit_code == 0
    assert r_custom.output.strip() == "custom=True"
'''
        return "test_feature_json_schema.py", code, [
            "tests/test_commands.py",
            "tests/test_formatting.py",
            "tests/test_info_dict.py",
        ]
