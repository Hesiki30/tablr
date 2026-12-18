"""Send one message to the Tablr Owner agent and print its reply.

Made for use from Claude on your phone (Remote Control) or any script:

    python tablr/ask.py "What should we decide first?"
    python tablr/ask.py --new "Start a fresh conversation: ..."
    python tablr/ask.py --files          # download the documents written so far

The conversation carries on between calls: the session ID is kept in
tablr/.owner-session.json. Use --new to start over (the company book still
remembers past decisions). Nobody is at the keyboard, so any tool call the
server pauses for approval is denied and reported.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import pathlib
import time

import anthropic

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCK = ROOT / "claude-lock.json"
STATE = ROOT / "tablr" / ".owner-session.json"
OUTPUTS = ROOT / "tablr" / "outputs"
AGENT_DIR = "./agents/tablr-owner"
BUDGET_CENTS = os.getenv("TABLR_BUDGET_CENTS", "3000")  # $30.00 hard cap per session

client = anthropic.Anthropic()  # ANTHROPIC_API_KEY, or a profile from `ant auth login`


def resource_id(env_var: str, filename: str) -> str:
    if os.getenv(env_var):
        return os.environ[env_var]
    if LOCK.exists():
        entry = json.loads(LOCK.read_text()).get("resources", {}).get(f"{AGENT_DIR}/{filename}")
        if entry and entry.get("id"):
            return entry["id"]
    raise SystemExit(f"No ID for {filename}. Run `ant apply` first (see TABLR_AGENTS.md) or set {env_var}.")


def new_session() -> str:
    session = client.beta.sessions.create(
        agent=resource_id("TABLR_AGENT_ID", "agent.md"),
        environment_id=resource_id("TABLR_ENV_ID", "environment.yaml"),
        title="Tablr: Owner",
        async_tools={"type": "enabled"},
        budget={"type": "limit", "max_list_cost": {"amount": BUDGET_CENTS, "currency": "USD"}},
        resources=[
            {
                "type": "memory_store",
                "memory_store_id": resource_id("TABLR_MEMORY_STORE_ID", "memory_store-company-book.yaml"),
                "access": "read_write",
                "instructions": "Tablr company book, shared by the Owner and its specialist agents. Read it before acting.",
            }
        ],
    )
    STATE.write_text(json.dumps({"session_id": session.id}))
    print(f"[new session {session.id}]")
    print(f"[watch live: https://platform.claude.com/workspaces/default/agents/sessions/{session.id}]\n")
    return session.id


def current_session(force_new: bool) -> str:
    if not force_new and STATE.exists():
        session_id = json.loads(STATE.read_text()).get("session_id")
        if session_id:
            try:
                session = client.beta.sessions.retrieve(session_id)
                if session.status != "terminated" and not session.archived_at:
                    return session_id
            except anthropic.NotFoundError:
                pass
    return new_session()


def ask(session_id: str, text: str) -> None:
    seen: set[str] = set()
    closed: set[str] = set()

    def note_result(event) -> None:
        if event.type in ("agent.tool_result", "user.tool_result"):
            closed.add(event.tool_use_id)
        elif event.type == "agent.mcp_tool_result":
            closed.add(event.mcp_tool_use_id)

    # Everything already in the session belongs to earlier questions.
    for event in client.beta.sessions.events.list(session_id):
        seen.add(event.id)
        note_result(event)

    def handle(event) -> bool:
        if event.id in seen:
            return False
        seen.add(event.id)
        note_result(event)
        if event.type in ("agent.tool_use", "agent.mcp_tool_use") and event.id not in closed:
            if event.evaluated_permission == "ask":
                # No one is watching: deny, and tell the agent why.
                client.with_options(max_retries=100).beta.sessions.events.send(
                    session_id,
                    events=[{
                        "type": "user.tool_confirmation",
                        "tool_use_id": event.id,
                        "result": "deny",
                        "deny_message": "The founder is not at the keyboard to approve this. Do it another way or ask in your reply.",
                    }],
                )
                print(f"[denied a call that needed approval: {event.name}]")
        elif event.type == "agent.message":
            for block in event.content:
                if block.type == "text":
                    print(block.text)
        elif event.type == "session.error":
            print(f"[session error] {event.error.message}")
        elif event.type == "session.status_idle":
            if event.stop_details:
                print(f"[stopped early: {event.stop_details.type}]")
            if event.stop_reason.type == "budget_reached":
                print(f"[budget of ${int(BUDGET_CENTS) / 100:.2f} reached; run with --new to start a new session]")
            return event.stop_reason.type != "requires_action"
        return event.type == "session.status_terminated"

    client.beta.sessions.events.send(
        session_id, events=[{"type": "user.message", "content": [{"type": "text", "text": text}]}]
    )
    while True:
        try:
            with client.beta.sessions.events.stream(session_id) as stream:
                history = [e for e in client.beta.sessions.events.list(session_id) if e.processed_at]
                if any(handle(event) for event in itertools.chain(history, stream)):
                    return
        except anthropic.APIError as error:
            if getattr(error, "status_code", None) in (400, 401, 403, 404):
                raise
        time.sleep(1)  # stream dropped or ended early: reconnect


def download_outputs(session_id: str) -> None:
    target = OUTPUTS / session_id
    downloadable = []
    for attempt in range(3):
        files = client.beta.files.list(scope_id=session_id, betas=["managed-agents-2026-04-01"])
        downloadable = [f for f in files.data if f.downloadable]
        if downloadable or attempt == 2:
            break
        time.sleep(2)
    if not downloadable:
        print("[no documents written yet]")
        return
    target.mkdir(parents=True, exist_ok=True)
    for f in downloadable:
        client.beta.files.download(f.id).write_to_file(target / f.filename)
        print(f"[saved {target / f.filename}]")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Send one message to the Tablr Owner agent.")
    parser.add_argument("message", nargs="*", help="what to say to the Owner")
    parser.add_argument("--new", action="store_true", help="start a new conversation")
    parser.add_argument("--files", action="store_true", help="download the documents written so far")
    args = parser.parse_args()

    if not args.message and not args.files:
        parser.error("give a message, or --files")
    session_id = current_session(args.new)
    if args.message:
        ask(session_id, " ".join(args.message))
    if args.files:
        download_outputs(session_id)
