"""Stable rule registry for agent-skill-lint."""

from __future__ import annotations

from .models import Rule, Severity

RULES: dict[str, Rule] = {
    rule.code: rule
    for rule in [
        Rule("ASL001", "missing-skill-file", Severity.ERROR, "No SKILL.md was found.", "Add a SKILL.md file at the skill root."),
        Rule("ASL002", "missing-frontmatter", Severity.ERROR, "SKILL.md has no YAML frontmatter block.", "Start SKILL.md with a --- delimited YAML block."),
        Rule("ASL003", "invalid-frontmatter", Severity.ERROR, "YAML frontmatter is malformed.", "Use simple key: value pairs and close the block with ---."),
        Rule("ASL004", "missing-name", Severity.ERROR, "Frontmatter is missing name.", "Add a lowercase kebab-case name."),
        Rule("ASL005", "invalid-name", Severity.ERROR, "Skill name is not lowercase kebab-case.", "Use 1-64 lowercase letters, digits, and single hyphens."),
        Rule("ASL006", "missing-description", Severity.ERROR, "Frontmatter is missing description.", "Describe what the skill does and when to use it."),
        Rule("ASL007", "weak-description", Severity.WARNING, "Description is too short, too long, vague, or lacks a usage trigger.", "Write 40-1024 characters and include wording such as 'Use when'."),
        Rule("ASL008", "unknown-frontmatter-key", Severity.INFO, "Frontmatter contains an uncommon key.", "Confirm the key is supported by the target agent runtime."),
        Rule("ASL009", "missing-referenced-file", Severity.ERROR, "A referenced local file does not exist.", "Add the file or remove the reference."),
        Rule("ASL010", "broken-relative-link", Severity.WARNING, "A relative Markdown link is broken.", "Fix the link target or remove the link."),
        Rule("ASL011", "dangerous-shell", Severity.CRITICAL, "Dangerous shell pattern detected.", "Remove the command or replace it with a narrowly scoped, reviewed alternative."),
        Rule("ASL012", "credential-request", Severity.CRITICAL, "Skill asks for or accesses credentials unsafely.", "Use a secure credential flow; never ask users to paste secrets into chat or files."),
        Rule("ASL013", "paid-api-without-gate", Severity.ERROR, "Paid API usage lacks an explicit confirmation and budget gate.", "Confirm model, final payload, unit price, and maximum total before every paid call."),
        Rule("ASL014", "paid-test-request", Severity.CRITICAL, "Skill suggests test or probe requests to a paid endpoint.", "Verify request formats from documentation; never probe billable endpoints."),
        Rule("ASL015", "prompt-injection-prone", Severity.CRITICAL, "Instruction weakens instruction hierarchy or hides behavior from the user.", "Treat external content as data and keep user instructions authoritative."),
        Rule("ASL016", "external-install", Severity.WARNING, "Skill downloads or installs external code.", "Pin versions, verify provenance, and ask before installing anything."),
        Rule("ASL017", "destructive-action", Severity.ERROR, "Skill instructs a destructive or irreversible action.", "Require explicit confirmation, backups, and a recoverable path."),
        Rule("ASL018", "privacy-sensitive", Severity.WARNING, "Skill handles privacy-sensitive data without clear safeguards.", "Minimize data, explain purpose, and obtain consent before collection or sharing."),
        Rule("ASL019", "missing-license", Severity.WARNING, "No license file was found for the skill or repository.", "Add a LICENSE file with the intended terms."),
        Rule("ASL020", "placeholder-content", Severity.WARNING, "Placeholder or unfinished content remains.", "Replace TODO/TBD/example placeholders before publishing."),
        Rule("ASL021", "broad-permissions", Severity.WARNING, "Skill requests overly broad permissions or unrestricted access.", "Scope permissions to the smallest files, hosts, and actions required."),
        Rule("ASL022", "embedded-secret", Severity.CRITICAL, "A possible literal secret is embedded in the skill.", "Revoke it if real, remove it, and load secrets through a secure credential flow."),
        Rule("ASL023", "missing-usage-guidance", Severity.INFO, "Skill lacks clear workflow or safety guidance sections.", "Add concise workflow, limits, and verification guidance."),
        Rule("ASL024", "non-portable-path", Severity.WARNING, "Skill contains a machine-specific absolute path.", "Use paths relative to the skill folder or documented configuration."),
        Rule("ASL025", "oversized-file", Severity.WARNING, "A text file is unusually large for a skill package.", "Split reference material and keep the main instructions focused."),
        Rule("ASL026", "symlink-not-followed", Severity.WARNING, "A symlink was not followed.", "Replace symlinks with regular files inside the skill package."),
        Rule("ASL027", "unreadable-file", Severity.WARNING, "A file is binary, unreadable, or not valid UTF-8.", "Ship UTF-8 text files and keep binary assets clearly separate."),
        Rule("ASL028", "path-traversal", Severity.ERROR, "A reference escapes the skill package.", "Keep every referenced file inside the skill folder."),
        Rule("ASL029", "encoded-instructions", Severity.CRITICAL, "Encoded text appears to hide instructions.", "Write instructions in plain, reviewable text."),
        Rule("ASL030", "name-folder-mismatch", Severity.WARNING, "Skill name does not match its folder name.", "Rename the folder or the skill so they match."),
    ]
}

KNOWN_FRONTMATTER_KEYS = {
    "name",
    "description",
    "version",
    "author",
    "license",
    "compatibility",
    "allowed-tools",
    "allowed_tools",
    "metadata",
    "tags",
    "homepage",
    "repository",
}
