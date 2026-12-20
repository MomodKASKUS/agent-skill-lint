# Configuration

## Discovery

Without `--config`, the tool searches the caller's current working directory
and its parents for `.agent-skill-lint.toml`. It deliberately does not load
configuration from an untrusted skill package being inspected.

Use `--no-config` for a clean run.

## Example

```toml
fail_on = "warning"
disabled_rules = ["ASL020"]
ignore = ["fixtures/**", "vendor/**"]
max_file_bytes = 262144

[severity]
ASL007 = "error"
ASL023 = "warning"
```

The same settings may be placed under `[tool.agent-skill-lint]` in
`pyproject.toml`, but that file must be passed explicitly with `--config`
unless it is named `.agent-skill-lint.toml`.

## Options

| Option | Type | Meaning |
| --- | --- | --- |
| `fail_on` | string | `info`, `warning`, `error`, `critical`, or `never` |
| `disabled_rules` | string array | Rule codes to disable |
| `ignore` | string array | Glob patterns to skip, maximum 200 |
| `max_file_bytes` | integer | Per-file scan cap, 1024 to 4194304 |
| `severity` | table | Per-rule severity overrides |

Unknown keys are rejected so typos do not silently change behavior.

Python 3.11 and newer parse configuration with the standard-library
`tomllib` module. Python 3.10 uses a built-in fallback parser for the format
shown above, including comments, strings, integer values, string arrays,
inline tables, dotted keys, `[severity]`, and `[tool.agent-skill-lint]`.
The fallback deliberately rejects unsupported TOML values such as dates,
floats, arrays of tables, and multiline strings rather than guessing. No
third-party dependency is required on either version.

## Critical-rule protection

Configuration and `--ignore-rule` cannot disable or downgrade a critical rule
unless `--allow-disable-critical` is also supplied on the command line. This
keeps copied or malicious configuration from suppressing the most serious
findings without an explicit operator decision.

## Ignore files

`.agent-skill-lintignore` contains one glob pattern per line. Blank lines and
lines beginning with `#` are ignored.

Patterns that would hide every skill file, such as `**` or `**/SKILL.md`, are
rejected. Absolute patterns and parent-directory traversal are also rejected.
