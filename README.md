# NirmaanVoiceKit

[![NirmaanVoiceKit: watch the demo on YouTube](NirmaanVoiceKit-Thumbnail.png)](https://www.youtube.com/watch?v=5FnBt7R6MHs)

**Demo video:** https://www.youtube.com/watch?v=5FnBt7R6MHs

A voice layer (SDK) for construction and realty software. Tap the mic and speak in any language: receive or issue material, ask for stock, transfer, check in, update work progress. The app turns speech into a structured command, validates it in code against your sites, materials, units and stock, asks for approval where needed, books it and replies in your language.

Built for India Runs on Voice (Scaler x Wispr Flow), theme Livelihoods and small business.

## How it works

Six stages, each shown live in the right-hand panel: **audio → speech → extract → validate → workflow → connector**.

- The LLM only maps language to a command. Code decides stock, permissions and approval.
- A shortage becomes a requisition "to the manager". Attendance uses phone location as a flag, never a block.
- The connector is a labelled simulator (no real ERP is connected). Set `CONNECTOR_WEBHOOK_URL` to POST approved actions to your own endpoint.
- The Setup tab stands in for master data that would come from the company's existing software.

## Run

```sh
docker compose up --build
```

Open http://localhost:3000. No API keys or `.env` are needed: without keys the LLM is a built-in rules parser and speech is a typed text box (`/?text=1`). Click "Load demo data", then try "10 bags of cement received at Tower A".

Stop with `docker compose down` (add `-v` to delete the saved database). `scripts/up.sh` is a quiet version of the start command.

## Models

Pick them at runtime in the top bar, or set keys in `.env` (copy `.env.example`).

| | Default when its key is set | Alternatives |
|---|---|---|
| Speech | Sarvam saaras:v4 (`SARVAM_API_KEY`) | Wispr Flow (`WISPR_API_KEY`), local Whisper small |
| LLM | OpenAI gpt-4.1-mini (`OPENAI_API_KEY`) | Anthropic claude-haiku-5-5 (`ANTHROPIC_API_KEY`), local Qwen2.5-0.5B, rules parser |

Without keys: local Whisper if its model is in `models/`, else none; LLM falls back to the rules parser. The local models are optional (download steps in `models/README.md`, then `docker compose --profile local-llm up --build`). They are for keyless demos only: the local LLM is not accurate enough for real use.

## Develop

```sh
cd backend && python3.12 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
python -m pytest -q                          # backend tests

cd frontend && npm install && npm run dev    # http://localhost:5173
npx tsc --noEmit && npm run build            # frontend checks
```

- `backend/app/`: FastAPI app, `pipeline.py` (the six stages), `validation.py` (rules), `llm/` and `stt/` (provider adapters), SQLite in `db.py`.
- `frontend/src/`: React and Vite UI (phone view, workflow panel, setup and data tabs).
- `scripts/e2e/`: randomized API test, phrase matrix and browser flows.

## Submission files

`NirmaanVoiceKit-Pitch-Deck.pdf` (deck), `idea.txt`, `impact.txt`, and `prompt.txt` (one prompt, with the agent plan and lessons learned, that rebuilds the app).
