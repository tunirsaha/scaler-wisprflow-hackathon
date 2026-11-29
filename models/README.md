# Local models

Put a GGUF model file in this folder. The `llm` service (profile `local-llm`) serves it read-only at `/models`. Model files are git-ignored.

## Download

```bash
cd models
curl -L -O https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf   # 491 MB
```

## Run

```bash
# default file: qwen2.5-0.5b-instruct-q4_k_m.gguf
docker compose --profile local-llm up -d
# another file:
LLM_MODEL_FILE=<your-file>.gguf docker compose --profile local-llm up -d
```

Then pick "Local model" in the LLM dropdown. It stays disabled with the reason "unreachable" until the `llm` container is healthy.

## Honest note

In our test, models under 700 MB (and a 1.1 GB Qwen2.5-1.5B) extracted correctly in only 0 to 4 of 14 cases and often replied in the wrong language. Use the local option to show the adapter works, not for the demo flow.

## Whisper (local speech-to-text)

Folder `models/faster-whisper-small/` with `config.json`, `model.bin` (484 MB), `tokenizer.json`, `vocabulary.txt`. Download commands and measured quality: see "Local speech-to-text" in the root README. The backend container mounts `models/` read-only at `/models`.
