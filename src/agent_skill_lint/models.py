"""Core data models for agent-skill-lint."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class Severity(str, Enum):
    """Finding severity, ordered from least to most serious."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return {"info": 10, "warning": 20, "error": 30, "critical": 40}[self.value]

    @classmethod
    def parse(cls, value: str) -> "Severity":
        try:
            return cls(value.strip().lower())
        except ValueError as exc:
            choices = ", ".join(item.value for item in cls)
            raise ValueError(f"invalid severity {value!r}; expected one of: {choices}") from exc


@dataclass(frozen=True)
class Rule:
    code: str
    name: str
    severity: Severity
    summary: str
    suggestion: str


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: Severity
    message: str
    path: str
    line: int | None = None
    suggestion: str = ""
    skill: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["severity"] = self.severity.value
        return data

    def location(self) -> str:
        return f"{self.path}:{self.line}" if self.line else self.path


@dataclass
class LintResult:
    findings: list[Finding] = field(default_factory=list)
    skills_checked: int = 0
    files_checked: int = 0

    @property
    def counts(self) -> dict[str, int]:
        result = {severity.value: 0 for severity in Severity}
        for finding in self.findings:
            result[finding.severity.value] += 1
        return result

    def exit_code(self, fail_on: Severity | None = Severity.ERROR) -> int:
        if fail_on is None:
            return 0
        return int(any(item.severity.rank >= fail_on.rank for item in self.findings))

    def to_dict(self) -> dict[str, Any]:
        return {
            "skills_checked": self.skills_checked,
            "files_checked": self.files_checked,
            "summary": self.counts,
            "findings": [finding.to_dict() for finding in self.findings],
        }


@dataclass(frozen=True)
class SkillDocument:
    root: Path
    skill_file: Path
    text: str
    frontmatter: dict[str, Any]
    frontmatter_lines: dict[str, int]
    body_start_line: int
    parse_errors: tuple[tuple[int, str], ...] = ()
