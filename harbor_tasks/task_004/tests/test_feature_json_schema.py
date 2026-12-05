"""Independent specification-driven tests for Command.to_schema / Group.to_schema / --help-json."""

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
