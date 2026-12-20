"""Allow ``python -m agent_skill_lint``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
