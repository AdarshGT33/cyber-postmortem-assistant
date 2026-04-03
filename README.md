# Incident Post-Mortem Assistant

Paste raw incident notes — Slack threads, on-call logs, timeline jots. Get a structured post-mortem back: root cause, timeline, action items, lessons learned. Powered by a local Ollama model. No data leaves your machine.

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Start Ollama (if not already running)
ollama serve

# 3. Pull the model
ollama pull gemma3:4b

# 4. Health check
python health_check.py

# 5. Start the web app
uvicorn app.main:app --reload

# Open http://localhost:8000
```

## CLI Usage (no web UI)

```bash
# Pipe notes from stdin
echo "DB down for 45 min, redis OOM, rolled back" | python analyze.py

# Or type interactively (Ctrl+D to submit)
python analyze.py
```

## Configuration

Override defaults via environment variables:

| Variable          | Default                    | Description             |
|-------------------|----------------------------|-------------------------|
| `OLLAMA_BASE_URL` | `http://localhost:11434`   | Ollama server URL       |
| `OLLAMA_MODEL`    | `gemma3:4b`                | Model name              |
| `DB_PATH`         | `data/postmortems.db`      | SQLite database path    |
| `EXPORTS_DIR`     | `exports/`                 | MD/JSON output dir      |

```bash
OLLAMA_MODEL=gemma3:4b uvicorn app.main:app --reload
```

## Project Structure

```
postmortem-assistant/
├── app/
│   ├── main.py               ← FastAPI app + all routes
│   ├── models.py             ← Pydantic schemas
│   ├── config.py             ← Settings (env overridable)
│   ├── services/
│   │   ├── ollama.py         ← Ollama API + prompt engine
│   │   └── storage.py        ← SQLite + MD/JSON export
│   ├── prompts/
│   │   └── postmortem.txt    ← System prompt (edit freely)
│   └── static/
│       └── index.html        ← Single-page web UI
├── data/
│   └── postmortems.db        ← SQLite (auto-created)
├── exports/                  ← Generated MD + JSON files
├── health_check.py           ← Phase 1: connectivity check
├── analyze.py                ← CLI end-to-end runner
└── requirements.txt
```

## API Endpoints

| Method   | Path                              | Description                     |
|----------|-----------------------------------|---------------------------------|
| `POST`   | `/api/analyze`                    | Analyze notes, stream response  |
| `GET`    | `/api/history`                    | List all post-mortems           |
| `GET`    | `/api/postmortem/{id}`            | Fetch full record by ID         |
| `GET`    | `/api/postmortem/{id}/export`     | Download MD or JSON (`?format=`)|
| `DELETE` | `/api/postmortem/{id}`            | Delete record from DB           |

## Tuning the Prompt

The system prompt lives in `app/prompts/postmortem.txt`. Edit it freely — no code changes needed. Key things to tune:

- **Severity definitions** — adjust P1/P2/P3/P4 criteria for your org
- **Action item standards** — make the specificity bar higher or lower
- **Output schema** — if you add fields, update `app/models.py` to match

