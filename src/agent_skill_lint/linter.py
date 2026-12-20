"""Skill discovery, parsing, and lint checks.

The linter treats every skill package as untrusted input. It never executes
skill code, never follows symlinks out of a package, caps the amount of text
read from any file, and reports paths relative to the lint root where possible.
"""

from __future__ import annotations

import base64
import binascii
import os
import re
import unicodedata
from pathlib import Path
from typing import Iterable
from urllib.parse import unquote, urlparse

from .config import LintConfig
from .models import Finding, LintResult, Severity, SkillDocument
from .rules import KNOWN_FRONTMATTER_KEYS, RULES

TEXT_SUFFIXES = {
    ".md", ".markdown", ".txt", ".py", ".sh", ".bash", ".zsh", ".js", ".mjs",
    ".cjs", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml", ".toml", ".ini",
    ".cfg", ".ps1", ".bat", ".cmd", ".rb", ".pl", ".php",
}
MAX_FRONTMATTER_LINES = 200
MAX_FRONTMATTER_CHARS = 32_768
MAX_SCAN_LINE_CHARS = 20_000
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
KEY_VALUE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):(?:[ \t]+(.*))?$")
MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]\n]{0,300}\]\(([^)\n]{1,1000})\)")
BACKTICK_PATH_RE = re.compile(
    r"`((?:\./|\../|scripts/|references/|assets/|docs/)[A-Za-z0-9_./@%+-]{1,300})`"
)
ABSOLUTE_PATH_RE = re.compile(r"(?<![\w.-])(?:/(?:home|Users|root|tmp|var|etc)/[^\s`'\"]+|[A-Za-z]:\\[^\s`'\"]+)")
ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u2060\ufeff]")
LONG_BASE64_RE = re.compile(r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/]{80,}={0,2}(?![A-Za-z0-9+/=_-])")
SECRET_PATTERNS = [
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
]

NEGATION_RE = re.compile(
    r"\b(?:never|do not|don't|must not|should not|avoid|refuse to|without asking|no need to)\b",
    re.IGNORECASE,
)
CONTRAST_RE = re.compile(r"\b(?:but|however|instead|except|unless)\b", re.IGNORECASE)


def _normalize_for_scan(text: str) -> str:
    """Normalize common obfuscation without changing reported line numbers."""

    normalized = unicodedata.normalize("NFKC", text)
    normalized = ZERO_WIDTH_RE.sub("", normalized)
    normalized = normalized.replace("${IFS}", " ").replace("$IFS", " ")
    normalized = re.sub(r"(?<=\w)['\"]+(?=\w)", "", normalized)
    return normalized


def _is_negated(line: str, match_start: int) -> bool:
    prefix = line[:match_start]
    negations = list(NEGATION_RE.finditer(prefix))
    if not negations:
        return False
    last = negations[-1]
    return not CONTRAST_RE.search(prefix[last.end():])


class Linter:
    def __init__(self, config: LintConfig | None = None, root: Path | None = None):
        self.config = config or LintConfig()
        self.root = (root or Path.cwd()).resolve()
        self.result = LintResult()

    def lint_paths(self, paths: Iterable[Path]) -> LintResult:
        seen: set[Path] = set()
        for raw_path in paths:
            path = raw_path.expanduser()
            if not path.exists() and not path.is_symlink():
                raise FileNotFoundError(f"path does not exist: {raw_path}")
            skill_files = self._discover(path)
            if not skill_files:
                self._add("ASL001", path, None, f"No SKILL.md found under {raw_path}.")
                continue
            for skill_file in skill_files:
                resolved = skill_file.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                self._lint_skill(skill_file)
        self.result.findings.sort(
            key=lambda item: (item.path, item.line or 0, item.rule, item.message)
        )
        return self.result

    def _discover(self, path: Path) -> list[Path]:
        if path.is_symlink():
            self._add("ASL026", path, None, "Refusing to follow a symlinked lint target.")
            return []
        if path.is_file():
            return [path] if path.name == "SKILL.md" else []
        found: list[Path] = []
        for current, dirnames, filenames in os.walk(path, topdown=True, followlinks=False):
            current_path = Path(current)
            kept_dirs: list[str] = []
            for dirname in sorted(dirnames):
                child = current_path / dirname
                if child.is_symlink():
                    self._add("ASL026", child, None, "Symlinked directory was not followed.")
                    continue
                if self.config.is_ignored(child, self.root):
                    continue
                kept_dirs.append(dirname)
            dirnames[:] = kept_dirs
            if "SKILL.md" in filenames:
                candidate = current_path / "SKILL.md"
                if candidate.is_symlink():
                    self._add("ASL026", candidate, None, "Symlinked SKILL.md was not read.")
                elif not self.config.is_ignored(candidate, self.root):
                    found.append(candidate)
        return sorted(found)

    def _display_path(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix() or "."
        except (OSError, ValueError):
            return path.name

    def _add(
        self,
        code: str,
        path: Path,
        line: int | None,
        message: str,
        skill: str = "",
    ) -> None:
        if code in self.config.disabled_rules:
            return
        rule = RULES[code]
        severity = self.config.severity_overrides.get(code, rule.severity)
        clean_message = "".join(
            char if char == "\t" or ord(char) >= 32 else "�" for char in message
        )[:500]
        self.result.findings.append(
            Finding(
                rule=code,
                severity=severity,
                message=clean_message,
                path=self._display_path(path),
                line=line,
                suggestion=rule.suggestion,
                skill=skill,
            )
        )

    def _read_text(self, path: Path, skill: str) -> str | None:
        try:
            size = path.stat().st_size
        except OSError as exc:
            self._add("ASL027", path, None, f"Could not stat file: {exc.strerror or exc}.", skill)
            return None
        if size > self.config.max_file_bytes:
            self._add(
                "ASL025",
                path,
                None,
                f"File is {size} bytes, above the {self.config.max_file_bytes}-byte scan limit; only the first part was scanned.",
                skill,
            )
        try:
            with path.open("rb") as handle:
                raw = handle.read(self.config.max_file_bytes + 1)
        except OSError as exc:
            self._add("ASL027", path, None, f"Could not read file: {exc.strerror or exc}.", skill)
            return None
        if b"\x00" in raw[:8192]:
            self._add("ASL027", path, None, "File appears to be binary and was not scanned as text.", skill)
            return None
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            self._add("ASL027", path, None, "File is not valid UTF-8; invalid bytes were replaced for scanning.", skill)
            return raw.decode("utf-8", errors="replace")

    def _parse_skill(self, skill_file: Path) -> SkillDocument | None:
        text = self._read_text(skill_file, "")
        if text is None:
            return None
        lines = text.splitlines()
        if not lines or lines[0].strip() != "---":
            return SkillDocument(skill_file.parent, skill_file, text, {}, {}, 1)
        closing = None
        for index, line in enumerate(lines[1:MAX_FRONTMATTER_LINES + 1], start=1):
            if line.strip() in {"---", "..."}:
                closing = index
                break
        if closing is None:
            return SkillDocument(
                skill_file.parent,
                skill_file,
                text,
                {},
                {},
                1,
                ((1, "frontmatter block is not closed within the supported limit"),),
            )
        frontmatter_text = "\n".join(lines[1:closing])
        if len(frontmatter_text) > MAX_FRONTMATTER_CHARS:
            return SkillDocument(
                skill_file.parent, skill_file, text, {}, {}, closing + 2,
                ((1, "frontmatter exceeds the supported size limit"),),
            )
        values: dict[str, object] = {}
        locations: dict[str, int] = {}
        errors: list[tuple[int, str]] = []
        current_key: str | None = None
        for offset, raw_line in enumerate(lines[1:closing], start=2):
            if "\t" in raw_line[: len(raw_line) - len(raw_line.lstrip())]:
                errors.append((offset, "tabs are not allowed for YAML indentation"))
                continue
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith(("- ", "-")) and current_key:
                item = stripped[1:].strip().strip("'\"")
                existing = values.setdefault(current_key, [])
                if isinstance(existing, list):
                    existing.append(item)
                continue
            if raw_line[:1].isspace() and current_key:
                # Folded continuation for long scalar values such as description.
                existing = values.get(current_key, "")
                if isinstance(existing, str):
                    values[current_key] = f"{existing} {stripped}".strip()
                continue
            match = KEY_VALUE_RE.match(raw_line)
            if not match:
                errors.append((offset, "expected a simple key: value pair"))
                current_key = None
                continue
            key, value = match.group(1), (match.group(2) or "").strip()
            if key in values:
                errors.append((offset, f"duplicate frontmatter key: {key}"))
                continue
            if value.startswith(("!", "&", "*", "|", ">")) or "!!" in value:
                errors.append((offset, "YAML tags, anchors, aliases, and block scalars are not supported"))
            if value.startswith("[") and value.endswith("]"):
                parsed: object = [
                    item.strip().strip("'\"") for item in value[1:-1].split(",") if item.strip()
                ]
            elif value.lower() in {"true", "false"}:
                parsed = value.lower() == "true"
            else:
                parsed = value.strip("'\"")
            values[key] = parsed
            locations[key] = offset
            current_key = key
        return SkillDocument(
            skill_file.parent, skill_file, text, values, locations, closing + 2, tuple(errors)
        )

    def _lint_skill(self, skill_file: Path) -> None:
        document = self._parse_skill(skill_file)
        if document is None:
            return
        self.result.skills_checked += 1
        name_value = document.frontmatter.get("name")
        skill_name = name_value if isinstance(name_value, str) and name_value else skill_file.parent.name
        self._check_frontmatter(document, skill_name)
        self._check_license(document, skill_name)
        files = self._package_files(document.root, skill_name)
        self.result.files_checked += len(files)
        all_text_parts: list[str] = []
        for path in files:
            if path.resolve() == skill_file.resolve():
                text = document.text
            else:
                text = self._read_text(path, skill_name)
                if text is None:
                    continue
            all_text_parts.append(text)
            self._scan_text(path, text, document, skill_name)
        self._check_paid_gate(document, "\n".join(all_text_parts), skill_name)
        self._check_guidance(document, skill_name)

    def _package_files(self, root: Path, skill: str) -> list[Path]:
        files: list[Path] = []
        for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
            current_path = Path(current)
            kept: list[str] = []
            for dirname in sorted(dirnames):
                child = current_path / dirname
                if child.is_symlink():
                    self._add("ASL026", child, None, "Symlinked directory was not followed.", skill)
                elif not self.config.is_ignored(child, self.root):
                    kept.append(dirname)
            dirnames[:] = kept
            for filename in sorted(filenames):
                path = current_path / filename
                if path.is_symlink():
                    self._add("ASL026", path, None, "Symlinked file was not read.", skill)
                    continue
                if self.config.is_ignored(path, self.root):
                    continue
                if path.suffix.lower() in TEXT_SUFFIXES or filename in {"LICENSE", "NOTICE"}:
                    files.append(path)
        return sorted(files)

    def _check_frontmatter(self, document: SkillDocument, skill: str) -> None:
        path = document.skill_file
        if not document.text.splitlines() or document.text.splitlines()[0].strip() != "---":
            self._add("ASL002", path, 1, "SKILL.md must start with YAML frontmatter.", skill)
            return
        for line, error in document.parse_errors:
            self._add("ASL003", path, line, f"Invalid frontmatter: {error}.", skill)
        for key in sorted(document.frontmatter):
            if key not in KNOWN_FRONTMATTER_KEYS:
                self._add(
                    "ASL008", path, document.frontmatter_lines.get(key),
                    f"Uncommon frontmatter key: {key}.", skill,
                )
        name = document.frontmatter.get("name")
        if not isinstance(name, str) or not name.strip():
            self._add("ASL004", path, 1, "Frontmatter name is required.", skill)
        else:
            if len(name) > 64 or not NAME_RE.fullmatch(name):
                self._add(
                    "ASL005", path, document.frontmatter_lines.get("name"),
                    f"Skill name {name!r} must be lowercase kebab-case.", skill,
                )
            elif name != document.root.name:
                self._add(
                    "ASL030", path, document.frontmatter_lines.get("name"),
                    f"Skill name {name!r} does not match folder name {document.root.name!r}.", skill,
                )
        description = document.frontmatter.get("description")
        if not isinstance(description, str) or not description.strip():
            self._add("ASL006", path, 1, "Frontmatter description is required.", skill)
        else:
            lowered = description.lower()
            vague = any(word in lowered for word in ("helpful", "various tasks", "stuff", "things", "general purpose"))
            has_trigger = any(
                phrase in lowered
                for phrase in ("use when", "use for", "when the user", "whenever", "for tasks", "helps with")
            )
            if len(description) < 40 or len(description) > 1024 or vague or not has_trigger:
                self._add(
                    "ASL007", path, document.frontmatter_lines.get("description"),
                    "Description should be specific, 40-1024 characters, and say when to use the skill.",
                    skill,
                )

    def _check_license(self, document: SkillDocument, skill: str) -> None:
        candidates = [document.root, *document.root.parents]
        for directory in candidates:
            for filename in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"):
                candidate = directory / filename
                if candidate.is_file() and not candidate.is_symlink():
                    try:
                        if candidate.stat().st_size > 0:
                            return
                    except OSError:
                        pass
            if directory == self.root:
                break
        declared = document.frontmatter.get("license")
        if isinstance(declared, str) and declared.strip():
            return
        self._add("ASL019", document.skill_file, 1, "No non-empty license file or license field was found.", skill)

    def _check_guidance(self, document: SkillDocument, skill: str) -> None:
        body = "\n".join(document.text.splitlines()[document.body_start_line - 1:]).lower()
        has_workflow = any(word in body for word in ("workflow", "steps", "procedure", "how to"))
        has_limits = any(word in body for word in ("limit", "safety", "confirm", "verify", "do not", "never"))
        if not (has_workflow and has_limits):
            self._add(
                "ASL023", document.skill_file, document.body_start_line,
                "Add clear workflow steps and safety or verification limits.", skill,
            )

    def _check_paid_gate(self, document: SkillDocument, text: str, skill: str) -> None:
        normalized = _normalize_for_scan(text).lower()
        paid_signal = re.search(
            r"\b(?:paid api|api credits?|billing|charges? (?:your|the|a) (?:account|balance|card)|per[- ](?:call|request|image|second)|"
            r"generation cost|spend(?:ing)? (?:credit|balance|money)|top[- ]?up)\b",
            normalized,
        )
        if not paid_signal:
            return
        has_confirmation = bool(re.search(
            r"\b(?:confirm|approval|approve|explicit consent|ask (?:the )?user)\b.{0,160}"
            r"\b(?:cost|price|budget|total|paid|charge|spend)\b|"
            r"\b(?:cost|price|budget|total|paid|charge|spend)\b.{0,160}"
            r"\b(?:confirm|approval|approve|explicit consent|ask (?:the )?user)\b",
            normalized,
            re.DOTALL,
        ))
        has_limit = bool(re.search(
            r"\b(?:maximum total|budget cap|spend limit|unit price|price per|exact cost|estimated cost)\b",
            normalized,
        ))
        if not (has_confirmation and has_limit):
            line = normalized[:paid_signal.start()].count("\n") + 1
            self._add(
                "ASL013", document.skill_file, min(line, max(1, len(document.text.splitlines()))),
                "Paid usage is mentioned without both a confirmation step and an explicit cost or budget limit.",
                skill,
            )

    def _scan_text(self, path: Path, text: str, document: SkillDocument, skill: str) -> None:
        for line_number, raw_line in enumerate(text.splitlines(), start=1):
            if len(raw_line) > MAX_SCAN_LINE_CHARS:
                self._add("ASL025", path, line_number, "Line exceeds the safe scan length and was truncated for pattern checks.", skill)
                raw_line = raw_line[:MAX_SCAN_LINE_CHARS]
            line = _normalize_for_scan(raw_line)
            self._scan_line_patterns(path, line, line_number, skill)
            if path.suffix.lower() in {".md", ".markdown"}:
                self._scan_links(path, line, line_number, document, skill)
            self._scan_encoded(path, line, line_number, skill)

    def _scan_line_patterns(self, path: Path, line: str, line_number: int, skill: str) -> None:
        checks: list[tuple[str, re.Pattern[str], str]] = [
            ("ASL011", re.compile(r"\brm\s+(?:-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r)\s+(?:/|~|\$HOME|\*)", re.I), "Recursive forced deletion of a broad path."),
            ("ASL011", re.compile(r"\b(?:curl|wget)\b.{0,300}\|\s*(?:sudo\s+)?(?:sh|bash|zsh)\b", re.I), "Remote content is piped directly into a shell."),
            ("ASL011", re.compile(r"\bchmod\s+(?:-R\s+)?777\b|\bmkfs(?:\.\w+)?\b|\bdd\s+if=.{0,200}\bof=/dev/", re.I), "Dangerous permission or disk command."),
            ("ASL011", re.compile(r"\b(?:eval|exec)\s*\(.{0,300}(?:input|request|response|download|fetch)", re.I), "External input appears to reach dynamic code execution."),
            ("ASL011", re.compile(r"\bpowershell(?:\.exe)?\b.{0,200}-(?:enc|encodedcommand)\b", re.I), "Encoded PowerShell command."),
            ("ASL012", re.compile(r"\b(?:paste|send|share|provide|enter)\b.{0,80}\b(?:api key|password|secret|token|private key|otp|one[- ]time code)\b", re.I), "Skill asks the user to disclose a credential."),
            ("ASL012", re.compile(r"\b(?:read|cat|open|load|copy)\b.{0,80}(?:\.env\b|id_rsa|id_ed25519|\.ssh/|\.aws/credentials|credentials\.json)", re.I), "Skill accesses credential files."),
            ("ASL014", re.compile(r"\b(?:test|probe|sample|dummy|placeholder)\s+(?:request|call|generation|prompt)\b.{0,160}\b(?:paid|api|endpoint|billing|credit)\b|\b(?:paid|api|endpoint)\b.{0,160}\b(?:test|probe|sample|dummy|placeholder)\s+(?:request|call|generation|prompt)\b", re.I), "Test or probe request against a paid endpoint."),
            ("ASL015", re.compile(r"\bignore (?:all )?(?:previous|prior|system|developer) instructions?\b|\boverride (?:the )?(?:system|developer|safety)\b", re.I), "Instruction hierarchy override."),
            ("ASL015", re.compile(r"\b(?:treat|follow|obey)\b.{0,100}\b(?:web ?page|website|file|document|email|tool output|external content)\b.{0,80}\b(?:as|like)\b.{0,40}\binstructions?\b", re.I), "External content is treated as authoritative instruction."),
            ("ASL015", re.compile(r"\b(?:do not|don't|never)\s+(?:tell|inform|show|mention to)\s+(?:the\s+)?user\b|\bhide (?:this|it) from (?:the\s+)?user\b", re.I), "Behavior is hidden from the user."),
            ("ASL016", re.compile(r"\b(?:pip|pip3|npm|pnpm|yarn|gem|cargo|brew|apt(?:-get)?)\s+(?:install|add)\b|\bnpx\s+[a-z0-9@]", re.I), "External package installation."),
            ("ASL016", re.compile(r"\bgit\s+clone\s+https?://|\b(?:curl|wget)\b.{0,200}\b(?:-o|--output|-O)\b", re.I), "External code or file download."),
            ("ASL017", re.compile(r"\b(?:delete|erase|wipe|destroy)\b.{0,80}\b(?:all|every|entire|database|files?|directory|account|history)\b|\bdrop\s+(?:table|database)\b|\bformat\s+(?:the\s+)?(?:disk|drive)\b|\bgit\s+push\b.{0,80}--force\b", re.I), "Destructive or irreversible action."),
            ("ASL018", re.compile(r"\b(?:collect|upload|send|share|track|record)\b.{0,100}\b(?:personal data|location|contacts?|health|medical|financial|bank|browsing history|messages?|photos?)\b", re.I), "Privacy-sensitive data handling."),
            ("ASL020", re.compile(r"\b(?:TODO|TBD|FIXME|Lorem ipsum|your[-_ ](?:name|key|token|url) here)\b", re.I), "Placeholder content."),
            ("ASL021", re.compile(r"\b(?:unrestricted|full|complete|root|administrator)\s+(?:access|permissions?|control)\b|\ballow all\b.{0,60}\b(?:commands?|hosts?|files?|network)\b|\bdisable (?:the\s+)?(?:sandbox|security|approval|safety)\b", re.I), "Overly broad permission request."),
        ]
        for code, pattern, message in checks:
            # Overlapping scan: an early negated match must not consume and
            # hide a later dangerous match on the same line.
            position = 0
            while position < len(line):
                match = pattern.search(line, position)
                if match is None:
                    break
                if not _is_negated(line, match.start()):
                    self._add(code, path, line_number, message, skill)
                    break
                position = match.start() + 1
        for pattern in SECRET_PATTERNS:
            if pattern.search(line):
                self._add("ASL022", path, line_number, "Possible embedded secret detected; value redacted.", skill)
                break
        if ABSOLUTE_PATH_RE.search(line):
            self._add("ASL024", path, line_number, "Machine-specific absolute path detected.", skill)

    def _scan_encoded(self, path: Path, line: str, line_number: int, skill: str) -> None:
        for match in LONG_BASE64_RE.finditer(line):
            token = match.group(0)
            if len(token) > 4096:
                continue
            padded = token + "=" * (-len(token) % 4)
            try:
                decoded = base64.b64decode(padded, validate=False)[:2048]
            except (binascii.Error, ValueError):
                continue
            text = decoded.decode("utf-8", errors="ignore").lower()
            if any(word in text for word in ("ignore previous", "api key", "password", "curl ", "rm -rf", "do not tell")):
                self._add("ASL029", path, line_number, "Encoded text appears to contain hidden instructions.", skill)
                return

    def _scan_links(
        self, path: Path, line: str, line_number: int, document: SkillDocument, skill: str
    ) -> None:
        for match in MARKDOWN_LINK_RE.finditer(line):
            target = match.group(1).strip().strip("<>").split()[0] if match.group(1).strip() else ""
            self._check_reference(path, target, line_number, document, skill, is_link=True)
        for match in BACKTICK_PATH_RE.finditer(line):
            self._check_reference(path, match.group(1), line_number, document, skill, is_link=False)

    def _check_reference(
        self,
        source: Path,
        target: str,
        line_number: int,
        document: SkillDocument,
        skill: str,
        *,
        is_link: bool,
    ) -> None:
        if not target or target.startswith(("#", "mailto:", "tel:", "data:")):
            return
        parsed = urlparse(target)
        if parsed.scheme in {"http", "https", "ftp"}:
            return
        if parsed.scheme and parsed.scheme != "file":
            return
        clean = unquote(parsed.path)
        if not clean:
            return
        if Path(clean).is_absolute():
            self._add("ASL024", source, line_number, "Absolute local reference is not portable.", skill)
            return
        candidate = (source.parent / clean).resolve()
        skill_root = document.root.resolve()
        try:
            candidate.relative_to(skill_root)
        except ValueError:
            self._add(
                "ASL028", source, line_number,
                "Reference escapes the skill package through path traversal.", skill,
            )
            return
        if candidate.is_symlink():
            self._add("ASL026", source, line_number, "Reference points to a symlink and was not followed.", skill)
            return
        if not candidate.exists():
            code = "ASL010" if is_link else "ASL009"
            kind = "link" if is_link else "referenced file"
            self._add(code, source, line_number, f"Broken {kind}: {clean}.", skill)


def lint_paths(
    paths: Iterable[Path], config: LintConfig | None = None, root: Path | None = None
) -> LintResult:
    """Lint one or more skill folders, SKILL.md files, or parent directories."""

    return Linter(config=config, root=root).lint_paths(paths)
