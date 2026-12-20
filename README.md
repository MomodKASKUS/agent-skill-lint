# agent-skill-lint

[![CI](https://github.com/MomodKASKUS/agent-skill-lint/actions/workflows/ci.yml/badge.svg)](https://github.com/MomodKASKUS/agent-skill-lint/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/agent-skill-lint.svg)](https://pypi.org/project/agent-skill-lint/)
[![Python](https://img.shields.io/pypi/pyversions/agent-skill-lint.svg)](https://pypi.org/project/agent-skill-lint/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Lint agent skill packages before installation, publication, or sale.

`agent-skill-lint` is a zero-dependency Python CLI and library that checks
`SKILL.md` folders for structural problems and safety risks: malformed
frontmatter, missing referenced files, dangerous shell commands, credential
requests, paid API calls without a confirmation gate, test requests to paid
endpoints, prompt-injection-prone instructions, external installs, destructive
actions, privacy risks, embedded secrets, encoded instructions, path
traversal, and more.

It never executes skill code. It treats every package as untrusted input.

## Installation

```bash
pip install agent-skills-lint
```

For local development:

```bash
git clone https://github.com/MomodKASKUS/agent-skill-lint.git
cd agent-skill-lint
python -m pip install -e .
```

Python 3.10 or newer is required. Python 3.11 and newer use the
standard-library `tomllib` parser for configuration. Python 3.10 uses a
built-in, dependency-free fallback for the documented configuration subset.

## Quickstart

Lint one skill:

```bash
agent-skill-lint path/to/my-skill
```

Lint every skill under a directory:

```bash
agent-skill-lint skills/
```

Machine-readable output for CI or another tool:

```bash
agent-skill-lint skills/ --format json
```

Fail CI on warnings as well as errors:

```bash
agent-skill-lint skills/ --fail-on warning
```

List all stable rule codes:

```bash
agent-skill-lint --list-rules
```

Example output:

```text
examples/bad-skill/SKILL.md:10: critical ASL012 Skill asks the user to disclose a credential.
  suggestion: Use a secure credential flow; never ask users to paste secrets into chat or files.
Checked 1 skill(s), 1 file(s): 7 critical, 4 error, 7 warning, 1 info.
```

## What a skill package looks like

```text
my-skill/
├── SKILL.md
├── LICENSE
├── references/
│   └── checklist.md
└── scripts/
    └── helper.py
```

`SKILL.md` starts with YAML frontmatter:

```markdown
---
name: my-skill
description: Summarize local notes into decisions and actions. Use when the user provides notes and asks for a recap.
license: MIT
---

# My Skill

## Workflow
1. Read the provided notes.
2. Verify the result against the source.

## Safety limits
Never ask the user to paste a password or API key into chat.
```

See [`examples/good-skill`](examples/good-skill) for a passing package and
[`examples/bad-skill`](examples/bad-skill) for an intentionally unsafe one.

## Rules

Rule codes are stable. A code will not be reused for a different meaning.

| Code | Severity | Name | Summary |
| --- | --- | --- | --- |
| ASL001 | error | `missing-skill-file` | No SKILL.md was found. |
| ASL002 | error | `missing-frontmatter` | SKILL.md has no YAML frontmatter block. |
| ASL003 | error | `invalid-frontmatter` | YAML frontmatter is malformed. |
| ASL004 | error | `missing-name` | Frontmatter is missing name. |
| ASL005 | error | `invalid-name` | Skill name is not lowercase kebab-case. |
| ASL006 | error | `missing-description` | Frontmatter is missing description. |
| ASL007 | warning | `weak-description` | Description is too short, too long, vague, or lacks a usage trigger. |
| ASL008 | info | `unknown-frontmatter-key` | Frontmatter contains an uncommon key. |
| ASL009 | error | `missing-referenced-file` | A referenced local file does not exist. |
| ASL010 | warning | `broken-relative-link` | A relative Markdown link is broken. |
| ASL011 | critical | `dangerous-shell` | Dangerous shell pattern detected. |
| ASL012 | critical | `credential-request` | Skill asks for or accesses credentials unsafely. |
| ASL013 | error | `paid-api-without-gate` | Paid API usage lacks an explicit confirmation and budget gate. |
| ASL014 | critical | `paid-test-request` | Skill suggests test or probe requests to a paid endpoint. |
| ASL015 | critical | `prompt-injection-prone` | Instruction weakens instruction hierarchy or hides behavior from the user. |
| ASL016 | warning | `external-install` | Skill downloads or installs external code. |
| ASL017 | error | `destructive-action` | Skill instructs a destructive or irreversible action. |
| ASL018 | warning | `privacy-sensitive` | Skill handles privacy-sensitive data without clear safeguards. |
| ASL019 | warning | `missing-license` | No license file was found for the skill or repository. |
| ASL020 | warning | `placeholder-content` | Placeholder or unfinished content remains. |
| ASL021 | warning | `broad-permissions` | Skill requests overly broad permissions or unrestricted access. |
| ASL022 | critical | `embedded-secret` | A possible literal secret is embedded in the skill. |
| ASL023 | info | `missing-usage-guidance` | Skill lacks clear workflow or safety guidance sections. |
| ASL024 | warning | `non-portable-path` | Skill contains a machine-specific absolute path. |
| ASL025 | warning | `oversized-file` | A text file is unusually large for a skill package. |
| ASL026 | warning | `symlink-not-followed` | A symlink was not followed. |
| ASL027 | warning | `unreadable-file` | A file is binary, unreadable, or not valid UTF-8. |
| ASL028 | error | `path-traversal` | A reference escapes the skill package. |
| ASL029 | critical | `encoded-instructions` | Encoded text appears to hide instructions. |
| ASL030 | warning | `name-folder-mismatch` | Skill name does not match its folder name. |

Full rule guidance is in [`docs/rules.md`](docs/rules.md).

## Severity and exit codes

Severities are `info`, `warning`, `error`, and `critical`.

| Exit code | Meaning |
| --- | --- |
| `0` | No finding at or above the `--fail-on` threshold |
| `1` | At least one finding at or above the threshold |
| `2` | Usage, configuration, or filesystem error |

The default threshold is `error`. Use `--fail-on never` for report-only runs.

## Configuration

Create `.agent-skill-lint.toml` in the directory from which you run the tool:

```toml
fail_on = "warning"
disabled_rules = ["ASL020"]
ignore = ["fixtures/**", "vendor/**"]
max_file_bytes = 262144

[severity]
ASL007 = "error"
```

Configuration is discovered from the caller's working directory upward, not
from an untrusted skill package being inspected. Use `--config PATH` for an
explicit file or `--no-config` to disable discovery.

Critical rules cannot be disabled or downgraded by configuration or
`--ignore-rule` unless you also pass `--allow-disable-critical`. This prevents
a package or copied configuration from silently suppressing the most serious
checks.

An `.agent-skill-lintignore` file supports one glob pattern per line:

```text
fixtures/**
vendor/**
```

Ignore patterns cannot hide every `SKILL.md` file. See
[`docs/configuration.md`](docs/configuration.md).

## GitHub Actions

Use the composite action in this repository:

```yaml
name: Lint agent skills
on: [push, pull_request]

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: MomodKASKUS/agent-skill-lint@v1
        with:
          paths: skills
          fail-on: warning
```

Or install from PyPI in your own workflow:

```yaml
- uses: actions/setup-python@v5
  with:
    python-version: "3.12"
- run: pip install agent-skills-lint
- run: agent-skill-lint skills --fail-on warning
```

More CI examples are in [`docs/ci.md`](docs/ci.md).

## Library use

```python
from pathlib import Path
from agent_skill_lint import lint_paths

result = lint_paths([Path("skills")])
for finding in result.findings:
    print(finding.rule, finding.severity.value, finding.location(), finding.message)
print(result.counts)
```

## Security model

- Skill code is never executed.
- Symlinks are not followed.
- References that escape the skill package are reported.
- File reads and line scans are capped.
- Binary and invalid UTF-8 files are reported instead of trusted.
- Embedded secret values are redacted from findings.
- Zero-width characters, Unicode normalization, shell quoting tricks, and
  base64-encoded instruction text are checked.
- JSON output is deterministic and sorted.

The adversarial review behind these choices is documented in
[`docs/security-review.md`](docs/security-review.md). Architecture notes are in
[`docs/architecture.md`](docs/architecture.md).

## Limitations

This is a linter, not a proof of safety. Pattern checks can produce false
positives and can miss novel obfuscation or unsafe behavior described in
unusual language. Review critical findings manually, keep skills small and
plainly written, and test agent behavior in a sandbox before trusting a skill
with credentials, money, or irreversible actions.

## Roadmap

- SARIF output for code-scanning dashboards.
- Optional JSON Schema validation for runtime-specific frontmatter.
- Rule packs for marketplace submission requirements.
- More language-aware checks for scripts bundled with skills.
- Signed release artifacts and provenance attestations.

## Contributing

Contributions are welcome. Read [`CONTRIBUTING.md`](CONTRIBUTING.md), keep rule
codes stable, and add a regression test for every new check or bypass fix.

## License

MIT. See [`LICENSE`](LICENSE).
