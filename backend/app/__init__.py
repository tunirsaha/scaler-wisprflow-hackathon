"""NirmaanVoiceKit backend package."""

import os as _os

# A .env copied from a template can leave "# comment" text as a value (Docker keeps it). Treat those as unset.
for _k in ("SARVAM_API_KEY", "WISPR_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL",
           "LLM_MODEL_FILE", "LOCAL_MODEL_FILE", "STT_PROVIDER", "LLM_PROVIDER", "CONNECTOR_WEBHOOK_URL", "WHISPER_MODEL_DIR"):
    if _os.environ.get(_k, "").lstrip().startswith("#"):
        del _os.environ[_k]
