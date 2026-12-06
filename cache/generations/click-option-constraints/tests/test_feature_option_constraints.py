import pytest

import click
from click.testing import CliRunner


def make_cli():
    @click.command()
    @click.option("--json", "as_json", is_flag=True, conflicts_with=["as_csv"])
    @click.option("--csv", "as_csv", is_flag=True)
    @click.option("--user", envvar="APP_USER")
    @click.option("--password", requires=["user"], envvar="APP_PASSWORD")
    @click.option("--port", default=8080, type=int)
    def cli(as_json, as_csv, user, password, port):
        click.echo(f"json={as_json} csv={as_csv} user={user} password={password}")

    return cli


def run(args, env=None):
    return CliRunner().invoke(make_cli(), args, env=env)


def test_option_attributes():
    opt = click.Option(["--a"], requires=["b"], conflicts_with=["c", "d"])
    assert opt.requires == ["b"]
    assert opt.conflicts_with == ["c", "d"]
    plain = click.Option(["--x"])
    assert plain.requires == []
    assert plain.conflicts_with == []


def test_no_constraint_triggered():
    result = run(["--json", "--user", "u", "--password", "p"])
    assert result.exit_code == 0, result.output
    assert result.output == "json=True csv=False user=u password=p\n"


def test_conflict_on_command_line():
    result = run(["--json", "--csv"])
    assert result.exit_code == 2
    assert "Error: '--json' cannot be used together with '--csv'." in result.output


def test_conflict_is_checked_regardless_of_order():
    result = run(["--csv", "--json"])
    assert result.exit_code == 2
    assert "'--json' cannot be used together with '--csv'." in result.output


def test_requires_missing():
    result = run(["--password", "p"])
    assert result.exit_code == 2
    assert "Error: '--password' requires '--user'." in result.output


def test_requires_satisfied_by_envvar():
    result = run(["--password", "p"], env={"APP_USER": "env-user"})
    assert result.exit_code == 0, result.output
    assert "user=env-user password=p" in result.output


def test_envvar_counts_as_explicit_for_trigger():
    result = run([], env={"APP_PASSWORD": "secret"})
    assert result.exit_code == 2
    assert "'--password' requires '--user'." in result.output


def test_default_values_do_not_satisfy_requires():
    @click.command()
    @click.option("--host", default="localhost")
    @click.option("--port", type=int, requires=["host"])
    def cli(host, port):
        click.echo("ok")

    result = CliRunner().invoke(cli, ["--port", "1"])
    assert result.exit_code == 2
    assert "'--port' requires '--host'." in result.output


def test_default_map_does_not_trigger_conflict():
    @click.command(context_settings={"default_map": {"verbose": True}})
    @click.option("--quiet", is_flag=True, conflicts_with=["verbose"])
    @click.option("--verbose", is_flag=True)
    def cli(quiet, verbose):
        click.echo(f"{quiet} {verbose}")

    result = CliRunner().invoke(cli, ["--quiet"])
    assert result.exit_code == 0, result.output
    assert result.output == "True True\n"


def test_explicit_false_flag_still_counts():
    @click.command()
    @click.option("--color/--no-color", default=True, conflicts_with=["plain"])
    @click.option("--plain", is_flag=True)
    def cli(color, plain):
        click.echo("ok")

    result = CliRunner().invoke(cli, ["--no-color", "--plain"])
    assert result.exit_code == 2
    assert "'--color' cannot be used together with '--plain'." in result.output


def test_constraint_with_argument_target():
    @click.command()
    @click.option("--output", requires=["source"])
    @click.argument("source", required=False)
    def cli(output, source):
        click.echo("ok")

    runner = CliRunner()
    assert runner.invoke(cli, ["--output", "o", "src"]).exit_code == 0
    result = runner.invoke(cli, ["--output", "o"])
    assert result.exit_code == 2
    assert "'--output' requires '[SOURCE]'." in result.output


def test_multiple_names_checked_in_order_conflicts_first():
    @click.command()
    @click.option("--a", is_flag=True, conflicts_with=["b", "c"], requires=["d"])
    @click.option("--b", is_flag=True)
    @click.option("--c", is_flag=True)
    @click.option("--d", is_flag=True)
    def cli(**kw):
        click.echo("ok")

    runner = CliRunner()
    out = runner.invoke(cli, ["--a", "--c"]).output
    assert "'--a' cannot be used together with '--c'." in out
    out = runner.invoke(cli, ["--a", "--c", "--b"]).output
    assert "'--a' cannot be used together with '--b'." in out
    out = runner.invoke(cli, ["--a"]).output
    assert "'--a' requires '--d'." in out
    assert runner.invoke(cli, ["--a", "--d"]).exit_code == 0


def test_options_checked_in_declaration_order():
    @click.command()
    @click.option("--x", is_flag=True, requires=["z"])
    @click.option("--y", is_flag=True, requires=["z"])
    @click.option("--z", is_flag=True)
    def cli(**kw):
        pass

    result = CliRunner().invoke(cli, ["--y", "--x"])
    assert "'--x' requires '--z'." in result.output


def test_other_errors_reported_first():
    result = run(["--json", "--csv", "--port", "notint"])
    assert result.exit_code == 2
    assert "Invalid value for '--port'" in result.output


def test_unknown_parameter_name_raises_at_definition():
    with pytest.raises(ValueError, match="'nope'"):

        @click.command()
        @click.option("--a", requires=["nope"])
        def cli(a):
            pass


def test_unknown_conflicts_with_name_raises_at_definition():
    with pytest.raises(ValueError, match="'missing'"):

        @click.command()
        @click.option("--a", conflicts_with=["missing"])
        def cli(a):
            pass


def test_invalid_constraint_definitions():
    with pytest.raises(TypeError):
        click.Option(["--a"], requires="b")
    with pytest.raises(TypeError):
        click.Option(["--a"], conflicts_with="b")
    with pytest.raises(ValueError):
        click.Option(["--a"], conflicts_with=["a"])


def test_constraints_in_group_subcommand():
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.option("--fast", is_flag=True, conflicts_with=["safe"])
    @click.option("--safe", is_flag=True)
    def build(fast, safe):
        click.echo("built")

    result = CliRunner().invoke(cli, ["build", "--fast", "--safe"])
    assert result.exit_code == 2
    assert "Usage: cli build [OPTIONS]" in result.output
    assert "'--fast' cannot be used together with '--safe'." in result.output


def test_help_is_not_blocked_by_constraints():
    result = run(["--json", "--csv", "--help"])
    assert result.exit_code == 0
    assert "Usage:" in result.output


def test_shell_completion_ignores_constraints():
    from click.shell_completion import ShellComplete

    comp = ShellComplete(make_cli(), {}, "cli", "_CLI_COMPLETE")
    values = [c.value for c in comp.get_completions(["--json", "--csv"], "--p")]
    assert values == ["--password", "--port"]


@pytest.mark.parametrize("bad", [["ok", ""], ["ok", 3], [None]])
def test_constraint_names_must_be_non_empty_strings(bad):
    with pytest.raises(TypeError):
        click.Option(["--a"], requires=bad)
    with pytest.raises(TypeError):
        click.Option(["--a"], conflicts_with=bad)


def test_exact_error_lines():
    result = run(["--json", "--csv"])
    assert result.output.endswith("\nError: '--json' cannot be used together with '--csv'.\n")
    result = run(["--password", "p"])
    assert result.output.endswith("\nError: '--password' requires '--user'.\n")
