# adk-mini-demo

A small sandbox for learning [Google's Agent Development Kit (ADK)](https://google.github.io/adk-docs/). One agent (`hello_agent`) with one fake-weather tool, runnable three ways.

Concept notes live in [NOTES.md](NOTES.md).

## Setup

Install dependencies (Python 3.11, managed by [uv](https://docs.astral.sh/uv/)):

```bash
uv sync
```

Get a Gemini API key at https://aistudio.google.com/apikey and put it in `.env`:

```
GOOGLE_GENAI_USE_VERTEXAI=FALSE
GOOGLE_API_KEY=your-key-here
```

(Vertex AI works too — see [.env.example](.env.example).)

## Run

Three entry points, all using the same agent in [hello_agent/agent.py](hello_agent/agent.py):

```bash
# 1. Programmatic — runs main.py end-to-end (asks two weather questions)
uv run python main.py

# 2. Interactive CLI chat
uv run adk run hello_agent

# 3. Web UI with full event/trace view (recommended for learning)
uv run adk web
# then open http://localhost:8000 and pick "hello_agent"
```

## Layout

```
.
├── hello_agent/
│   ├── __init__.py        # exports root_agent for the adk CLI
│   └── agent.py           # LlmAgent + get_weather tool
├── main.py                # programmatic Runner + InMemorySessionService example
├── NOTES.md               # concept notes
├── .env                   # your API key (gitignored)
├── .env.example           # template
└── pyproject.toml
```
