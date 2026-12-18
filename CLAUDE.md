# Tablr

This repo holds the Tablr agent team (Claude Managed Agents): the **Owner** (`agents/tablr-owner/`), which leads the **Brand & research** (`agents/tablr-brand/`) and **Sourcing** (`agents/tablr-sourcing/`) agents. Setup and background are in `TABLR_AGENTS.md`.

## Talking to the Owner for the founder
The founder often works from their phone through Remote Control. When they say "ask the Owner …", "tell the team …", or similar:

1. Run, from the repo root:
   `source .venv/bin/activate && python tablr/ask.py "<their message, word for word>"`
   Pass their words unchanged. Don't summarise, reword or add instructions of your own.
2. Show the Owner's reply in full. Don't shorten or reinterpret it, and don't make the founder's decisions for them.
3. When the founder asks for the documents, run `python tablr/ask.py --files` and tell them which files were saved under `tablr/outputs/`.
4. Use `--new` only when the founder asks for a fresh conversation.

A reply can take several minutes while the agents research, so run the command with a long timeout (up to 10 minutes). Each session has a $30 cap (`TABLR_BUDGET_CENTS`).

Don't run `ant apply`, or change the agent files, unless the founder asks for that.
