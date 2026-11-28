# Prompt templates

Prompt sets are registered in `agents/base.py` (`PROMPT_SETS`), and an experiment selects one with
`prompt_set:` (default `v0`). Revision history and design notes are in `CHANGELOG.md`.

- `*_v0.txt`: **infrastructure skeleton prompts (P1).** They exercise the pipeline and must not be used for research runs.
- `*_v1-draft.1.txt` plus `answer_formats_v1-draft.1.json`: **UNQUALIFIED research drafts (P3).** No model has been run on them, so they are not frozen and make no claim of effectiveness.

`<<ANSWER_FORMAT>>` is replaced with the line for the task's domain. Any edit changes
`prompt_hash`, which changes the experiment config hash and output namespace. Never edit a used
version. Create the next draft version instead.
