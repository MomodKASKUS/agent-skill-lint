"""Configuration loading for agent-skill-lint."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11
    tomllib = None  # type: ignore[assignment]

from .models import Severity
from .rules import RULES

CONFIG_NAME = ".agent-skill-lint.toml"
IGNORE_NAME = ".agent-skill-lintignore"
DEFAULT_IGNORES = (
    ".git/**",
    ".hg/**",
    ".svn/**",
    ".venv/**",
    "venv/**",
    "__pycache__/**",
    "node_modules/**",
    "dist/**",
    "build/**",
    "*.egg-info/**",
)


class ConfigError(ValueError):
    """Raised when a configuration file is invalid."""


@dataclass
class LintConfig:
    disabled_rules: set[str] = field(default_factory=set)
    severity_overrides: dict[str, Severity] = field(default_factory=dict)
    ignore_patterns: list[str] = field(default_factory=lambda: list(DEFAULT_IGNORES))
    fail_on: Severity | None = Severity.ERROR
    max_file_bytes: int = 262_144
    allow_disable_critical: bool = False

    def is_ignored(self, path: Path, root: Path) -> bool:
        try:
            relative = path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            relative = path.as_posix()
        candidates = {relative, path.name, f"./{relative}"}
        return any(
            fnmatch.fnmatch(candidate, pattern) or fnmatch.fnmatch(candidate, pattern.rstrip("/"))
            for pattern in self.ignore_patterns
            for candidate in candidates
        )


def _string_list(value: Any, key: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"{key} must be an array of strings")
    return value


def _validate_rules(codes: list[str], key: str) -> None:
    unknown = sorted(set(codes) - RULES.keys())
    if unknown:
        raise ConfigError(f"unknown rule code(s) in {key}: {', '.join(unknown)}")


def load_config(
    start: Path,
    explicit: Path | None = None,
    *,
    allow_disable_critical: bool = False,
) -> LintConfig:
    """Load config from an explicit path or by walking upward from ``start``."""

    config = LintConfig(allow_disable_critical=allow_disable_critical)
    config_path = explicit
    if config_path is None:
        current = start.resolve() if start.exists() else Path.cwd()
        if current.is_file():
            current = current.parent
        for directory in (current, *current.parents):
            candidate = directory / CONFIG_NAME
            if candidate.is_file():
                config_path = candidate
                break
            ignore_file = directory / IGNORE_NAME
            if ignore_file.is_file():
                config.ignore_patterns.extend(_read_ignore_file(ignore_file))
                break

    if config_path is None:
        return config
    if not config_path.is_file():
        raise ConfigError(f"config file does not exist: {config_path}")
    if tomllib is None:
        raise ConfigError("TOML config requires Python 3.11 or newer")

    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"could not read config {config_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigError("config must be a TOML table")
    tool = data.get("tool", {})
    if not isinstance(tool, dict):
        raise ConfigError("tool must be a TOML table")
    section = tool.get("agent-skill-lint", data)
    if not isinstance(section, dict):
        raise ConfigError("agent-skill-lint config must be a TOML table")
    allowed_keys = {"disabled_rules", "ignore", "fail_on", "max_file_bytes", "severity"}
    unknown_keys = sorted(set(section) - allowed_keys)
    if unknown_keys:
        raise ConfigError(f"unknown config key(s): {', '.join(unknown_keys)}")

    disabled = [code.upper() for code in _string_list(section.get("disabled_rules"), "disabled_rules")]
    _validate_rules(disabled, "disabled_rules")
    critical_disabled = [code for code in disabled if RULES[code].severity.value == "critical"]
    if critical_disabled and not config.allow_disable_critical:
        raise ConfigError(
            "config cannot disable critical rule(s) without --allow-disable-critical: "
            + ", ".join(critical_disabled)
        )
    config.disabled_rules.update(disabled)

    ignores = _string_list(section.get("ignore"), "ignore")
    if len(ignores) > 200:
        raise ConfigError("ignore supports at most 200 patterns")
    for pattern in ignores:
        if pattern.startswith(("/", "~")) or ".." in Path(pattern).parts:
            raise ConfigError(f"unsafe ignore pattern: {pattern}")
        if pattern in {"*", "**", "**/*", "SKILL.md", "**/SKILL.md"}:
            raise ConfigError(f"ignore pattern would hide skill files: {pattern}")
    config.ignore_patterns.extend(ignores)

    fail_on = section.get("fail_on")
    if fail_on is not None:
        if not isinstance(fail_on, str):
            raise ConfigError("fail_on must be a string")
        config.fail_on = None if fail_on.lower() == "never" else Severity.parse(fail_on)

    max_file_bytes = section.get("max_file_bytes")
    if max_file_bytes is not None:
        if isinstance(max_file_bytes, bool) or not isinstance(max_file_bytes, int) or not 1024 <= max_file_bytes <= 4_194_304:
            raise ConfigError("max_file_bytes must be an integer between 1024 and 4194304")
        config.max_file_bytes = max_file_bytes

    overrides = section.get("severity", {})
    if not isinstance(overrides, dict):
        raise ConfigError("severity must be a TOML table")
    _validate_rules([code.upper() for code in overrides], "severity")
    for code, severity in overrides.items():
        if not isinstance(severity, str):
            raise ConfigError(f"severity.{code} must be a string")
        parsed_severity = Severity.parse(severity)
        if (
            RULES[code.upper()].severity.value == "critical"
            and parsed_severity.rank < RULES[code.upper()].severity.rank
            and not config.allow_disable_critical
        ):
            raise ConfigError(
                f"config cannot downgrade critical rule {code.upper()} without --allow-disable-critical"
            )
        config.severity_overrides[code.upper()] = parsed_severity

    ignore_file = config_path.parent / IGNORE_NAME
    if ignore_file.is_file():
        config.ignore_patterns.extend(_read_ignore_file(ignore_file))
    return config


def _read_ignore_file(path: Path) -> list[str]:
    patterns: list[str] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#"):
            patterns.append(line)
    return patterns
