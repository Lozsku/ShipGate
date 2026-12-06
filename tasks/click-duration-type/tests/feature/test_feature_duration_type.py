from datetime import timedelta

import pytest

import click
from click.testing import CliRunner


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("90", timedelta(seconds=90)),
        ("1.5", timedelta(seconds=1.5)),
        ("45s", timedelta(seconds=45)),
        ("10m", timedelta(minutes=10)),
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("2d", timedelta(days=2)),
        ("1w2d3h4m5s6ms", timedelta(weeks=1, days=2, hours=3, minutes=4, seconds=5, milliseconds=6)),
        ("250ms", timedelta(milliseconds=250)),
        ("1.5h", timedelta(minutes=90)),
        ("1H30M", timedelta(hours=1, minutes=30)),
        ("  15m  ", timedelta(minutes=15)),
        ("0s", timedelta(0)),
    ],
)
def test_convert_valid(text, expected):
    assert click.Duration().convert(text, None, None) == expected


@pytest.mark.parametrize(
    "text",
    ["", "   ", "abc", "10x", "1h 30m", "30m1h", "1h1h", "-5s", "h", "1.h", "s10", "5mss", "1e3"],
)
def test_convert_invalid(text):
    with pytest.raises(click.BadParameter) as exc:
        click.Duration().convert(text, None, None)
    assert f"{text!r} is not a valid duration." in exc.value.message


def test_passthrough_timedelta_and_numbers():
    d = click.Duration()
    assert d.convert(timedelta(minutes=2), None, None) == timedelta(minutes=2)
    assert d.convert(30, None, None) == timedelta(seconds=30)
    assert d.convert(0.5, None, None) == timedelta(seconds=0.5)


@pytest.mark.parametrize("value", [-1, float("inf"), float("nan"), True, None, ["1s"]])
def test_rejects_bad_non_string_values(value):
    with pytest.raises(click.BadParameter):
        click.Duration().convert(value, None, None)


def test_huge_value_is_invalid_not_crash():
    with pytest.raises(click.BadParameter):
        click.Duration().convert("999999999999w", None, None)


def test_min_max_inclusive_bounds():
    d = click.Duration(min=timedelta(seconds=1), max=timedelta(minutes=5))
    assert d.convert("1s", None, None) == timedelta(seconds=1)
    assert d.convert("5m", None, None) == timedelta(minutes=5)

    with pytest.raises(click.BadParameter) as exc:
        d.convert("500ms", None, None)
    assert exc.value.message == "'500ms' is below the minimum duration of 0:00:01."

    with pytest.raises(click.BadParameter) as exc:
        d.convert("5m1s", None, None)
    assert exc.value.message == "'5m1s' is above the maximum duration of 0:05:00."


def test_min_greater_than_max_raises():
    with pytest.raises(ValueError):
        click.Duration(min=timedelta(hours=1), max=timedelta(minutes=1))


def test_cli_option_and_default():
    @click.command()
    @click.option("--timeout", type=click.Duration(), default="1m30s", show_default=True)
    def cli(timeout):
        click.echo(repr(timeout.total_seconds()))

    runner = CliRunner()
    assert runner.invoke(cli, []).output == "90.0\n"
    assert runner.invoke(cli, ["--timeout", "2h"]).output == "7200.0\n"

    result = runner.invoke(cli, ["--timeout", "soon"])
    assert result.exit_code == 2
    assert "Invalid value for '--timeout': 'soon' is not a valid duration." in result.output

    help_text = runner.invoke(cli, ["--help"]).output
    assert "--timeout DURATION" in help_text


def test_envvar_and_multiple():
    @click.command()
    @click.option("--wait", type=click.Duration(), multiple=True, envvar="WAIT")
    def cli(wait):
        click.echo(",".join(str(int(w.total_seconds())) for w in wait))

    result = CliRunner().invoke(cli, [], env={"WAIT": "1m 2s"})
    assert result.exit_code == 0, result.output
    assert result.output == "60,2\n"


def test_argument_with_bounds_error_in_cli():
    @click.command()
    @click.argument("delay", type=click.Duration(max=timedelta(hours=1)))
    def cli(delay):
        click.echo("ok")

    result = CliRunner().invoke(cli, ["2h"])
    assert result.exit_code == 2
    assert "'2h' is above the maximum duration of 1:00:00." in result.output


def test_type_metadata():
    d = click.Duration(min=timedelta(seconds=2))
    assert d.name == "duration"
    assert repr(d) == "Duration"
    info = d.to_info_dict()
    assert info["param_type"] == "Duration"
    assert info["name"] == "duration"
    assert info["min"] == 2.0
    assert info["max"] is None
    from click import types

    assert types.Duration is click.Duration


def test_equal_bounds_are_allowed():
    d = click.Duration(min=timedelta(minutes=1), max=timedelta(minutes=1))
    assert d.convert("60s", None, None) == timedelta(minutes=1)


def test_zero_number_is_valid():
    assert click.Duration().convert(0, None, None) == timedelta(0)
    assert click.Duration().convert("0", None, None) == timedelta(0)


def test_exact_invalid_message():
    with pytest.raises(click.BadParameter) as exc:
        click.Duration().convert("soon", None, None)
    assert exc.value.message == "'soon' is not a valid duration."
