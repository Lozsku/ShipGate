# Group options into named sections in `--help`

The repository in `/app` is Click, the Python library for building command line interfaces. Commands with many options produce a long, flat "Options:" list that is hard to scan. Add a way to group options under their own headings in the help page.

## Public API

- `click.Option` (and so `@click.option`) accepts a new keyword argument `help_section`, a string naming the heading the option is listed under. It is stored on the new attribute `Option.help_section` and defaults to `None`.
- Leading and trailing whitespace is stripped from the value (`"  Network "` is stored as `"Network"`).
- A value that is not a string, or that is empty or only whitespace, raises `ValueError`.
- Arguments are not affected. `help_section` is only an option feature.

## Help output

`Command.format_options` changes as follows:

- Options without a section are listed first under the existing `Options:` heading, exactly as today. This includes the automatic `--help` option.
- An option whose section is exactly `Options` is treated like an option without a section, so the default heading never appears twice.
- Every other section gets its own heading, which is the section text followed by a colon (for example `Network:`), formatted with the same section and definition-list helpers Click uses for `Options:`. The options inside a section keep their declaration order.
- Sections are written after the default `Options:` section, in the order in which each section first appears among the command's parameters.
- Each section is laid out on its own, so column alignment is computed per section.
- Hidden options are not listed. A section that contains only hidden options is not written at all, and if there are no options without a section, the `Options:` heading is not written.
- For groups, the sections come before the `Commands:` section (they are part of the options output).

Example. For this command:

```python
@click.command()
@click.option("--host", help="Server host.", help_section="Network")
@click.option("-v", "--verbose", is_flag=True, help="Be loud.")
@click.option("--port", type=int, help="Server port.", help_section="Network")
@click.option("--cache-directory", help="Where to cache.", help_section="Storage")
@click.option("--secret", hidden=True, help_section="Hidden only")
def cli(**kw):
    """Run the server."""
```

`cli --help` prints:

```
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
```

Parsing is unchanged: `help_section` only affects how help is rendered. Existing behaviour must not change for options without a section, and the existing test suite must keep passing.
