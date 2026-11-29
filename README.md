# NirmaanVoiceKit

![NirmaanVoiceKit: voice layer for construction and realty software](NirmaanVoiceKit-Thumbnail.png)

A voice layer (SDK) for construction and realty companies, designed to sit on top of the software they already use. Tap the mic and speak in any language: a stock receipt or issue, a stock question, a transfer, a check-in, a work-progress update. Speech is transcribed, an LLM extracts a structured command, deterministic code validates it against your own sites, materials, units and stock, shortages are raised to the manager as a requisition, and a labelled simulated connector books the result (no real ERP is connected). The phone replies in the language you spoke; the right-hand panel shows every pipeline stage.

**Submission files:** `NirmaanVoiceKit-Pitch-Deck.pdf` (deck), `idea.txt`, `impact.txt`, `prompt.txt` (one prompt, with the agent plan and lessons learned, that rebuilds the app).

## Start here (no API keys needed)

```sh
docker compose up --build        # then open http://localhost:3000
```

No `.env` is needed. Without keys the LLM is the built-in `rules` parser (simulated, no AI, labelled on screen) and speech is a typed text box (`http://localhost:3000/?text=1`). First steps: click "Load demo data" in the left panel, then say or type "10 bags of cement received at Tower A".

`scripts/up.sh` does the same quietly (one line of output); add `--profile local-llm` for the optional local model.

Stop: `docker compose down` (add `-v` to also delete the saved database).

**Optional keyless AI** (heavier, less accurate): download the local models once, then start the `local-llm` profile.

```sh
mkdir -p models/faster-whisper-small && cd models/faster-whisper-small
for f in config.json model.bin tokenizer.json vocabulary.txt; do curl -L -O https://huggingface.co/Systran/faster-whisper-small/resolve/main/$f; done
cd ..
curl -L -O https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf
cd ..
docker compose --profile local-llm up --build
```

Then pick "Whisper (local, no key)" and "Local model" in the top bar. Quality is low: the local LLM extracted 5 of 204 test phrases correctly (the rules parser, 138), and local Whisper is usable for Hindi and English but poor for Bengali. Use it to show keyless AI, not for the main demo. Details: `models/README.md`.

## Hackathon: India Runs on Voice (Scaler x Wispr Flow)

Theme: Livelihoods and small business (Round 2 prototype). Demo video: add link before submitting. Pitch deck: `NirmaanVoiceKit-Pitch-Deck.pdf`.

## Configuration

Copy `.env.example` to `.env` and fill in only what you need. Put comments on their own line, never after a value. `.env` is git-ignored.

| Variable | Purpose |
|---|---|
| `SARVAM_API_KEY` | Speech-to-text (Sarvam saaras:v4). Default STT when set |
| `WISPR_API_KEY` | Speech-to-text (Wispr Flow) |
| `OPENAI_API_KEY` | LLM extraction and replies. Default LLM when set |
| `ANTHROPIC_API_KEY` | LLM extraction and replies. Used when no OpenAI key is set |
| `STT_PROVIDER`, `LLM_PROVIDER` | Optional overrides: `sarvam`, `wispr`, `whisper_local` / `openai`, `anthropic`, `local`, `rules` |
| `LLM_MODEL` | Optional model name. Defaults: `gpt-4.1-mini`, `claude-haiku-5-5` |
| `CONNECTOR_WEBHOOK_URL` | Optional. Approved actions are POSTed here; a 2xx response counts as booked |
| `DB_PATH`, `TZ` | SQLite path (Docker: `/data/app.db`) and time zone (default `Asia/Kolkata`) |

The rest (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL_FILE`, `WHISPER_MODEL_DIR`, `WHISPER_THREADS`, `WISPR_LANGUAGES`) is explained in `.env.example`.

**Default selection:** speech is Sarvam, then Wispr, then local Whisper if its model is in `models/`, else none. The LLM is OpenAI, then Anthropic, then `rules`. The local LLM is never picked automatically. The STT and LLM dropdowns in the status strip switch providers at runtime (reset on restart); unavailable ones are disabled with the reason.

**Status labels** (status strip and `GET /api/health`): **live** (real provider with a key), **simulated** (the `rules` parser or the connector simulator), **key not set** (the stage fails with that note, never a crash).

## Development without Docker

```sh
cd backend && python3.12 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
.venv/bin/python -m pytest -q          # backend tests

cd frontend && npm install && npm run dev    # http://localhost:5173
npx tsc --noEmit && npm run build            # frontend checks
```

Ports: `3000` frontend (nginx, proxies `/api`), `8000` backend (health at `/api/health`, OpenAPI at `/docs`).

## Limits

- Prototype: SQLite, a single instance, no authentication, no manager decision step (an approved shortage is only raised as a requisition "to the manager").
- No real ERP is connected. The connector is a simulator unless `CONNECTOR_WEBHOOK_URL` is set.
- The Wispr Flow adapter is untested against the live API (no key; access is by approval). Anthropic was tested live with `claude-haiku-5-5`: 173 of 204 matrix phrases, where most misses are clarification questions and nothing was booked wrongly.
- Speech was tested on short generated and recorded clips (Hindi, Bengali, English), not real site audio or noise.
- The LLM can map a rare unknown material to a similar configured one, so review critical entries. Code still checks sites, units and stock.
- If your shell exports `ANTHROPIC_API_KEY` or `ANTHROPIC_BASE_URL`, those win over `.env` when you run the backend outside Docker.
