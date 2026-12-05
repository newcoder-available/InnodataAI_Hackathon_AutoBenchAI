"""Independent specification-driven tests for click.Duration / click.DURATION."""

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
