import pytest

import click
from click.testing import CliRunner


def make_cli():
    @click.group()
    def cli():
        pass

    @cli.command("remove", aliases=["rm", "del"])
    @click.argument("item")
    def remove(item):
        """Remove an item."""
        ctx = click.get_current_context()
        click.echo(f"remove:{item}:{ctx.info_name}:{ctx.parent.invoked_subcommand}")

    @cli.command("list")
    def list_():
        """List items."""
        click.echo("list")

    return cli


def test_command_stores_aliases():
    cmd = click.Command("remove", aliases=["rm", "del"])
    assert cmd.aliases == ["rm", "del"]
    assert click.Command("x").aliases == []


def test_invoke_by_alias():
    result = CliRunner().invoke(make_cli(), ["rm", "a"])
    assert result.exit_code == 0, result.output
    assert result.output == "remove:a:remove:remove\n"


def test_invoke_by_second_alias_and_canonical_name():
    runner = CliRunner()
    cli = make_cli()
    assert runner.invoke(cli, ["del", "b"]).output == "remove:b:remove:remove\n"
    assert runner.invoke(cli, ["remove", "c"]).output == "remove:c:remove:remove\n"


def test_get_command_resolves_alias():
    cli = make_cli()
    ctx = click.Context(cli)
    assert cli.get_command(ctx, "rm") is cli.get_command(ctx, "remove")
    assert cli.get_command(ctx, "nope") is None


def test_list_commands_excludes_aliases():
    cli = make_cli()
    assert cli.list_commands(click.Context(cli)) == ["list", "remove"]


def test_help_lists_aliases_in_parentheses():
    result = CliRunner().invoke(make_cli(), ["--help"])
    assert result.exit_code == 0
    assert "  remove (rm, del)  Remove an item." in result.output
    assert "  list              List items." in result.output


def test_usage_uses_canonical_name_when_called_by_alias():
    result = CliRunner().invoke(make_cli(), ["rm", "--help"])
    assert result.exit_code == 0
    assert "Usage: cli remove [OPTIONS] ITEM" in result.output


def test_unknown_command_suggests_alias():
    result = CliRunner().invoke(make_cli(), ["dle"])
    assert result.exit_code == 2
    assert "No such command 'dle'." in result.output
    assert "Did you mean 'del'?" in result.output


def test_alias_conflicting_with_command_name_raises():
    cli = make_cli()
    with pytest.raises(ValueError, match="'list'"):
        cli.add_command(click.Command("show", aliases=["list"]))


def test_alias_conflicting_with_other_alias_raises():
    cli = make_cli()
    with pytest.raises(ValueError, match="'rm'"):
        cli.add_command(click.Command("purge", aliases=["rm"]))


def test_command_name_conflicting_with_alias_raises():
    cli = make_cli()
    with pytest.raises(ValueError, match="'del'"):
        cli.add_command(click.Command("del"))


def test_invalid_alias_definitions():
    with pytest.raises(TypeError):
        click.Command("remove", aliases="rm")
    with pytest.raises(ValueError):
        click.Command("remove", aliases=["remove"])
    with pytest.raises(ValueError):
        click.Command("remove", aliases=["rm", "rm"])
    with pytest.raises(ValueError):
        click.Command("remove", aliases=[""])


def test_reregistering_command_replaces_its_aliases():
    cli = make_cli()
    cli.add_command(click.Command("remove", aliases=["erase"]), "remove")
    ctx = click.Context(cli)
    assert cli.get_command(ctx, "erase") is not None
    assert cli.get_command(ctx, "rm") is None


def test_aliases_from_group_constructor_sequence():
    a = click.Command("alpha", aliases=["a"], callback=lambda: click.echo("ALPHA"))
    grp = click.Group("g", commands=[a])
    result = CliRunner().invoke(grp, ["a"])
    assert result.exit_code == 0
    assert result.output == "ALPHA\n"


def test_hidden_command_alias_still_invokable_but_not_listed():
    @click.group()
    def cli():
        pass

    @cli.command("secret", aliases=["s"], hidden=True)
    def secret():
        click.echo("shh")

    runner = CliRunner()
    assert runner.invoke(cli, ["s"]).output == "shh\n"
    assert "secret" not in runner.invoke(cli, ["--help"]).output


def test_alias_with_token_normalize_func():
    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command("remove", aliases=["rm"])
    def remove():
        click.echo(click.get_current_context().info_name)

    result = CliRunner().invoke(cli, ["RM"])
    assert result.exit_code == 0
    assert result.output == "remove\n"


def test_shell_completion_offers_only_canonical_names():
    from click.shell_completion import ShellComplete

    comp = ShellComplete(make_cli(), {}, "cli", "_CLI_COMPLETE")
    values = [c.value for c in comp.get_completions([], "")]
    assert values == ["list", "remove"]


def test_nested_group_alias():
    @click.group()
    def cli():
        pass

    @cli.group("database", aliases=["db"])
    def database():
        pass

    @database.command("migrate", aliases=["mig"])
    def migrate():
        click.echo("migrated")

    result = CliRunner().invoke(cli, ["db", "mig"])
    assert result.exit_code == 0
    assert result.output == "migrated\n"


def test_command_collection_resolves_source_aliases():
    @click.group()
    def source():
        pass

    @source.command("status", aliases=["st"])
    def status():
        ctx = click.get_current_context()
        click.echo(f"{ctx.info_name}:{ctx.parent.invoked_subcommand}")

    collection = click.CommandCollection(sources=[source])
    result = CliRunner().invoke(collection, ["st"])
    assert result.exit_code == 0, result.output
    assert result.output == "status:status\n"
