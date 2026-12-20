"""Command-line interface for agent-skill-lint."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .config import ConfigError, load_config
from .linter import lint_paths
from .models import LintResult, Severity
from .rules import RULES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-skill-lint",
        description="Lint agent skill packages before installation, publication, or sale.",
    )
    parser.add_argument("paths", nargs="*", type=Path, help="Skill folders, SKILL.md files, or parent directories (default: .)")
    parser.add_argument("--format", choices=("human", "json"), default="human", help="Output format")
    parser.add_argument(
        "--fail-on",
        choices=("info", "warning", "error", "critical", "never"),
        help="Lowest severity that makes the command exit with status 1",
    )
    parser.add_argument("--config", type=Path, help="Path to .agent-skill-lint.toml")
    parser.add_argument("--no-config", action="store_true", help="Do not load any config file")
    parser.add_argument(
        "--allow-disable-critical",
        action="store_true",
        help="Allow config or CLI options to disable or downgrade critical rules",
    )
    parser.add_argument(
        "--ignore-rule",
        action="append",
        default=[],
        metavar="CODE",
        help="Disable one rule code; may be repeated",
    )
    parser.add_argument("--list-rules", action="store_true", help="List stable rule codes and exit")
    parser.add_argument("--quiet", action="store_true", help="Suppress the human summary line")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _print_rules(output_format: str) -> None:
    rules = [
        {
            "code": rule.code,
            "name": rule.name,
            "severity": rule.severity.value,
            "summary": rule.summary,
            "suggestion": rule.suggestion,
        }
        for rule in RULES.values()
    ]
    if output_format == "json":
        print(json.dumps({"rules": rules}, indent=2, sort_keys=True))
        return
    for rule in rules:
        print(f"{rule['code']}  {rule['severity']:<8}  {rule['name']}: {rule['summary']}")


def _print_human(result: LintResult, quiet: bool) -> None:
    for finding in result.findings:
        print(
            f"{finding.location()}: {finding.severity.value} {finding.rule} "
            f"{finding.message}"
        )
        if finding.suggestion:
            print(f"  suggestion: {finding.suggestion}")
    if not quiet:
        counts = result.counts
        print(
            f"Checked {result.skills_checked} skill(s), {result.files_checked} file(s): "
            f"{counts['critical']} critical, {counts['error']} error, "
            f"{counts['warning']} warning, {counts['info']} info."
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.list_rules:
        _print_rules(args.format)
        return 0

    paths = args.paths or [Path(".")]
    try:
        if args.no_config:
            from .config import LintConfig

            config = LintConfig(allow_disable_critical=args.allow_disable_critical)
        else:
            # Discover configuration from the caller's working directory, not
            # from an untrusted skill package being inspected.
            config = load_config(
                Path.cwd(),
                args.config,
                allow_disable_critical=args.allow_disable_critical,
            )
        for raw_code in args.ignore_rule:
            code = raw_code.upper()
            if code not in RULES:
                raise ConfigError(f"unknown rule code: {raw_code}")
            if RULES[code].severity is Severity.CRITICAL and not args.allow_disable_critical:
                raise ConfigError(
                    f"critical rule {code} cannot be disabled without --allow-disable-critical"
                )
            config.disabled_rules.add(code)
        if args.fail_on is not None:
            config.fail_on = None if args.fail_on == "never" else Severity.parse(args.fail_on)
        result = lint_paths(paths, config=config, root=Path.cwd())
    except (ConfigError, FileNotFoundError, OSError, ValueError) as exc:
        print(f"agent-skill-lint: error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True, ensure_ascii=False))
    else:
        _print_human(result, args.quiet)
    return result.exit_code(config.fail_on)


if __name__ == "__main__":
    raise SystemExit(main())
