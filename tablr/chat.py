"""Chat with the Tablr Owner agent (it leads the brand and sourcing agents) (Claude Managed Agents).

Run once per working session:

    python tablr/chat.py

The agents, environment and company-book memory store must already exist
(see TABLR_AGENTS.md: `ant apply`). Their IDs are read from claude-lock.json at
the repo root, or from TABLR_AGENT_ID / TABLR_ENV_ID / TABLR_MEMORY_STORE_ID.

Commands in the chat:  /files  download the reports the agent wrote
                       /quit   download the reports and leave
"""

from __future__ import annotations

import itertools
import json
import os
import pathlib
import threading
import time

import anthropic

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCK = ROOT / "claude-lock.json"
OUTPUTS = ROOT / "tablr" / "outputs"
AGENT_DIR = "./agents/tablr-owner"
BUDGET_CENTS = os.getenv("TABLR_BUDGET_CENTS", "3000")  # $30.00 hard cap per session

client = anthropic.Anthropic()  # ANTHROPIC_API_KEY, or a profile from `ant auth login`


def resource_id(env_var: str, filename: str) -> str:
    if os.getenv(env_var):
        return os.environ[env_var]
    if LOCK.exists():
        resources = json.loads(LOCK.read_text()).get("resources", {})
        entry = resources.get(f"{AGENT_DIR}/{filename}")
        if entry and entry.get("id"):
            return entry["id"]
    raise SystemExit(
        f"No ID for {filename}. Run `ant apply` first (see TABLR_AGENTS.md) or set {env_var}."
    )


AGENT_ID = resource_id("TABLR_AGENT_ID", "agent.md")
ENV_ID = resource_id("TABLR_ENV_ID", "environment.yaml")
STORE_ID = resource_id("TABLR_MEMORY_STORE_ID", "memory_store-company-book.yaml")

session = client.beta.sessions.create(
    agent=AGENT_ID,
    environment_id=ENV_ID,
    title="Tablr: Owner",
    async_tools={"type": "enabled"},
    budget={"type": "limit", "max_list_cost": {"amount": BUDGET_CENTS, "currency": "USD"}},
    resources=[
        {
            "type": "memory_store",
            "memory_store_id": STORE_ID,
            "access": "read_write",
            "instructions": "Tablr company book, shared by the Owner and its specialist agents. Read it before acting.",
        }
    ],
)
print(f"Session {session.id}")
print(f"Watch live: https://platform.claude.com/workspaces/default/agents/sessions/{session.id}\n")

seen: set[str] = set()  # event IDs already handled
closed: set[str] = set()  # tool calls that already have a result
approval_lock = threading.Lock()  # one approval prompt at a time


def send(event: dict) -> None:
    client.with_options(max_retries=100).beta.sessions.events.send(session.id, events=[event])


def confirm(call) -> None:
    """The server paused a call it could not judge: ask the founder."""
    with approval_lock:
        detail = json.dumps(getattr(call, "input", {}), ensure_ascii=False)[:400]
        try:
            answer = input(f"\n[approve?] {call.name} {detail}  (y/N) ").strip().lower()
        except EOFError:
            answer = ""
    result = "allow" if answer in ("y", "yes") else "deny"
    send({"type": "user.tool_confirmation", "tool_use_id": call.id, "result": result})


def note_result(event) -> None:
    if event.type in ("agent.tool_result", "user.tool_result"):
        closed.add(event.tool_use_id)
    elif event.type == "agent.mcp_tool_result":
        closed.add(event.mcp_tool_use_id)


def handle(event) -> bool:
    """Print one event; return True when the agent's turn is over."""
    if event.id in seen:
        return False
    seen.add(event.id)
    note_result(event)
    if event.type in ("agent.tool_use", "agent.mcp_tool_use") and event.id not in closed:
        if event.evaluated_permission == "ask":
            threading.Thread(target=confirm, args=(event,), daemon=True).start()
        elif event.type == "agent.tool_use" and event.name in ("web_search", "web_fetch"):
            what = getattr(event, "input", {}) or {}
            print(f"  · {event.name}: {what.get('query') or what.get('url') or ''}")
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
            print(f"[budget of ${int(BUDGET_CENTS) / 100:.2f} reached; start a new session to continue]")
        return event.stop_reason.type != "requires_action"
    return event.type == "session.status_terminated"


def run_turn(text: str) -> None:
    for event in client.beta.sessions.events.list(session.id, types=["session.status_idle"]):
        seen.add(event.id)  # an earlier turn's idle doesn't end this one
    send({"type": "user.message", "content": [{"type": "text", "text": text}]})
    while True:
        try:
            with client.beta.sessions.events.stream(session.id) as stream:
                history = [e for e in client.beta.sessions.events.list(session.id) if e.processed_at]
                for event in history:
                    note_result(event)
                if any(handle(event) for event in itertools.chain(history, stream)):
                    return
        except anthropic.APIError as error:
            if getattr(error, "status_code", None) in (400, 401, 403, 404):
                raise
        time.sleep(1)  # stream dropped or ended early: reconnect


def download_outputs() -> None:
    target = OUTPUTS / session.id
    for attempt in range(3):
        files = client.beta.files.list(scope_id=session.id, betas=["managed-agents-2026-04-01"])
        downloadable = [f for f in files.data if f.downloadable]
        if downloadable or attempt == 2:
            break
        time.sleep(2)  # short indexing lag after the agent goes idle
    if not downloadable:
        print("(no reports written yet)")
        return
    target.mkdir(parents=True, exist_ok=True)
    for f in downloadable:
        client.beta.files.download(f.id).write_to_file(target / f.filename)
        print(f"saved {target / f.filename}")


GREETING = (
    "Start of a new working session. Read the company book, then give me a short status: "
    "what is decided, what is open, and the next 3 things you suggest we work on."
)

if __name__ == "__main__":
    run_turn(GREETING)
    while True:
        try:
            text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            text = "/quit"
        if not text:
            continue
        if text in ("/files", "/quit"):
            download_outputs()
            if text == "/quit":
                break
            continue
        print()
        run_turn(text)
