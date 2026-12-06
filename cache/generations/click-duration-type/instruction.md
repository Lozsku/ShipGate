# Add a `Duration` parameter type to Click

The repository in `/app` is Click, the Python library for building command line interfaces. Many CLIs take timeouts, intervals or retention periods, and every project ends up writing its own parser for strings like `90s` or `1h30m`. Add a built-in parameter type for this.

## Public API

- Add a new class `Duration` to `click.types` and export it from the top-level package so that `click.Duration` works.
- It is a `click.ParamType` subclass whose converted values are `datetime.timedelta` objects.
- Constructor: `Duration(min: timedelta | None = None, max: timedelta | None = None)`. Both bounds are optional and inclusive. If both are given and `min > max`, raise `ValueError`.
- `name` is `"duration"`, so the default metavar in help output is `DURATION` (for example `--timeout DURATION`).
- `repr(Duration(...))` is `"Duration"`.
- `to_info_dict()` returns the usual base keys (`param_type` is `"Duration"`, `name` is `"duration"`) plus `"min"` and `"max"`, each the bound expressed as total seconds (a float) or `None` when unset.

## Accepted input

String values are parsed with these rules:

- Leading and trailing whitespace is ignored. An empty (or whitespace-only) string is invalid.
- A plain non-negative number with no unit is a number of seconds: `"90"` is 90 seconds, `"1.5"` is 1.5 seconds.
- Otherwise the string is one or more segments written together with no spaces, each segment being a number followed by a unit. A number is digits with an optional fractional part (`1`, `1.5`; not `1.` and not `1e3`). Units are:
  - `w` weeks, `d` days, `h` hours, `m` minutes, `s` seconds, `ms` milliseconds.
- Units are case-insensitive (`1H30M` equals `1h30m`).
- Units must appear from the largest to the smallest, and each unit at most once. `1h30m` and `1w2d3h4m5s6ms` are valid. `30m1h` and `1h1h` are invalid.
- Anything else is invalid, including spaces between segments (`1h 30m`), unknown units (`10x`), a unit with no number (`h`), negative values (`-5s`) and trailing garbage (`5mss`).
- The value is the sum of the segments (`1.5h` is 90 minutes).

Non-string values:

- A `timedelta` is accepted as is (bounds still apply).
- An `int` or `float` is a number of seconds. Negative numbers, `bool` values, infinities and NaN are invalid.
- Any other type (for example `None` or a list) is invalid.
- Values too large to be represented as a `timedelta` (for example `"999999999999w"`) are reported as invalid, not as an unhandled exception.

## Errors

Invalid input fails through the normal `ParamType.fail` mechanism (raising `click.BadParameter`, exit code 2 on the command line), with these exact messages, where `{value!r}` is the `repr` of the value that was passed in and the bound is rendered with `str()` of the `timedelta`:

- `{value!r} is not a valid duration.` for anything that cannot be parsed, for example `'soon' is not a valid duration.`
- `{value!r} is below the minimum duration of {min}.` for example `'500ms' is below the minimum duration of 0:00:01.`
- `{value!r} is above the maximum duration of {max}.` for example `'5m1s' is above the maximum duration of 0:05:00.`

On the command line Click's usual prefix applies, for example `Error: Invalid value for '--timeout': 'soon' is not a valid duration.`

## Integration

The type must work everywhere a Click type works: options and arguments, string defaults (`default="1m30s"`), `multiple=True`, and values coming from environment variables (with `multiple=True`, an environment value such as `"1m 2s"` is split on whitespace as for any other type).

Existing behaviour must not change, and the existing test suite must keep passing.
