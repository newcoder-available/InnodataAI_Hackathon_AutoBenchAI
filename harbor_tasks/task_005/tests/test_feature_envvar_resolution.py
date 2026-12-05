"""Independent specification-driven tests for Context envvar prefix separators & case-insensitive lookup."""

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
