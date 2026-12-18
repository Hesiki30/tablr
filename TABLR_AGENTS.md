# Tablr agents

Tablr is a Blueland-style brand: refillable bottles plus concentrated cleaning tablets, made in China and sold in Saudi Arabia on Zid and Amazon.sa.

The agents run on **Claude Managed Agents**. Anthropic hosts the agent loop and its sandbox, and you chat with it from a small Python script. Managed Agents is in beta. You pay for tokens plus session running time (about $0.08 per hour), and Anthropic keeps each session's history until you delete it.

## The team

```
                 You (founder, final say)
                           │
                     Tablr Owner              ← you talk only to the Owner
              strategy · budget · positioning
             priorities · go/no-go · decision log
                  ┌────────┴────────┐
        Brand & research        Sourcing
   market, range, fragrance,   China suppliers, RFQs,
   positioning, name, tone,    quotes → landed cost,
   product spec                samples, freight, SFDA/SASO
```

| Agent | File | Role |
|---|---|---|
| **Owner** | `agents/tablr-owner/agent.md` | The compass and entrepreneur. Makes the big calls (budget, positioning, priorities, when a stage is done), keeps the business plan and decision log, and delegates work to the specialists. It doesn't offer you menus; it decides, and you can overrule it. Anything that spends money or commits the company stays a recommendation until you say go. |
| Brand & research | `agents/tablr-brand/agent.md` | Saudi market research, competitors and prices, range, fragrances, positioning options, name check, tone of voice, and the product spec for sourcing. |
| Sourcing | `agents/tablr-sourcing/agent.md` | Finds and vets Chinese tablet and bottle factories, writes RFQs and supplier emails, compares quotes on landed cost in SAR, and plans samples, freight and Saudi import compliance. **It has no email access yet:** it writes the emails, and you send them. |

All three share the **company book**, a memory that carries over between sessions (`agents/tablr-owner/memory_store-company-book.yaml`). It holds the decision log, the business plan and budget, research findings, and open questions. The Owner reads it at the start of every session, so it continues where you left off.

All three run on Claude Opus 5.5 at high effort, with web search localised to Saudi Arabia.

**Later additions to the roster:** store and operations (Zid, Amazon.sa), marketing campaigns, and customer service. Each is added as a new agent file, listed under `predefined_agents` in the Owner's file, and applied with `ant apply`. Gmail for sourcing will be connected the same way when you're ready, with you approving every email before it goes out.

## Cost controls

- Each chat session has a **$30 hard cap**. Change it with `TABLR_BUDGET_CENTS`, for example `5000` for $50. When the session hits the cap it pauses; start a new session to continue.
- Web searches cost $10 per 1,000.
- **Workflows are on:** for large jobs, such as scanning dozens of listings or suppliers, the Owner can run many copies of a specialist in parallel. This is faster but uses more tokens. To switch it off, set `workflows: {type: disabled}` in the Owner's file and run `ant apply` again.
- **Async tools are on:** agents keep working, and keep answering you, while their searches run. This can add a little running time. To turn them off, set `async_tools` to `{"type": "disabled"}` in `tablr/chat.py`.

## Setup on your computer (once)

1. Install the Python SDK and the `ant` CLI (version 2.18 or later):
   ```sh
   pip install -r tablr/requirements.txt
   brew install anthropics/tap/ant      # macOS; on Linux, see github.com/anthropics/anthropic-cli/releases
   ```
2. Sign in with `ant auth login`, which opens a browser and uses your Claude Console account. Alternatively, set `ANTHROPIC_API_KEY`.
   If you also use Claude Code and it warns that its own `/login` is expiring, run `/login` there first. Otherwise Claude Code can switch to this Console sign-in, and its usage will be billed to that Console organization.
3. Create the agents, environment and company book. Run these from the repo root. The Owner's file references the other two, so `ant apply` creates them as well.
   ```sh
   FILES="agents/tablr-owner/agent.md agents/tablr-owner/environment.yaml agents/tablr-owner/memory_store-company-book.yaml"
   ant apply --dry-run -v $FILES     # review the plan
   ant apply $FILES                  # create
   ```
   This writes their IDs to `claude-lock.json`. **Commit that file.** Without it, the next `ant apply` creates duplicates.

## Use it

```sh
python tablr/chat.py
```

The Owner reads the company book, gives you a status update, and then you work with it. Good first conversations:

- "Here's my situation: I have about X SAR to launch and want to start selling in Y months. Set the launch budget and the plan."
- "Decide our positioning and price tier. Have research check competitors and prices on Amazon.sa and Noon first."
- "Which range and fragrances do we launch with?"
- "Get sourcing to do a feasibility check: rough costs, MOQs and lead times for multi-surface tablets and a refillable bottle."
- "Positioning, range and fragrances are confirmed. Move to sourcing: get the product spec written and draft RFQs for 5 shortlisted factories."

Type `/files` to download the documents the team wrote so far (to `tablr/outputs/<session>/`), or `/quit` to download them and leave. The link printed when the session starts shows every step live, including each specialist's work.

## Use it from your phone

1. On your Mac, add the `Documents/tablr` folder under **Claude app → Settings → Claude Code → Remote Control**. Keep the Mac on and Claude running.
2. On your phone, open the Claude app, go to **Code**, and open the Mac session.
3. Say things like "ask the Owner what we should decide first". Claude on your Mac runs `tablr/ask.py`, which sends your words to the Owner and shows its reply. `CLAUDE.md` tells it how.

The conversation carries on between messages. Say "start a fresh conversation with the Owner" to begin a new one; the company book still remembers past decisions. Say "get the documents" to download what the team has written.

You can run the same thing in Terminal yourself:
```sh
python tablr/ask.py "What should we decide first?"
python tablr/ask.py --files
python tablr/ask.py --new "Fresh start: ..."
```

To change how an agent behaves, edit its file and run the same `ant apply` command again. That creates a new version of the agent, and new sessions use it.
