#!/bin/sh
# Quiet start: build and start in the background, print one line on success, the log tail on failure.
# Usage: scripts/up.sh [compose args such as --profile local-llm]
cd "$(dirname "$0")/.." || exit 1
if command -v docker-compose >/dev/null 2>&1; then DC=docker-compose; else DC="docker compose"; fi
log=$(mktemp)
if $DC "$@" up -d --build >"$log" 2>&1; then
  echo "Up: http://localhost:3000  (logs: $DC logs -f)"
else
  tail -40 "$log"
  echo "Start failed; full output: $log" >&2
  exit 1
fi
