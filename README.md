# NirmaanVoiceKit

![NirmaanVoiceKit: voice layer for construction and realty software](NirmaanVoiceKit-Thumbnail.png)

NirmaanVoiceKit is a voice layer (SDK) for construction and realty companies, designed to sit on top of the software they already use. In the phone view you tap the mic and speak in any language: a stock receipt or issue, a stock question, a transfer, a check-in or check-out, a work-progress update. Speech is transcribed, an LLM extracts a structured command, deterministic code validates it against your own sites, materials, units, stock and checklist, shortages are raised to the manager as a requisition, and a labelled simulated connector books the result (no real ERP is connected). The phone shows a short friendly reply in the language you spoke; the right-hand panel shows every pipeline stage and what it received and produced.

**Submission files in this repository:**

- `NirmaanVoiceKit-Pitch-Deck.pdf`: the pitch deck (part of the submission).
- `idea.txt`: the idea, the problem and the voice-first product (part of the submission).
- `impact.txt`: who benefits, what changes, how success will be measured, and the main risks (part of the submission).
- `prompt.txt`: a single prompt, with the agent plan and every lesson learned, that rebuilds this whole app (part of the submission).

## No API keys? Start here

The app runs with no keys at all:

```sh
docker compose up --build        # then open http://localhost:3000
```

With no keys the LLM is the built-in `rules` parser (simulated, no AI, labelled on screen) and speech is a typed text box: open `http://localhost:3000/?text=1` or just use the box that appears when speech is unavailable. This is enough to walk through the whole flow with the sample phrases.

**To use AI locally without any API key** (optional, heavier, less accurate), download the local models once into `models/` and start the `local-llm` profile:

```sh
mkdir -p models/faster-whisper-small && cd models/faster-whisper-small
for f in config.json model.bin tokenizer.json vocabulary.txt; do curl -L -O https://huggingface.co/Systran/faster-whisper-small/resolve/main/$f; done
cd ..
curl -L -O https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf
cd ..
docker compose --profile local-llm up --build
```

Then pick the engines in the top bar: speech "Whisper (local, no key)" (chosen automatically when no key is set) and LLM "Local model" (never chosen automatically). Be aware of the quality: the small local LLM extracted correctly in only 5 of 204 test phrases, while the built-in rules parser passed 138, so use the local model to show keyless AI, not for the main demo. Local Whisper is usable for Hindi and English and poor for Bengali. Details are in "Local speech-to-text" and "Local model" below.

## Hackathon: India Runs on Voice (Scaler x Wispr Flow)

Theme: Livelihoods and small business. This is the Round 2 prototype submission. The organisers asked for:

- **Code on GitHub:** public, with a `docker-compose.yml` that starts the app with one command. It must start and show its main screen without any secret keys (features that need a key show "key not set"), and contain about 300+ lines of original code. Start with `docker compose up --build` (see Quick start).
- **Demo video on YouTube:** public or unlisted, 3 minutes or less. Link: add before submitting.
- **Pitch deck (PDF):** key points as text, covering problem and solution, who it is for, what it depends on, and the launch plan. Included: `NirmaanVoiceKit-Pitch-Deck.pdf`.
- **Live link:** optional. Add here if deployed.

## Quick start

```sh
docker compose up --build
```

Open http://localhost:3000. No `.env` is needed; the app starts without any keys and reports what is missing. On Colima, `docker-compose up --build` (standalone binary) also works. This starts only `backend` and `frontend`. The optional local model is not started (see Local model).

Without keys the app still runs: speech input is unavailable and the LLM is the built-in `rules` parser. Use "Try without a microphone" in the right panel to type or pick a sample phrase. Add keys to `.env` (see Configuration) for live speech and LLM.

Quiet start (one line of output; shows the log only if it fails): `scripts/up.sh`, or `scripts/up.sh --profile local-llm` to include the local model.

Stop and restart:

```sh
docker compose down                          # stop and remove containers (data volume is kept)
docker compose --profile local-llm down      # also stops the optional llm container
docker compose up --build                    # rebuild and start again
docker compose down -v                       # also deletes the saved database (setup and transactions)
```

First steps in the app: click "Load demo data" in the left panel, tap the mic and say "10 bags of cement received at Tower A".

## Ports

| Port | Service | Notes |
|---|---|---|
| 3000 | `frontend` | nginx serving the Vite build; proxies `/api` to the backend |
| 8000 | `backend` | FastAPI; health at `GET /api/health`, OpenAPI at `/docs` |
| 5173 | Vite dev server | `npm run dev` only; proxies `/api` to `localhost:8000` |
| 8080 | `llm` (local-llm profile) | internal to compose; publish it yourself if you want host access |

The backend stores SQLite at `/data/app.db` in the `appdata` named volume.

## Providers in the status strip

The status strip has an **STT** and an **LLM** dropdown. Each lists its providers; unavailable ones are disabled with the reason (for example `key not set`, or `unreachable` for the local model when its container is not running). Choosing a provider calls `POST /api/providers` and takes effect on the next request, but only when that provider is available. The choice is held in memory, so it resets to the env-based default on restart.

Default selection without overrides:

- **STT**: Sarvam if `SARVAM_API_KEY` is set, else Wispr if `WISPR_API_KEY` is set, else local Whisper if its model is in `models/`, else none (voice is unavailable; typed text still works).
- **LLM**: OpenAI if `OPENAI_API_KEY` is set, else Anthropic if `ANTHROPIC_API_KEY` is set, else the `rules` parser. The local model is never picked automatically; select it in the dropdown or set `LLM_PROVIDER=local`.

`STT_PROVIDER` and `LLM_PROVIDER` override these defaults.

**Anthropic**: set `ANTHROPIC_API_KEY`, then pick Anthropic in the LLM dropdown. Default model `claude-haiku-5-5` (smallest current Claude; override with `LLM_MODEL`). Extraction uses structured outputs (`output_config` json_schema); thinking is disabled and no sampling parameters are sent, because Haiku 5.5 rejects them. Written against the official docs (see the comment in `backend/app/llm/anthropic_llm.py`) and tested live with `claude-haiku-5-5` (see Limits).

## Configuration

### Environment variables

Copy `.env.example` to `.env` and fill in only what you need. Keep comments on their own lines: a `# comment` after a value is treated as part of the value by Docker (the backend ignores any value that starts with `#`). `.env` is git-ignored. Docker passes it to the backend; the frontend build does not read it.

| Variable | Purpose |
|---|---|
| `SARVAM_API_KEY` | Speech-to-text (Sarvam saaras:v4). Default STT when set |
| `WISPR_API_KEY` | Speech-to-text (Wispr Flow). Used when `STT_PROVIDER=wispr`, or when no Sarvam key is set |
| `OPENAI_API_KEY` | LLM extraction and replies. Default LLM when set |
| `ANTHROPIC_API_KEY` | LLM extraction and replies. Used when no OpenAI key is set |
| `LLM_BASE_URL` | OpenAI-compatible local server. Docker Compose fixes it to `http://llm:8080/v1`; set it yourself only when running the backend without Docker (see Local model) |
| `LLM_API_KEY` | Optional bearer key sent to the local server. Defaults to a placeholder, since the local server needs none. Your OpenAI key is never sent to the local server |
| `LLM_MODEL` | Optional model name, applied to whichever LLM is selected. Defaults: `gpt-4.1-mini` (OpenAI), `claude-haiku-5-5` (Anthropic), `local` (local server) |
| `LLM_MODEL_FILE` | Optional. GGUF file name in `models/` served by the `llm` container. Default `qwen2.5-0.5b-instruct-q4_k_m.gguf` |
| `STT_PROVIDER` | Optional override: `sarvam`, `wispr` or `whisper_local` |
| `WHISPER_MODEL_DIR` | Folder of the local Whisper model. Default `/models/faster-whisper-small` (see Local speech-to-text) |
| `LLM_PROVIDER` | Optional override: `openai`, `anthropic`, `local` or `rules` |
| `CONNECTOR_WEBHOOK_URL` | Optional. When set, approved actions are POSTed here; a 2xx response counts as booked |
| `WISPR_LANGUAGES` | Optional. Comma-separated language hint list sent to Wispr Flow. Default `en,hi,bn,ta,te,mr,gu,kn,ml,pa,ur`; empty means auto-detect |
| `WHISPER_THREADS` | Optional. CPU threads for local Whisper |
| `TZ` | Optional. Time zone for attendance times. Default `Asia/Kolkata` |
| `DB_PATH` | SQLite file path. Default `backend/data/app.db`; the Docker image sets `/data/app.db` |

### Setup in the app

The **Setup and stock** panel (on narrow screens, the toggle button) manages the data the voice commands are checked against:

- **Sites**: add or delete. A site with transactions cannot be deleted until you reset transactions.
- **Materials**: per site, with a name, unit and opening stock. A material with ledger entries cannot be deleted, and its unit cannot be changed.
- **Units**: a fixed list (`BAG`, `NOS`, `KG`, `TON`, `LITRE`) defined in `backend/app/units.py`. Pick one per material; the list is not editable in the UI. Mass units convert between KG and TON.
- **Demo data**: "Load demo data" adds Tower A, B and C with sample cement, steel, sand, bricks and paint. Existing rows are kept.
- **Reset transactions** clears actions and the stock ledger but keeps setup. **Wipe setup** also deletes all sites and materials.

## Live, simulated, or key not set

The status strip and `GET /api/health` report each part as one of:

- **live**: a real provider is selected and its key is set (or the local server is reachable).
- **simulated**: nothing external is used. The LLM is the built-in `rules` parser, or the connector is the built-in simulator. Responses are marked `simulated`.
- **key not set**: the selected provider's key is missing. The stage shows as failed with the note `key not set`. The connector shows `live (webhook)` when `CONNECTOR_WEBHOOK_URL` is set.

## Replies in your language

After each action, the LLM rewrites the app's English result message as one or two short sentences in the language and script you spoke. The facts come from code, not the LLM. A guard compares the numbers in the reply with the English message and, on any difference, a failure, a timeout or a missing key, the phone shows the English message instead. The right panel shows both texts, which provider wrote the reply, and its measured time.

Token budget: prompts are short, outputs are capped (150 tokens for extraction, 80 for replies). Parameters adapt to the model family: `gpt-6` and `gpt-5.x` get `reasoning_effort: "none"` (without it they spend the whole cap on hidden reasoning and return nothing), `gpt-5` mini and nano get `minimal`, and `gpt-4o` or `gpt-4.1` models get plain `temperature: 0`. In our 14-case check, gpt-4.1-mini scored 14, gpt-6-luna 14, gpt-4o-mini 13 and gpt-5.4-nano 13.

## Demo video

The "How it works" section embeds a YouTube video when `VITE_DEMO_VIDEO_ID` is set to its video id at build or dev time (for example `VITE_DEMO_VIDEO_ID=abc123 npm run dev`). When unset, it shows a placeholder. The frontend Dockerfile has no build argument for this variable, so the Docker image shows the placeholder unless you add one.

## Development without Docker

Backend (Python 3.12):

```sh
cd backend
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Tests and checks:

```sh
cd backend && .venv/bin/python -m pytest -q
cd frontend && npx tsc --noEmit && npm run build
```

Frontend (separate terminal):

```sh
cd frontend
npm install
npm run dev        # http://localhost:5173
```

## Local speech-to-text (optional, no key)

A keyless speech-to-text fallback using [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (OpenAI Whisper weights, CPU, int8). It is a separate option named "Whisper (local, no key)". It is **not** Wispr Flow and is never labelled as Wispr. Put the model in `models/`; nothing is downloaded automatically:

```sh
mkdir -p models/faster-whisper-small && cd models/faster-whisper-small
for f in config.json model.bin tokenizer.json vocabulary.txt; do curl -L -O https://huggingface.co/Systran/faster-whisper-small/resolve/main/$f; done
cd ../..
docker compose up -d      # restart so the backend sees the model; no rebuild is needed if the image is current
```

The STT dropdown then enables "Whisper (local, no key)", and it is picked automatically when no Sarvam or Wispr key is set. A smaller model (`Systran/faster-whisper-base`, 145 MB, set `WHISPER_MODEL_DIR=/models/faster-whisper-base`) is faster and less accurate. The small model is 484 MB on disk.

What we measured on this machine (CPU, Docker VM with 2 GB of memory), on generated speech clips, not real site audio:

- Hindi: understandable (`आज साइत पर दस भोरी सीमेंट आया है` for "आज साइट पर दस बोरी सीमेंट आया है"), about 4 to 5 s for a 3 s clip, backend memory about 0.5 GB.
- Indian-English text-to-speech clips: poor.
- Bengali: unusable. The same clip that Sarvam transcribed correctly in about 0.5 s came out as garbage in another script and took 25 s.
- Language is detected among English and the Indian languages Whisper supports (a 1-second English clip was otherwise detected as Japanese).

So local Whisper is a keyless Hindi and English fallback and a way to show the adapter works offline. It is not a replacement for Sarvam on Indian languages. Misheard words usually fail validation ("Unknown site", "Unknown material") instead of booking a wrong record.

## Local model (optional, `local-llm` profile)

**Important:** a plain `docker compose up --build` does not start a local model, and switching the LLM dropdown does not start one either. "Local model" stays disabled with the reason `unreachable` until you start the opt-in `llm` container. This keeps the default start fast and light.

The `llm` container (llama.cpp server) serves a GGUF file that you put in `./models`. It never downloads anything. `models/` is git-ignored and is mounted read-only.

```sh
cd models
curl -L -O https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf
cd ..
docker compose --profile local-llm up -d     # adds the llm container next to backend and frontend
docker compose ps                            # wait until llm is healthy, then pick "Local model" in the dropdown
```

Run each `curl` on its own line without trailing comments, or the shell passes them to `curl` as extra arguments. The file is 491 MB. To serve a different GGUF from `models/`, set `LLM_MODEL_FILE=<file>.gguf` before the command. If the container exits, run `docker compose logs llm`; a wrong file name is the usual cause. Stop it with `docker compose --profile local-llm down`.

Cost: while the container is up, the model is held in memory inside the Docker VM (roughly the file size). CPU is used only while it answers a request, and calls to OpenAI or Anthropic are unaffected. These memory figures are estimates, not measured. Details: `models/README.md`. The 14-case eval is `scripts/eval_local_llm.py`.

Measured on Apple Silicon via Colima (CPU only), current `prompt.py`, `json_schema` response format, temperature 0:

| Model (HF repo, Q4) | Size | Extract (of 14) | Avg latency | Reply hi/bn |
|---|---|---|---|---|
| Qwen/Qwen2.5-0.5B-Instruct-GGUF | 491 MB | 4 | 5.3 s | wrong language both |
| ggml-org/gemma-3-270m-it-qat-GGUF | 241 MB | 0 | 1.0 s | wrong both |
| bartowski/SmolLM2-360M-Instruct-GGUF | 271 MB | 0 | 1.3 s | wrong both |
| Qwen/Qwen2.5-1.5B-Instruct-GGUF (over budget) | 1117 MB | 3 | 33 s (noisy) | wrong language both |

Result: no model under 700 MB passed our extraction test. They mislabel intent, invent units or copy prompt text, and answer replies in English. The 1.5B model also failed with this prompt. Keep OpenAI or Anthropic, or the `rules` parser, for the demo. Untested: Gemma 3 1B and Llama 3.2 1B (about 800 MB each, over budget) and 3B+ models (about 2 GB), which may need a shorter prompt or few-shot examples.

## Limits

- Prototype. SQLite, a single instance, no authentication, and no manager decision step: a shortage the user approves is only raised as a requisition "to the manager".
- Approving a shortage raises a requisition for the short quantity only. It does not issue the stock that was available.
- Built: receipt, issue, stock query (one, several or all items), transfer, shortage requisition, attendance with phone location (a flag, never a block), and checklist progress. Returns are not built.
- Speech was tested on short generated and recorded clips (Sarvam for Hindi and Bengali, local Whisper for Hindi and English), not on real site audio or noise.
- The LLM can map a rare unknown material to a similar configured one (in our phrase matrix, Hindi "बजरी" (gravel) was read as Sand twice). Unknown-material rejections are reliable for clearly different words and unit checks still apply, but review critical entries.
- Non-ASCII site names that differ only by letter case (for example "Éclair" and "éclair") are not treated as the same site.
- No real ERP is connected. The default connector is a simulator; nothing is written to an ERP unless `CONNECTOR_WEBHOOK_URL` is set and returns 2xx.
- The `rules` parser is a simulator, not an AI model. It covers only the scripted scenarios in English, Hindi and Bengali.
- The Wispr Flow adapter is untested against its live API (no key; access is by approval). The Anthropic adapter was tested live with `claude-haiku-5-5`: 8 of 8 spot checks and 173 of 204 phrases in the e2e matrix, where most misses are clarification questions instead of rejections and nothing was booked wrongly.
- If your shell already exports `ANTHROPIC_API_KEY` or `ANTHROPIC_BASE_URL`, those win over `.env` when you run the backend outside Docker (python-dotenv does not override existing variables). Unset them before testing a key from `.env`.
- Local models under 700 MB failed our extraction test (table above).
- Wispr receives WAV audio converted by ffmpeg (included in the backend image).
