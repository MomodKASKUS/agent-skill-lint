# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Reporting a vulnerability

Please do not open a public issue for a security vulnerability. Use GitHub's
private vulnerability reporting for this repository when available, or contact
the maintainers privately through GitHub.

Include:

- Affected version and operating system.
- A minimal skill package or input that reproduces the issue.
- Expected and actual behavior.
- Security impact, especially any bypass of a critical rule.

Do not include real credentials or private data in a report. Use fake markers.

## Security model

`agent-skill-lint` treats skill packages as untrusted input. It never executes
skill code, does not follow symlinks, caps file reads, redacts embedded secret
values, and prevents configuration from silently disabling critical rules.

A lint pass is not a guarantee that a skill is safe. Always review skills
before granting credentials, spending authority, or irreversible permissions.
