# Architecture

`agent-skill-lint` is intentionally small and dependency-free.

## Modules

- `models.py` defines severities, rules, findings, and aggregate results.
- `rules.py` is the stable rule registry. Codes are never reused.
- `config.py` validates TOML configuration and ignore patterns.
- `linter.py` discovers skills, parses frontmatter, scans package text, and
  checks references without executing skill code.
- `cli.py` owns argument parsing, output formatting, and exit codes.

## Data flow

1. Resolve requested paths and discover `SKILL.md` files recursively.
2. Refuse symlinked targets and do not follow symlinked directories or files.
3. Parse a deliberately small YAML subset with size and feature limits.
4. Scan bounded UTF-8 text after Unicode and shell-obfuscation normalization.
5. Check local references stay inside the skill package.
6. Sort findings deterministically and render human or JSON output.

## Design principles

- Treat packages as untrusted input.
- Prefer explainable rules over opaque scoring.
- Keep critical checks hard to disable accidentally.
- Redact secret values from all output.
- Make CI behavior deterministic: stable codes, sorted findings, clear exits.
- Avoid runtime dependencies so installation and auditing stay simple.

## Extension points

New rules should be added to `rules.py`, implemented in `linter.py`, covered by
positive and false-positive tests, and documented in `docs/rules.md`. A future
SARIF renderer can consume `LintResult` without changing rule logic.
