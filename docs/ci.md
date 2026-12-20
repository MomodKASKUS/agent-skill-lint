# CI usage

## Composite GitHub Action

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

Inputs:

| Input | Default | Meaning |
| --- | --- | --- |
| `paths` | `.` | Space-separated skill folders or parent directories |
| `fail-on` | `error` | `info`, `warning`, `error`, `critical`, or `never` |
| `format` | `human` | `human` or `json` |
| `config` | empty | Optional config path |

## PyPI in any CI system

```bash
python -m pip install agent-skills-lint
agent-skill-lint skills --fail-on warning --format json > agent-skill-lint.json
```

The command exits with status `1` when findings reach the threshold and `2`
for usage, configuration, or filesystem errors.

## Marketplace gate example

```bash
agent-skill-lint submitted-skill --no-config --fail-on warning
```

`--no-config` is recommended when linting third-party submissions so their
configuration cannot weaken the gate.
