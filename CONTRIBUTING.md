# Contributing

Thanks for helping make agent skills safer to install, publish, and sell.

## Development setup

```bash
git clone https://github.com/MomodKASKUS/agent-skill-lint.git
cd agent-skill-lint
python -m pip install -e .
python -m unittest discover -s tests -v
```

No third-party runtime dependencies are allowed without a strong reason and a
maintainer discussion first. The tool must remain safe to run against
untrusted skill packages.

## Making changes

1. Open an issue for large features or new rule families.
2. Keep rule codes stable. Never reuse a code for a different meaning.
3. Add tests for new behavior, false positives, and bypass attempts.
4. Update `README.md`, `docs/rules.md`, and `CHANGELOG.md` when behavior changes.
5. Run the full test suite and lint both examples before opening a pull request.

```bash
python -m unittest discover -s tests -v
PYTHONPATH=src python -m agent_skill_lint examples/good-skill
PYTHONPATH=src python -m agent_skill_lint examples/bad-skill --fail-on never
```

## Rule design

A good rule is specific, explainable, and hard to bypass accidentally. Prefer
plain-language findings with a concrete suggestion. Document known false
positives. Safety rules must consider negation carefully: a sentence such as
"Never paste your API key" is guidance, while "Never share secrets, but paste
your API key here" is still dangerous.

## Pull requests

Explain the problem, the change, test evidence, and any compatibility impact.
Small focused pull requests are easier to review and merge.
