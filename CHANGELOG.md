# Changelog

All notable changes to this project will be documented in this file.

The format follows Keep a Changelog, and this project uses Semantic Versioning.

## [Unreleased]

### Added

- Initial public release preparation.
- Thirty stable lint rules covering structure, safety, privacy, paid APIs,
  prompt injection, secrets, links, licensing, and package portability.
- Human and deterministic JSON output.
- TOML configuration, ignore files, severity overrides, and rule disabling.
- Composite GitHub Action and CI workflows.
- Good and bad example skill packages.
- Adversarial security review with regression tests.

### Fixed

- TOML configuration now works on Python 3.10 through a dependency-free,
  restricted fallback parser; Python 3.11 and newer continue to use
  `tomllib`.

### Security

- Critical rules cannot be disabled or downgraded by configuration without an
  explicit `--allow-disable-critical` flag.
- Symlinks are not followed, references cannot escape the skill package, file
  reads are capped, and embedded secret values are redacted.

## [0.1.0] - Unreleased

Initial release.
