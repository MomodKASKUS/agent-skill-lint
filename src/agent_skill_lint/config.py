"""Configuration loading for agent-skill-lint."""

from __future__ import annotations

import fnmatch
import re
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


_MAX_CONFIG_BYTES = 1_048_576
_MAX_CONFIG_ENTRIES = 4_096
_MAX_CONFIG_DEPTH = 8
_MAX_ARRAY_ITEMS = 1_000
_BARE_KEY_RE = re.compile(r"[A-Za-z0-9_-]+")
_DECIMAL_INTEGER_RE = re.compile(r"[+-]?(?:0|[1-9](?:_?\d)*)\Z")
_BASED_INTEGER_RE = re.compile(
    r"0(?:x[0-9A-Fa-f](?:_?[0-9A-Fa-f])*|o[0-7](?:_?[0-7])*|b[01](?:_?[01])*)\Z"
)


class _FallbackTomlParser:
    """Parse the small, safe TOML subset used by agent-skill-lint.

    Python 3.11 and newer use :mod:`tomllib`.  This parser exists only so the
    documented configuration format also works on Python 3.10 without adding
    a dependency.  It intentionally rejects TOML features that this tool does
    not need (for example dates, floats, arrays of tables, and multiline
    strings) instead of guessing at their meaning.
    """

    def __init__(self, text: str) -> None:
        if text.startswith("\ufeff"):
            text = text[1:]
        for character in text:
            code = ord(character)
            if (code < 32 and character not in "\t\n\r") or code == 127:
                raise ConfigError("config contains a forbidden control character")
        self.text = text
        self.position = 0
        self.root: dict[str, Any] = {}
        self.current_path: tuple[str, ...] = ()
        self.explicit_tables: set[tuple[str, ...]] = set()
        self.dotted_tables: set[tuple[str, ...]] = set()
        self.inline_tables: set[tuple[str, ...]] = set()
        self.entries = 0

    def parse(self) -> dict[str, Any]:
        while True:
            self._skip_blank_lines()
            if self._at_end():
                return self.root
            if self._peek() == "[":
                self._parse_table_header()
            else:
                key = self._parse_key_path()
                self._skip_inline_space()
                self._expect("=", "expected '=' after config key")
                self._skip_inline_space()
                value = self._parse_value(depth=0)
                self._assign(self.current_path, key, value)
            self._expect_line_end()

    def _error(self, message: str) -> ConfigError:
        line = self.text.count("\n", 0, self.position) + 1
        return ConfigError(f"invalid TOML config at line {line}: {message}")

    def _at_end(self) -> bool:
        return self.position >= len(self.text)

    def _peek(self) -> str:
        return "" if self._at_end() else self.text[self.position]

    def _startswith(self, value: str) -> bool:
        return self.text.startswith(value, self.position)

    def _expect(self, value: str, message: str) -> None:
        if not self._startswith(value):
            raise self._error(message)
        self.position += len(value)

    def _skip_inline_space(self) -> None:
        while self._peek() in {" ", "\t"}:
            self.position += 1

    def _skip_comment(self) -> None:
        if self._peek() == "#":
            while not self._at_end() and self._peek() not in "\r\n":
                self.position += 1

    def _consume_newline(self) -> bool:
        if self._startswith("\r\n"):
            self.position += 2
            return True
        if self._peek() == "\n":
            self.position += 1
            return True
        return False

    def _skip_blank_lines(self) -> None:
        while True:
            self._skip_inline_space()
            self._skip_comment()
            if not self._consume_newline():
                return

    def _skip_array_space(self) -> None:
        while True:
            self._skip_inline_space()
            self._skip_comment()
            if not self._consume_newline():
                return

    def _expect_line_end(self) -> None:
        self._skip_inline_space()
        self._skip_comment()
        if self._at_end():
            return
        if not self._consume_newline():
            raise self._error("expected end of line")

    def _parse_table_header(self) -> None:
        if self._startswith("[["):
            raise self._error("arrays of tables are not supported in config")
        self.position += 1
        self._skip_inline_space()
        path = self._parse_key_path()
        self._skip_inline_space()
        self._expect("]", "expected ']' after table name")
        self._ensure_table(path, explicit=True)
        self.current_path = path

    def _parse_key_path(self) -> tuple[str, ...]:
        segments = [self._parse_key_segment()]
        while True:
            self._skip_inline_space()
            if self._peek() != ".":
                return tuple(segments)
            self.position += 1
            self._skip_inline_space()
            segments.append(self._parse_key_segment())
            if len(segments) > _MAX_CONFIG_DEPTH:
                raise self._error("config key is nested too deeply")

    def _parse_key_segment(self) -> str:
        if self._peek() in {'"', "'"}:
            segment = self._parse_string()
        else:
            match = _BARE_KEY_RE.match(self.text, self.position)
            if match is None:
                raise self._error("expected a config key")
            segment = match.group(0)
            self.position = match.end()
        if len(segment) > 128:
            raise self._error("config key has an invalid length")
        return segment

    def _table_at(self, path: tuple[str, ...]) -> dict[str, Any]:
        node = self.root
        for segment in path:
            child = node.get(segment)
            if not isinstance(child, dict):
                raise self._error(f"config table {'.'.join(path)!r} is not a table")
            node = child
        return node

    def _ensure_table(
        self, path: tuple[str, ...], *, explicit: bool = False
    ) -> dict[str, Any]:
        node = self.root
        prefix: tuple[str, ...] = ()
        for segment in path:
            prefix += (segment,)
            if prefix in self.inline_tables:
                raise self._error(f"config table {'.'.join(prefix)!r} cannot be extended")
            child = node.get(segment)
            if child is None:
                child = {}
                node[segment] = child
            elif not isinstance(child, dict):
                raise self._error(f"config key {'.'.join(prefix)!r} is not a table")
            node = child
        if explicit:
            if path in self.explicit_tables or path in self.dotted_tables:
                raise self._error(f"duplicate config table {'.'.join(path)!r}")
            self.explicit_tables.add(path)
        return node

    def _mark_inline_tables(self, path: tuple[str, ...], value: dict[str, Any]) -> None:
        self.inline_tables.add(path)
        for key, child in value.items():
            if isinstance(child, dict):
                self._mark_inline_tables(path + (key,), child)

    def _assign(
        self, base_path: tuple[str, ...], key: tuple[str, ...], value: Any
    ) -> None:
        self.entries += 1
        if self.entries > _MAX_CONFIG_ENTRIES:
            raise self._error("config contains too many entries")
        node = self._ensure_table(base_path)
        prefix = base_path
        for segment in key[:-1]:
            prefix += (segment,)
            if prefix in self.inline_tables:
                raise self._error(f"config table {'.'.join(prefix)!r} cannot be extended")
            child = node.get(segment)
            if child is None:
                child = {}
                node[segment] = child
            elif not isinstance(child, dict):
                raise self._error(f"config key {'.'.join(prefix)!r} is not a table")
            self.dotted_tables.add(prefix)
            node = child
        final_key = key[-1]
        if final_key in node:
            raise self._error(f"duplicate config key {'.'.join(base_path + key)!r}")
        node[final_key] = value
        if isinstance(value, dict):
            self._mark_inline_tables(base_path + key, value)

    def _parse_value(self, *, depth: int) -> Any:
        if depth > _MAX_CONFIG_DEPTH:
            raise self._error("config value is nested too deeply")
        character = self._peek()
        if character in {'"', "'"}:
            return self._parse_string()
        if character == "[":
            return self._parse_array(depth=depth)
        if character == "{":
            return self._parse_inline_table(depth=depth)
        return self._parse_scalar()

    def _parse_string(self) -> str:
        quote = self._peek()
        if self._startswith(quote * 3):
            raise self._error("multiline strings are not supported in config")
        self.position += 1
        characters: list[str] = []
        escapes = {
            "b": "\b",
            "t": "\t",
            "n": "\n",
            "f": "\f",
            "r": "\r",
            '"': '"',
            "\\": "\\",
        }
        while True:
            if self._at_end() or self._peek() in "\r\n":
                raise self._error("unterminated string")
            character = self.text[self.position]
            self.position += 1
            if character == quote:
                return "".join(characters)
            if quote == '"' and character == "\\":
                if self._at_end():
                    raise self._error("unterminated string escape")
                escape = self.text[self.position]
                self.position += 1
                if escape in escapes:
                    characters.append(escapes[escape])
                elif escape in {"u", "U"}:
                    width = 4 if escape == "u" else 8
                    digits = self.text[self.position : self.position + width]
                    if len(digits) != width or any(
                        digit not in "0123456789abcdefABCDEF" for digit in digits
                    ):
                        raise self._error("invalid unicode escape in string")
                    self.position += width
                    code = int(digits, 16)
                    if code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
                        raise self._error("invalid unicode escape in string")
                    decoded = chr(code)
                    if (code < 32 and decoded != "\t") or code == 127:
                        raise self._error("string contains a forbidden control character")
                    characters.append(decoded)
                else:
                    raise self._error("invalid string escape")
            else:
                characters.append(character)
            if len(characters) > 65_536:
                raise self._error("config string is too long")

    def _parse_array(self, *, depth: int) -> list[Any]:
        self.position += 1
        values: list[Any] = []
        while True:
            self._skip_array_space()
            if self._peek() == "]":
                self.position += 1
                return values
            if self._at_end():
                raise self._error("unterminated array")
            values.append(self._parse_value(depth=depth + 1))
            if len(values) > _MAX_ARRAY_ITEMS:
                raise self._error("config array contains too many items")
            self._skip_array_space()
            if self._peek() == ",":
                self.position += 1
                continue
            if self._peek() == "]":
                self.position += 1
                return values
            raise self._error("expected ',' or ']' in array")

    def _parse_inline_table(self, *, depth: int) -> dict[str, Any]:
        self.position += 1
        table: dict[str, Any] = {}
        self._skip_inline_space()
        if self._peek() == "}":
            self.position += 1
            return table
        while True:
            if self._peek() in "\r\n":
                raise self._error("inline tables must fit on one line")
            key = self._parse_key_path()
            self._skip_inline_space()
            self._expect("=", "expected '=' after inline table key")
            self._skip_inline_space()
            value = self._parse_value(depth=depth + 1)
            self._assign_inline(table, key, value)
            self._skip_inline_space()
            if self._peek() == ",":
                self.position += 1
                self._skip_inline_space()
                if self._peek() == "}":
                    raise self._error("trailing commas are not allowed in inline tables")
                continue
            if self._peek() == "}":
                self.position += 1
                return table
            raise self._error("expected ',' or '}' in inline table")

    def _assign_inline(
        self, table: dict[str, Any], key: tuple[str, ...], value: Any
    ) -> None:
        self.entries += 1
        if self.entries > _MAX_CONFIG_ENTRIES:
            raise self._error("config contains too many entries")
        node = table
        for segment in key[:-1]:
            child = node.get(segment)
            if child is None:
                child = {}
                node[segment] = child
            elif not isinstance(child, dict):
                raise self._error("inline table key conflicts with an earlier value")
            node = child
        if key[-1] in node:
            raise self._error(f"duplicate inline table key {'.'.join(key)!r}")
        node[key[-1]] = value

    def _parse_scalar(self) -> bool | int:
        start = self.position
        while not self._at_end() and self._peek() not in " \t\r\n,]}#":
            self.position += 1
        token = self.text[start : self.position]
        if token == "true":
            return True
        if token == "false":
            return False
        if len(token) > 32:
            raise self._error("config number is too long")
        if _DECIMAL_INTEGER_RE.fullmatch(token):
            return int(token.replace("_", ""), 10)
        if _BASED_INTEGER_RE.fullmatch(token):
            bases = {"x": 16, "o": 8, "b": 2}
            return int(token[2:].replace("_", ""), bases[token[1]])
        raise self._error(
            "unsupported config value; use a string, integer, boolean, array, or inline table"
        )


def _parse_toml_config(text: str) -> dict[str, Any]:
    """Parse config with tomllib when available, otherwise the safe subset."""

    if tomllib is None:
        return _FallbackTomlParser(text).parse()
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML config: {exc}") from exc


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

    try:
        if config_path.stat().st_size > _MAX_CONFIG_BYTES:
            raise ConfigError(
                f"config file is larger than {_MAX_CONFIG_BYTES} bytes: {config_path}"
            )
        data = _parse_toml_config(config_path.read_text(encoding="utf-8"))
    except ConfigError:
        raise
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"could not read config {config_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigError("config must be a TOML table")
    tool = data.get("tool", {})
    if not isinstance(tool, dict):
        raise ConfigError("tool must be a TOML table")
    if "agent-skill-lint" in tool:
        section = tool["agent-skill-lint"]
        # A pyproject.toml legitimately contains unrelated project tables.
        # In a dedicated lint config, unrelated tables are almost certainly
        # typos or copied configuration, so reject them instead of ignoring
        # a setting the operator believed was active.
        if config_path.name != "pyproject.toml":
            unknown_top_level = sorted(set(data) - {"tool"})
            unknown_tool_keys = sorted(set(tool) - {"agent-skill-lint"})
            if unknown_top_level or unknown_tool_keys:
                unknown = unknown_top_level + [f"tool.{key}" for key in unknown_tool_keys]
                raise ConfigError(f"unknown config key(s): {', '.join(unknown)}")
    else:
        section = data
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
        try:
            config.fail_on = None if fail_on.lower() == "never" else Severity.parse(fail_on)
        except ValueError as exc:
            raise ConfigError(str(exc)) from exc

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
        try:
            parsed_severity = Severity.parse(severity)
        except ValueError as exc:
            raise ConfigError(str(exc)) from exc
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
