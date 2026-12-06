# Let options declare `requires` and `conflicts_with` constraints

The repository in `/app` is Click, the Python library for building command line interfaces. A very common need is "`--json` and `--csv` cannot be used together" or "`--password` only makes sense together with `--user`". Today every application writes this check by hand in its callback. Add declarative support for it on options.

## Public API

- `click.Option` (and so `@click.option`) accepts two new keyword arguments:
  - `requires`: a sequence of parameter names that must also be explicitly provided whenever this option is explicitly provided;
  - `conflicts_with`: a sequence of parameter names that must not be explicitly provided together with this option.
- They are stored as lists on the new attributes `Option.requires` and `Option.conflicts_with`. Both default to an empty list.
- Names refer to the parameter `name` (the Python identifier the value is passed as), not to the option flags. For example `@click.option("--json", "as_json", ..., conflicts_with=["as_csv"])`. A name may refer to an option or to an argument of the same command.

## Definition-time validation

- Passing a plain string instead of a sequence to either argument raises `TypeError`, and so does a sequence containing anything other than non-empty strings.
- An option that lists its own name in `requires` or `conflicts_with` raises `ValueError`.
- When a `click.Command` (or `Group`) is created, every name referenced by any of its options must match the name of one of the command's parameters. Otherwise raise `ValueError` whose message contains the unknown name in quotes (for example `'nope'`).

## What "explicitly provided" means

A parameter counts as explicitly provided when its value came from the command line or from an environment variable, that is when `ctx.get_parameter_source(name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`. Values from defaults or from `default_map` do not count, neither for triggering a constraint nor for satisfying `requires`. A flag that is explicitly given in its "off" form (for example `--no-color`) is still explicitly provided.

## Enforcement

- Constraints are checked when a command parses its arguments, after every parameter has been processed and after the existing "unexpected extra arguments" check. This means errors that Click already reports (an invalid value, a missing required parameter, extra arguments) take priority over constraint errors.
- Options are checked in the order they appear in the command's `params`. Only options that are themselves explicitly provided are checked. For each such option, first each name in `conflicts_with` is checked in the listed order, then each name in `requires` in the listed order. The first violation found is raised.
- A violation raises `click.UsageError` with the command's context, so the user sees the usage line and exit code 2. The messages are exactly:
  - `{option} cannot be used together with {other}.`
  - `{option} requires {other}.`

  where `{option}` and `{other}` are rendered with each parameter's `get_error_hint(ctx)`, the same way Click names parameters in its other error messages. Examples: `Error: '--json' cannot be used together with '--csv'.`, `Error: '--password' requires '--user'.`, and for an optional argument named `source`, `'--output' requires '[SOURCE]'.`
- The check is symmetric in effect: if `--json` declares `conflicts_with=["as_csv"]`, passing `--csv --json` fails with the same message as `--json --csv`.
- Constraints are not enforced during resilient parsing (shell completion), and `--help` keeps working even when the other options on the line would violate a constraint.
- Constraints also apply to subcommands inside groups. The usage line in the error belongs to the subcommand (`Usage: cli build [OPTIONS]`).

Existing behaviour must not change for options that do not use the new arguments, and the existing test suite must keep passing.
