# E2E scripts

All run against scratch instances only. Never point them at ports 8000/3000.

Scratch backend (from `backend/`):
`DB_PATH=/tmp/e2e.db CONNECTOR_WEBHOOK_URL= .venv/bin/python -m uvicorn app.main:app --port 8790 --log-level warning`

- `fuzz_api.py`: `backend/.venv/bin/python scripts/e2e/fuzz_api.py --seed 1 --ops 2500` (also `--probes` for targeted checks). Wipes the scratch DB.
- `llm_matrix.py`: `backend/.venv/bin/python scripts/e2e/llm_matrix.py --scratch /tmp/matrix`. In-process, real OpenAI (cap 350 extract calls, 6 workers), then a rules-parser sample. Needs a key in the repo `.env`.
- `ui_flows.mjs`: `node scripts/e2e/ui_flows.mjs /tmp/shots` with the scratch backend running. Starts/removes its own vite on 5290 and `frontend/vite.e2e.config.mjs`; Chrome path optional 2nd arg.

Other LLM providers: `MATRIX_LLM=local LLM_BASE_URL=http://llm:8080/v1 python scripts/e2e/llm_matrix.py ...` (run it inside the backend container when the local model is on the compose network). Same phrases, same checks.
