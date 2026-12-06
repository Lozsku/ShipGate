# Support response files (`@file` arguments) in Click

The repository in `/app` is Click, the Python library for building command line interfaces. Tools such as compilers let users keep long argument lists in a file and pass `@args.txt` instead. This is useful for long or generated command lines and for Windows, where the command line length is limited. Add opt-in support for this to Click.

## Enabling the feature

- `click.Context` accepts a new keyword argument `response_file_prefix` (default `None`), stored on the attribute `Context.response_file_prefix`. Like other context settings it is inherited from the parent context when not given, so it can be set with `context_settings={"response_file_prefix": "@"}` on a command or group.
- When it is `None` (the default) nothing changes: a token such as `@args.txt` is passed through as a normal value.
- A prefix that is not a string, is empty, or contains whitespace raises `ValueError` when the context is created.
- Expansion happens once, for the top-level (parent-less) context, before its arguments are parsed. Arguments for subcommands of a group can therefore also come from a response file (`cli @deploy.txt` where the file contains `deploy --to prod`).

## Expansion rules

Tokens are processed from left to right:

1. A token that is exactly `--` is kept, and every token after it (from the command line or from inside a response file) is kept verbatim with no further expansion.
2. A token that starts with the prefix written twice is an escaped literal: one copy of the prefix is removed and the rest is kept as is (`@@handle` becomes `@handle`). No file is read.
3. A token that is exactly the prefix (for example `@`) is kept as a literal.
4. Any other token that starts with the prefix names a response file: the rest of the token is the path. The token is replaced, in place, by the arguments read from that file.
5. All other tokens are kept unchanged.

Reading a response file:

- The file is read as UTF-8 text and split into arguments with POSIX shell-like rules: whitespace and newlines separate arguments, single and double quotes group words, and `#` starts a comment that runs to the end of the line. Use the standard library `shlex` module for this, with comments enabled. Do not import `shlex` when `click` itself is imported (Click keeps its import-time dependencies minimal and the existing test suite checks this), so import it only when a response file is actually expanded.
- The arguments read from a file are expanded again with the same rules, so a file can include other files. A path inside a response file is relative to the directory of the file that contains it. A path on the command line is relative to the current working directory.
- Including the same file several times one after another is fine, but a file that includes itself, directly or through other files, is an error.

## Errors

All errors are raised as `click.UsageError` with the context, so the user sees the usage line and exit code 2. `{name}` below is the path as written after the prefix, shown with `repr()`:

- A file that cannot be read (missing, unreadable, not valid UTF-8): `Could not read response file {name!r}: {reason}` where `{reason}` is the operating system's error text, for example `Could not read response file 'missing.txt': No such file or directory`.
- A file whose contents cannot be split (for example an unclosed quote): `Could not parse response file {name!r}: {reason}` where `{reason}` is the error from the splitter.
- Recursive inclusion: `Response file {name!r} includes itself recursively.` where `{name}` is the name of the file whose inclusion would start the cycle again. For example with `a.txt` containing `@b.txt` and `b.txt` containing `@a.txt`, running `cli @a.txt` fails with `Response file 'a.txt' includes itself recursively.`

Existing behaviour must not change when the feature is not enabled, and the existing test suite must keep passing.
