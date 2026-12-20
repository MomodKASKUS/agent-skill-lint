from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent_skill_lint import Severity
from agent_skill_lint import config as config_module
from agent_skill_lint.config import ConfigError, load_config


class FallbackConfigTests(unittest.TestCase):
    """Exercise the Python 3.10 parser even when tomllib is available."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.config_path = self.root / ".agent-skill-lint.toml"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def load(self, text: str, path: Path | None = None):
        target = path or self.config_path
        target.write_text(text, encoding="utf-8")
        with mock.patch.object(config_module, "tomllib", None):
            return load_config(self.root, target)

    def assert_rejected(self, text: str, path: Path | None = None) -> None:
        with self.assertRaises(ConfigError):
            self.load(text, path)

    def test_documented_config_format(self) -> None:
        config = self.load(
            """
            # Comments and blank lines are allowed.
            fail_on = 'warning'
            disabled_rules = [
                "ASL020", # trailing comments in arrays
                'ASL021',
            ]
            ignore = ["fixtures/**", "vendor/**"]
            max_file_bytes = 262_144

            [severity]
            ASL007 = "error"
            ASL023 = "warning"
            """
        )

        self.assertEqual(Severity.WARNING, config.fail_on)
        self.assertEqual({"ASL020", "ASL021"}, config.disabled_rules)
        self.assertIn("fixtures/**", config.ignore_patterns)
        self.assertIn("vendor/**", config.ignore_patterns)
        self.assertEqual(262_144, config.max_file_bytes)
        self.assertEqual(Severity.ERROR, config.severity_overrides["ASL007"])
        self.assertEqual(Severity.WARNING, config.severity_overrides["ASL023"])

    def test_tool_table_and_severity_subtable(self) -> None:
        config = self.load(
            """
            [tool.agent-skill-lint]
            fail_on = "never"
            disabled_rules = ["ASL020"]

            [tool.agent-skill-lint.severity]
            ASL007 = "critical"
            """
        )

        self.assertIsNone(config.fail_on)
        self.assertEqual({"ASL020"}, config.disabled_rules)
        self.assertEqual(Severity.CRITICAL, config.severity_overrides["ASL007"])

    def test_inline_table_and_dotted_key(self) -> None:
        config = self.load(
            'severity = { ASL007 = "error" }\n'
            'ignore = ["fixtures/#not-a-comment"]\n'
        )
        self.assertEqual(Severity.ERROR, config.severity_overrides["ASL007"])
        self.assertIn("fixtures/#not-a-comment", config.ignore_patterns)

        config = self.load('severity.ASL007 = "warning"\n')
        self.assertEqual(Severity.WARNING, config.severity_overrides["ASL007"])

    def test_explicit_pyproject_allows_unrelated_tables(self) -> None:
        pyproject = self.root / "pyproject.toml"
        config = self.load(
            """
            [project]
            name = "example"
            version = "1.0.0"

            [tool.setuptools]
            package-dir = { "" = "src" }

            [tool.agent-skill-lint]
            fail_on = "warning"
            """,
            pyproject,
        )
        self.assertEqual(Severity.WARNING, config.fail_on)

    def test_unknown_keys_are_rejected(self) -> None:
        self.assert_rejected("surprise = true\n")
        self.assert_rejected(
            """
            surprise = true

            [tool.agent-skill-lint]
            fail_on = "warning"
            """
        )
        self.assert_rejected(
            """
            [tool.other]
            enabled = true

            [tool.agent-skill-lint]
            fail_on = "warning"
            """
        )
        self.assert_rejected("[unknown]\nenabled = true\n")

    def test_malformed_and_unsupported_values_are_rejected(self) -> None:
        malformed = [
            'fail_on = "warning\n',
            'ignore = ["fixtures/**"\n',
            "fail_on = 1.5\n",
            "fail_on = 2026-12-21\n",
            "[[severity]]\nASL007 = \"error\"\n",
            'fail_on = """warning"""\n',
            "fail_on = warning\n",
            "max_file_bytes = 01\n",
            "max_file_bytes = 1__000\n",
        ]
        for text in malformed:
            with self.subTest(text=text):
                self.assert_rejected(text)

    def test_duplicates_are_rejected(self) -> None:
        self.assert_rejected('fail_on = "warning"\nfail_on = "error"\n')
        self.assert_rejected(
            "[severity]\nASL007 = \"error\"\n\n[severity]\nASL023 = \"warning\"\n"
        )
        self.assert_rejected(
            'severity.ASL007 = "error"\n\n[severity]\nASL023 = "warning"\n'
        )
        self.assert_rejected(
            'severity = { ASL007 = "error", ASL007 = "warning" }\n'
        )

    def test_security_validation_still_applies(self) -> None:
        self.assert_rejected('disabled_rules = ["ASL015"]\n')
        self.assert_rejected('[severity]\nASL015 = "info"\n')
        self.assert_rejected('ignore = ["**"]\n')
        self.assert_rejected('ignore = ["../outside/**"]\n')
        self.assert_rejected("max_file_bytes = true\n")
        self.assert_rejected('disabled_rules = ["ASL999"]\n')
        self.assert_rejected('fail_on = "sometimes"\n')

    def test_oversized_config_is_rejected(self) -> None:
        self.assert_rejected("#" + "x" * config_module._MAX_CONFIG_BYTES + "\n")


if __name__ == "__main__":
    unittest.main()
