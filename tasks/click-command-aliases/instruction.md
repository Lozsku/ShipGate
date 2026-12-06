# Add command aliases to Click groups

The repository in `/app` is Click, the Python library for building command line interfaces. Users keep asking for short alternative names for subcommands, the way `git` users expect `rm` for `remove` or `ls` for `list`. Today the only workaround is to register the same command object twice, which also shows it twice in `--help`.

Add first-class support for command aliases.

## Defining aliases

- `click.Command` (and therefore `click.Group`) accepts a new keyword argument `aliases`, a sequence of strings. It is stored as a list on the new attribute `Command.aliases`. When it is not given the attribute is an empty list.
- Because the decorators forward keyword arguments, all of these must work: `@click.command(aliases=[...])`, `@click.group(aliases=[...])`, `@some_group.command("name", aliases=[...])` and `@some_group.group("name", aliases=[...])`.
- Invalid definitions raise at construction time:
  - a plain string instead of a sequence (`aliases="rm"`) raises `TypeError`;
  - an empty-string alias, an alias equal to the command's own name, or the same alias listed twice raises `ValueError`.

## Registering aliases on a group

- When a command is added to a `Group` (via `add_command`, the `Group.command`/`Group.group` decorators, or the `commands=` argument of the `Group` constructor, whether a list or a dict), each of its aliases is registered on that group and points to the name the command was registered under.
- Store the mapping on the group as a dict attribute `Group.command_aliases` (alias to registered command name).
- `Group.list_commands` keeps returning only the registered command names. Aliases are never listed there.
- Conflicts raise `ValueError` and the error message must contain the conflicting name in quotes (for example `'rm'`):
  - an alias that equals the name of another registered command;
  - an alias that is already registered for a different command;
  - registering a command whose name equals an alias that is already registered.
- Registering a new command under a name that is already taken replaces the old command, as it does today. The old command's aliases are removed at the same time, so they no longer resolve.

## Resolving and invoking

- `Group.get_command(ctx, name)` returns the command when `name` is either a registered name or an alias, and `None` otherwise.
- Invoking a subcommand through an alias behaves exactly like invoking it by its registered name. In particular the canonical (registered) name is what Click reports: the sub-context's `info_name`, the parent's `ctx.invoked_subcommand`, and the usage line (`Usage: cli remove [OPTIONS] ...` even when the user typed `cli rm`).
- Alias lookup must also work together with `token_normalize_func` (for example a group with `context_settings={"token_normalize_func": str.lower}` must accept `RM` for the alias `rm`).
- Aliases work for nested groups too (`cli db mig` where `db` is an alias of a group and `mig` an alias of one of its commands).
- Hidden commands can still be invoked through their aliases.
- A `click.CommandCollection` resolves aliases defined on its source groups, and invoking through such an alias also reports the canonical command name.

## Help output and errors

- In the "Commands" section of a group's help, a command that has aliases is shown as its name followed by its aliases in parentheses, separated by a comma and a space, for example:

  ```
  Commands:
    list              List items.
    remove (rm, del)  Remove an item.
  ```

  Column alignment must account for the longer label. Hidden commands stay hidden.
- When the user types an unknown subcommand, the "Did you mean ...?" suggestions must consider aliases as well as command names. For example typing `dle` when `del` is an alias produces `Error: No such command 'dle'. Did you mean 'del'?`.
- Shell completion of subcommand names keeps offering only the registered command names, not the aliases.

Existing behaviour that does not involve aliases must not change, and the existing test suite must keep passing.
