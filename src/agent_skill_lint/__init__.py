"""Lint agent skill packages before installation, publication, or sale."""

from .config import LintConfig, load_config
from .linter import Linter, lint_paths
from .models import Finding, LintResult, Rule, Severity
from .rules import RULES

__version__ = "0.1.0"

__all__ = [
    "Finding",
    "LintConfig",
    "LintResult",
    "Linter",
    "RULES",
    "Rule",
    "Severity",
    "__version__",
    "lint_paths",
    "load_config",
]
