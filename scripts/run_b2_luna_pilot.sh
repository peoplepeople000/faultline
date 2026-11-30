#!/usr/bin/env bash
# Explicit paid execution. Run at repository root in a shell with a valid key.
set -eu
if [ "$#" -ne 1 ]; then
  echo 'Usage: bash scripts/run_b2_luna_pilot.sh NEW_OUTPUT_DIRECTORY' >&2
  exit 2
fi
exec .venv/bin/faultline b2 \
  --selection pilot --execute --model gpt-6-luna --reasoning-effort none --constrain-output \
  --max-summary-bytes 24000 --records-per-source 2 --max-output-tokens 1200 \
  --max-model-calls 8 --max-tool-calls 12 --max-context-bytes 96000 \
  --max-total-input-bytes 384000 --max-tool-result-bytes 8000 \
  --input-usd-per-million 0.10 --output-usd-per-million 0.50 \
  --output "$1"
