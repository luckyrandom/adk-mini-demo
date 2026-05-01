# Google ADK — Learning Notes

## Core runtime trio

- **Agent** — the brain. `LlmAgent(name, model, instruction, tools, ...)`. Holds model, prompt, tools, optional sub-agents.
- **Runner** — the engine. Takes `(agent, app_name, session_service)`. `run_async(user_id, session_id, new_message)` returns an async stream of **Events**.
- **Session** — one conversation's record: events + state. Identified by `(app_name, user_id, session_id)`. Same `session_id` next turn → memory carries over.

```
user msg ──► Runner ──► events stream
              │ ↕ reads/writes
            SessionService → Session(events[], state{})
```

## Minimal end-to-end (cheat sheet)

```python
import asyncio
from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

load_dotenv()

agent = LlmAgent(name="bot", model="gemini-2.5-flash", instruction="Be concise.")

async def main():
    sessions = InMemorySessionService()
    await sessions.create_session(app_name="demo", user_id="u", session_id="s")
    runner = Runner(agent=agent, app_name="demo", session_service=sessions)

    msg = types.Content(role="user", parts=[types.Part(text="Hello!")])
    async for event in runner.run_async(user_id="u", session_id="s", new_message=msg):
        if event.is_final_response():
            print(event.content.parts[0].text)

asyncio.run(main())
```

For the general output shape (text + tool calls + binary), iterate `event.content.parts` and check `part.text`, `part.function_call`, `part.inline_data`.

## Event

Every yield from `run_async`: model chunks, tool calls, tool results, final replies. `event.is_final_response()` filters for the assistant's user-visible answer. Full stream is what `adk web` shows in the trace view.

### `is_final_response()` — what counts as final

From source — true when:

1. The event is a complete reply: not `partial`, no `function_call`, no `function_response`, no trailing code-execution result. **OR**
2. `actions.skip_summarization` is set (e.g. `get_user_choice`). **OR**
3. `long_running_tool_ids` is non-empty (agent suspending for HITL).

Multi-agent caveat: more than one event can be "final" in one invocation — one per participating agent. Take the last if you only want what the user sees.

### Streaming vs non-streaming

Default is **non-streaming**. One model call → one final event with full text. No merging.

Streaming mode (`RunConfig(streaming_mode=StreamingMode.SSE)`) emits N `partial=True` delta events **plus** one `partial=False` final event with the complete aggregated text. Aggregation is done internally by `StreamingResponseAggregator`. Partial events are not persisted to the session — only the final aggregated one is.

| mode                    | events per turn               | merging                                                  |
| ----------------------- | ----------------------------- | -------------------------------------------------------- |
| non-streaming (default) | 1 final                       | none needed                                              |
| streaming SSE           | N deltas + 1 aggregated final | runner does it; you append deltas only if rendering live |

Pattern for live typewriter UI: write `event.content.parts[0].text` on every `event.partial`. Pattern for "just give me the answer": filter on `is_final_response()` — works in both modes.

## Session state — `session.state` dict

Scratchpad shared across tools and turns. Key prefixes set scope:

| prefix       | scope                           |
| ------------ | ------------------------------- |
| `"foo"`      | this session only               |
| `"user:foo"` | all sessions for this user      |
| `"app:foo"`  | all users of this app           |
| `"temp:foo"` | this turn only, never persisted |

Read/write inside tools via `tool_context.state[...]`.

## Persistence — Session services

| service                              | storage                            | when                                 |
| ------------------------------------ | ---------------------------------- | ------------------------------------ |
| `InMemorySessionService`             | RAM                                | demos, scripts                       |
| `DatabaseSessionService(db_url=...)` | SQLAlchemy (sqlite/postgres/mysql) | servers, persistence across restarts |
| `VertexAiSessionService`             | managed (Agent Engine)             | GCP                                  |

Sessions in a DB are just rows → can be **read offline without running the agent** (debugging, eval data, audit, fine-tuning corpora).

## Reading the conversation from a session

Same API for every service (`InMemory` / `Database` / `VertexAi`). `get_session` returns a snapshot:

```python
session = await session_service.get_session(
    app_name="demo", user_id="u", session_id="s",
)
for event in session.events:
    if not event.content or not event.content.parts:
        continue
    text = "".join(p.text or "" for p in event.content.parts)
    if text:
        speaker = "USER" if event.author == "user" else event.author
        print(f"{speaker}: {text}")
```

Useful event fields:

| field                                                                                    | meaning                                                                                  |
| ---------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| `event.author`                                                                           | `"user"` or the agent name                                                               |
| `event.content.parts[i].text` / `.function_call` / `.function_response` / `.inline_data` | what was said / done                                                                     |
| `event.invocation_id`                                                                    | groups all events from one user turn — use `itertools.groupby` for clean turn boundaries |
| `event.timestamp`                                                                        | float, seconds since epoch                                                               |
| `event.usage_metadata`                                                                   | token counts                                                                             |

Caveats:

- `get_session` returns a **fresh copy**, not a live ref. After more turns, re-fetch.
- Partial (streaming chunk) events are not persisted — `session.events` only contains complete events.
- `InMemorySessionService` only sees its own process. For cross-process / cross-restart reads, use a persistent backend.

## Artifacts — files in the conversation

Sessions store text-shaped events; **artifacts** store binary blobs (images, PDFs, audio, generated CSVs). Addressed by `(app_name, user_id, [session_id], filename)`. Versioned automatically.

- Filename `"chart.png"` → session-scoped
- Filename `"user:profile.png"` → user-scoped (across sessions)

Services: `InMemoryArtifactService`, `FileArtifactService`, `GcsArtifactService`. Wire into `Runner(..., artifact_service=...)`. Inside tools: `tool_context.save_artifact(...)`, `tool_context.load_artifact(...)`.

## Tool types

- Plain Python `def` → auto-wrapped as `FunctionTool`. Docstring + type hints become the schema the model sees. **Write good docstrings.**
- `AgentTool(agent=child)` — call another agent as if it were a tool. Parent keeps control.
- `LongRunningFunctionTool` — for slow/async work.
- Built-ins: `google_search`, `built_in_code_execution`, `vertex_ai_search`, `load_artifacts`.
- MCP tools — connect to any MCP server.

## Multi-agent

Two composition patterns, different control flow:

- **`sub_agents=[child]`** — parent can `transfer_to_agent` → child takes over the conversation (handoff).
- **`AgentTool(agent=child)`** — parent calls child like a function, gets answer back, stays in charge (delegation).

## Workflow agents (deterministic, no LLM)

Plumbing for fixed pipelines:

- `SequentialAgent` — A → B → C
- `ParallelAgent` — fan out
- `LoopAgent` — repeat until exit condition

Mix with `LlmAgent` for "research → critique → revise" style flows.

## Callbacks

Hooks around model/tool/agent calls. Return a value to short-circuit.

- `before_model_callback` / `after_model_callback`
- `before_tool_callback` / `after_tool_callback`
- `before_agent_callback` / `after_agent_callback`

Use for: guardrails, redaction, logging, caching, mocking tools in tests.

## Memory service (≠ session)

Session = one conversation. **Memory** = cross-session knowledge for a user (RAG over past chats). Implementations: `InMemoryMemoryService` (toy), `VertexAiMemoryBankService` (real). Agent queries it via the `load_memory` tool.

## Planner (optional)

Component on `LlmAgent` that produces an explicit plan before tool calls. Built-in (Gemini thinking) or ReAct-style. Skip until you actually need it.

## Eval

`adk eval` runs the agent against an **eval set** (saved sessions as test cases) and scores trajectory + response. Persisted sessions become regression tests.

## Live / streaming

`runner.run_live(...)` for bidirectional audio/video. Different code path from `run_async`. Ignore until building a voice UI.

## Session is the storage shape, not the interaction shape

Sessions are linear append-only event logs. The **user-perceived** interaction can be many shapes layered on top:

| pattern                                          | how it maps to sessions                                     | ADK support                          |
| ------------------------------------------------ | ----------------------------------------------------------- | ------------------------------------ |
| Linear chat                                      | one session, append turns                                   | native                               |
| Approval gate / HITL                             | pause mid-event-stream, resume on user input                | native (see below)                   |
| Mixed-initiative (agent asks first)              | normal events, just inverted who drives                     | native (prompting)                   |
| Doc/canvas-centric                               | doc is artifact, session = changelog                        | native                               |
| Branching / "what if"                            | clone session up to event N, new `session_id`               | DIY                                  |
| Editable history                                 | same as branching                                           | DIY                                  |
| Async / long-running with check-ins              | persistent session, gaps between events, resume via webhook | native via `LongRunningFunctionTool` |
| Event-driven (agent triggered by external event) | first event isn't a user message                            | native (just construct it)           |
| Concurrent multi-stream supervision              | many sessions, one user, UI aggregates                      | DIY at UI layer                      |
| Multi-user collaborative                         | wire routing yourself                                       | DIY                                  |

Mental shortcut: branching = fork a session, parallel = many sessions, async = long-running with persistent storage, doc-centric = artifacts are the star.

## Human-in-the-loop / approval gates

Three primitives, simplest to most general:

**1. `get_user_choice`** — built-in tool, just add to `tools=[...]`. Agent calls it with options; runner suspends; resume by feeding back the user's pick.

**2. `LongRunningFunctionTool`** — DIY version. Tool returns `None` → runner emits a `function_call` event and **suspends**. Your app shows UI, then calls `runner.run_async(...)` again with a `function_response` event carrying the answer. This is the "Cursor apply diff?" / "Devin push to main?" pattern.

```python
def request_approval(action: str, tool_context: ToolContext):
    tool_context.actions.skip_summarization = True
    return None  # signals "wait for external resolution"

approval_tool = LongRunningFunctionTool(func=request_approval)
```

**3. `ToolConfirmation`** — experimental, declarative. Mark a tool as "needs confirmation," runner emits a structured confirmation request automatically. API may still move.

**4. `before_tool_callback`** — cross-cutting policy ("anything touching prod requires approval"). Can short-circuit or redirect to a confirmation flow.

ADK ships the suspend/resume mechanics. The UI to render approve/reject is yours (or use `adk web` for dev).

## Ecosystem note

ADK is relatively new; third-party ecosystem is thin. For richer HITL / interrupt / checkpoint / replay semantics, **LangGraph** (Python/JS) and **CrewAI** have more weight in OSS today. ADK's strengths: tight Gemini/Vertex integration, multi-agent + workflow agents as first-class, `adk web` dev UI, eval as a built-in.
