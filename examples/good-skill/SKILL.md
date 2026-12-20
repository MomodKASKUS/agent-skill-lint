---
name: good-skill
description: Summarize local meeting notes into decisions and action items. Use when the user provides notes and asks for a concise recap.
license: MIT
---

# Meeting Notes Recap

## Workflow

1. Read only the notes the user provides.
2. Extract decisions, owners, and deadlines.
3. Verify every action item appears in the source notes.
4. Return a concise recap with uncertainty called out.

## Safety limits

- Never ask the user to paste a password, API key, or token into chat.
- Do not upload notes to external services.
- Ask before writing files or sending messages.
- Use the checklist in `references/checklist.md`.
