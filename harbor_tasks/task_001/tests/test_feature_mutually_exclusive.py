"""Independent specification-driven tests for declarative mutually exclusive options."""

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
