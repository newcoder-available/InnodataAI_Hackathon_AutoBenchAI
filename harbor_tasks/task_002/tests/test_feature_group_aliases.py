"""Independent specification-driven tests for first-class Group command aliases."""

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
