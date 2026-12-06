import pytest

import click
from click.testing import CliRunner


def make_cli():
    @click.command()
    @click.option("--host", help="Server host.", help_section="Network")
    @click.option("-v", "--verbose", is_flag=True, help="Be loud.")
    @click.option("--port", type=int, help="Server port.", help_section="Network")
    @click.option("--cache-directory", help="Where to cache.", help_section="Storage")
    @click.option("--secret", hidden=True, help_section="Hidden only")
    def cli(**kw):
        """Run the server."""

    return cli


EXPECTED = """\
Usage: cli [OPTIONS]

  Run the server.

Options:
  -v, --verbose  Be loud.
  --help         Show this message and exit.

Network:
  --host TEXT     Server host.
  --port INTEGER  Server port.

Storage:
  --cache-directory TEXT  Where to cache.
"""


def test_full_help_output():
    result = CliRunner().invoke(make_cli(), ["--help"])
    assert result.exit_code == 0
    assert result.output == EXPECTED


def test_attribute_defaults_and_value():
    assert click.Option(["--a"]).help_section is None
    assert click.Option(["--a"], help_section="Network").help_section == "Network"


def test_whitespace_is_stripped():
    assert click.Option(["--a"], help_section="  Network ").help_section == "Network"


@pytest.mark.parametrize("bad", ["", "   ", 5])
def test_invalid_section_rejected(bad):
    with pytest.raises(ValueError):
        click.Option(["--a"], help_section=bad)


def test_no_default_section_when_everything_is_sectioned():
    @click.command(add_help_option=False)
    @click.option("--a", help="A.", help_section="Alpha")
    def cli(a):
        pass

    out = CliRunner().invoke(cli, []).output
    with click.Context(cli) as ctx:
        text = cli.get_help(ctx)
    assert "Options:" not in text
    assert "Alpha:\n  --a TEXT  A." in text


def test_section_named_options_merges_into_default():
    @click.command()
    @click.option("--a", help="A.", help_section="Options")
    @click.option("--b", help="B.")
    def cli(a, b):
        pass

    out = CliRunner().invoke(cli, ["--help"]).output
    assert out.count("Options:") == 1
    assert "Options:\n  --a TEXT  A.\n  --b TEXT  B.\n  --help    Show this message and exit.\n" in out


def test_sections_in_first_appearance_order():
    @click.command()
    @click.option("--z", help_section="Zeta")
    @click.option("--a", help_section="Alpha")
    @click.option("--z2", help_section="Zeta")
    def cli(**kw):
        pass

    out = CliRunner().invoke(cli, ["--help"]).output
    assert out.index("Zeta:") < out.index("Alpha:")
    assert "Zeta:\n  --z TEXT\n  --z2 TEXT\n" in out


def test_hidden_only_section_is_omitted():
    out = CliRunner().invoke(make_cli(), ["--help"]).output
    assert "Hidden only" not in out
    assert "--secret" not in out


def test_group_sections_come_before_commands():
    @click.group()
    @click.option("--profile", help="Profile name.", help_section="Config")
    def cli(profile):
        pass

    @cli.command()
    def sync():
        """Sync things."""

    out = CliRunner().invoke(cli, ["--help"]).output
    assert out.index("Options:") < out.index("Config:") < out.index("Commands:")
    assert "Config:\n  --profile TEXT  Profile name.\n" in out


def test_arguments_are_not_affected():
    @click.command()
    @click.argument("src")
    @click.option("--dry-run", is_flag=True, help="Do nothing.", help_section="Safety")
    def cli(src, dry_run):
        pass

    out = CliRunner().invoke(cli, ["--help"]).output
    assert "Usage: cli [OPTIONS] SRC" in out
    assert "Safety:\n  --dry-run  Do nothing.\n" in out


def test_options_still_parse_normally():
    @click.command()
    @click.option("--port", type=int, help_section="Network")
    def cli(port):
        click.echo(port + 1)

    assert CliRunner().invoke(cli, ["--port", "41"]).output == "42\n"
