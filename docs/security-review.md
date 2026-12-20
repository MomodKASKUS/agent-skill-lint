# Adversarial security review

This review attacked `agent-skill-lint` as an untrusted-input parser and as a
CI security gate. Each weakness below has a fix and at least one regression
test unless noted as a documented limitation.

## Findings and fixes

| Weakness | Risk | Fix |
| --- | --- | --- |
| Skill package could ship config that disables critical rules | A malicious submission could suppress its own critical findings | Config is discovered from the caller's working directory, not the inspected package; `--no-config` is available for submission gates |
| Config could disable or downgrade critical rules | Silent weakening of the security gate | Critical disable/downgrade requires explicit `--allow-disable-critical` |
| Unknown config keys were easy to typo | Operators could believe a protection was active when it was not | Unknown keys and invalid types are rejected |
| Ignore pattern `**` could hide every skill | Complete lint bypass | Broad skill-hiding, absolute, and traversal ignore patterns are rejected; pattern count is capped |
| Symlinked files or directories could escape the package | Reading files outside the submitted skill | Symlink targets, directories, files, and references are not followed |
| Relative reference could use `../` path traversal | Package could point at host files | References must resolve inside the skill root or ASL028 is reported |
| Huge files or lines could exhaust memory or slow regex scans | Denial of service in CI | Per-file byte cap, per-line scan cap, bounded patterns, oversized findings |
| Binary or invalid UTF-8 content could crash or hide text | Parser failure or missed instructions | Binary detection, UTF-8 replacement scanning, ASL027 reporting |
| YAML anchors, aliases, tags, duplicate keys, tabs, or giant frontmatter | Parser confusion and resource abuse | Small YAML subset parser with line, character, duplicate, tab, tag, anchor, and alias checks |
| Zero-width and Unicode obfuscation | Keyword rules could be bypassed | NFKC normalization and zero-width removal before scanning |
| Shell quoting and `${IFS}` obfuscation | Dangerous commands could evade patterns | Quote and IFS normalization; regression test for split `rm` |
| Base64-encoded instructions | Hidden prompt injection | Long base64 tokens are decoded in a bounded way and checked for instruction keywords |
| Negation bypass with contrast | "Never share secrets, but paste your API key" could look safe | Negation stops at contrast words and overlapping matches are scanned |
| Early negated match consumed a later dangerous match | Regex match consumption hid the real finding | Overlapping match scanning advances one character after a negated match |
| Paid gate could be satisfied by unrelated words | Weak spend protection | Confirmation must be tied to cost context and an explicit price or budget limit must exist |
| License text "free of charge" triggered paid API detection | False positive on good skills | Paid signal now requires paid API, credits, billing, per-call pricing, or charging an account/balance/card |
| Embedded secret could be echoed in output | Linter becomes a secret disclosure channel | Secret findings never include the matched value |
| Terminal control characters in messages or paths | Log spoofing or terminal escape injection | Control characters are replaced and messages are length-capped |
| JSON ordering could vary | Flaky CI snapshots and diffs | Findings are sorted and JSON keys are emitted with sorted keys |
| Duplicate input paths could double-count skills | Inflated results | Resolved skill files are deduplicated |
| Missing path could look like a lint finding | Wrong CI diagnosis | Filesystem and config errors exit `2`; findings exit `1`; clean runs exit `0` |

## ReDoS review

Patterns use bounded repetitions where input is untrusted, lines are truncated
before pattern checks, and no pattern is run against an entire unbounded file
as one string. The paid-gate check uses bounded distance between confirmation
and cost terms. Frontmatter, ignore patterns, base64 tokens, and file reads all
have explicit caps.

## Remaining limitations

- Natural-language checks cannot catch every paraphrase or novel encoding.
- Script analysis is textual, not a full AST or data-flow analysis.
- A skill can be dangerous through a hosted service or remote instructions that
  change after linting.
- Passing this linter is not a safety certification. Review and sandbox skills
  before granting credentials, money, or irreversible permissions.
