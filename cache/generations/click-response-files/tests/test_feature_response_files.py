import os

import pytest

import click
from click.testing import CliRunner


def make_cli(prefix="@"):
    @click.command(context_settings={"response_file_prefix": prefix})
    @click.option("--name", default="anon")
    @click.option("-v", "--verbose", count=True)
    @click.argument("items", nargs=-1)
    def cli(name, verbose, items):
        click.echo(f"name={name} v={verbose} items={list(items)}")

    return cli


@pytest.fixture
def runner(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return CliRunner()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def test_basic_expansion(runner):
    write("args.txt", "--name alice\n-v\n")
    result = runner.invoke(make_cli(), ["@args.txt", "x"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=alice v=1 items=['x']\n"


def test_quotes_and_comments(runner):
    write("args.txt", '# leading comment\n--name "Jane Doe"  # trailing\n\n\'a b\' c\n')
    result = runner.invoke(make_cli(), ["@args.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=Jane Doe v=0 items=['a b', 'c']\n"


def test_position_is_preserved(runner):
    write("mid.txt", "b c")
    result = runner.invoke(make_cli(), ["a", "@mid.txt", "d"])
    assert result.output == "name=anon v=0 items=['a', 'b', 'c', 'd']\n"


def test_nested_relative_to_including_file(runner):
    os.mkdir("conf")
    write(os.path.join("conf", "main.txt"), "--name nested @extra.txt")
    write(os.path.join("conf", "extra.txt"), "-vv")
    result = runner.invoke(make_cli(), ["@conf/main.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=nested v=2 items=[]\n"


def test_recursive_inclusion_is_an_error(runner):
    write("a.txt", "@b.txt")
    write("b.txt", "@a.txt")
    result = runner.invoke(make_cli(), ["@a.txt"])
    assert result.exit_code == 2
    assert "Error: Response file 'a.txt' includes itself recursively." in result.output


def test_same_file_twice_is_allowed(runner):
    write("v.txt", "-v")
    result = runner.invoke(make_cli(), ["@v.txt", "@v.txt"])
    assert result.output == "name=anon v=2 items=[]\n"


def test_missing_file(runner):
    result = runner.invoke(make_cli(), ["@missing.txt"])
    assert result.exit_code == 2
    assert "Usage: cli" in result.output
    assert "Error: Could not read response file 'missing.txt':" in result.output


def test_unbalanced_quotes(runner):
    write("bad.txt", '--name "oops')
    result = runner.invoke(make_cli(), ["@bad.txt"])
    assert result.exit_code == 2
    assert "Error: Could not parse response file 'bad.txt':" in result.output


def test_escape_with_doubled_prefix(runner):
    result = runner.invoke(make_cli(), ["@@handle", "--name", "@@me"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=@me v=0 items=['@handle']\n"


def test_bare_prefix_is_literal(runner):
    result = runner.invoke(make_cli(), ["@"])
    assert result.output == "name=anon v=0 items=['@']\n"


def test_double_dash_stops_expansion(runner):
    write("args.txt", "-v")
    result = runner.invoke(make_cli(), ["@args.txt", "--", "@args.txt", "@@x"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=anon v=1 items=['@args.txt', '@@x']\n"


def test_double_dash_inside_file_stops_expansion(runner):
    write("args.txt", "-v -- @other.txt")
    result = runner.invoke(make_cli(), ["@args.txt", "@args.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=anon v=1 items=['@other.txt', '@args.txt']\n"


def test_disabled_by_default(runner):
    @click.command()
    @click.argument("items", nargs=-1)
    def cli(items):
        click.echo(list(items))

    write("args.txt", "x")
    assert runner.invoke(cli, ["@args.txt"]).output == "['@args.txt']\n"


def test_custom_prefix(runner):
    write("args.txt", "--name plus")
    result = runner.invoke(make_cli("+"), ["+args.txt", "@args.txt"])
    assert result.output == "name=plus v=0 items=['@args.txt']\n"


def test_group_subcommand_args_from_file(runner):
    @click.group(context_settings={"response_file_prefix": "@"})
    def cli():
        pass

    @cli.command()
    @click.option("--to")
    def deploy(to):
        click.echo(f"deploy to {to}")

    write("deploy.txt", "deploy --to prod")
    result = runner.invoke(cli, ["@deploy.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "deploy to prod\n"


def test_prefix_inherited_by_child_context():
    cli = make_cli()
    parent = click.Context(cli, response_file_prefix="@")
    child = click.Context(cli, parent=parent)
    assert child.response_file_prefix == "@"
    assert click.Context(cli).response_file_prefix is None


@pytest.mark.parametrize("bad", ["", " ", "@ ", 1])
def test_invalid_prefix(bad):
    with pytest.raises(ValueError):
        click.Context(make_cli(), response_file_prefix=bad)


def test_shlex_not_imported_eagerly():
    import subprocess
    import sys

    code = "import click, sys; print('shlex' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert out.stdout.strip() == "False"


def test_double_dash_token_is_kept(runner):
    write("args.txt", "-- -v")
    result = runner.invoke(make_cli(), ["@args.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=anon v=0 items=['-v']\n"


def test_missing_file_exact_message(runner):
    result = runner.invoke(make_cli(), ["@missing.txt"])
    assert result.output.endswith(
        "\nError: Could not read response file 'missing.txt': No such file or directory\n"
    )


def test_non_utf8_file_is_reported(runner):
    with open("bin.txt", "wb") as f:
        f.write(b"--name \xff\xfe")
    result = runner.invoke(make_cli(), ["@bin.txt"])
    assert result.exit_code == 2
    line = result.output.strip().splitlines()[-1]
    assert line.startswith("Error: Could not read response file 'bin.txt': ")
    assert line != "Error: Could not read response file 'bin.txt': None"
    assert len(line) > len("Error: Could not read response file 'bin.txt': ")
