#!/usr/bin/env bash
# Run from the repository root, in a shell with the valid OPENAI_API_KEY.
# Fixed development recipe; never changes the frozen data configuration.
set -eu
if [ "$#" -ne 1 ]; then
  echo 'Usage: bash scripts/run_b1_luna_pilot.sh NEW_OUTPUT_DIRECTORY' >&2
  exit 2
fi
exec .venv/bin/faultline b1 \
  --selection pilot --execute --model gpt-6-luna \
  --reasoning-effort none --max-summary-bytes 24000 \
  --records-per-source 2 --max-output-tokens 1200 \
  --input-usd-per-million 0.10 --output-usd-per-million 0.50 \
  --output "$1"
