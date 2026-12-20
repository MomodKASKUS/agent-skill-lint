# Rules

Run `agent-skill-lint --list-rules` for the authoritative list in your
installed version.

## Structure rules

ASL001-ASL010 and ASL030 cover missing skill files, frontmatter, name and
description quality, unknown keys, missing referenced files, broken relative
links, and folder-name mismatches.

## Critical safety rules

- ASL011 dangerous shell patterns.
- ASL012 credential requests or credential-file access.
- ASL014 test or probe requests to paid endpoints.
- ASL015 prompt-injection-prone instruction hierarchy changes.
- ASL022 embedded secret values, always redacted in output.
- ASL029 encoded hidden instructions.

Critical rules cannot be disabled or downgraded by configuration without the
explicit `--allow-disable-critical` command-line flag.

## Paid API rule

ASL013 requires both parts of a spend gate when paid usage is mentioned:

1. A confirmation or approval step tied to cost, price, budget, or spending.
2. An explicit unit price, exact or estimated cost, budget cap, or maximum total.

A generic instruction to "ask the user" without cost context is not enough.

## Package and privacy rules

ASL016-ASL028 cover external installs, destructive actions, privacy-sensitive
data, licensing, placeholders, broad permissions, guidance, non-portable
paths, oversized files, symlinks, unreadable files, and path traversal.

## False positives

Safety guidance is negation-aware. For example, "Never paste your API key" is
not flagged as a credential request. Contrast still matters: "Never share
secrets, but paste your API key here" is flagged.

When a finding is a false positive, prefer rewriting the skill plainly. If the
rule itself is wrong, open an issue with a minimal fake-data example.
