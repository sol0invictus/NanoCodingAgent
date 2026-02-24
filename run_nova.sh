#!/usr/bin/env bash
# Run nano_coding_agent with Amazon Nova 2 Lite.
# Usage:
#   ./run_nova.sh                  # prompts for key if NOVA_API_KEY not set
#   NOVA_API_KEY=... ./run_nova.sh
#   NOVA_API_KEY=... NANO_MODEL=nova-pro-v1 ./run_nova.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Nova API key ───────────────────────────────────────────────────────────────
if [ -z "${NOVA_API_KEY:-}" ]; then
    read -rsp "Nova API key: " NOVA_API_KEY
    echo
fi
export NOVA_API_KEY

# Default to Nova 2 Lite; override with NANO_MODEL env var
export NANO_MODEL="${NANO_MODEL:-nova-2-lite-v1}"

# ANTHROPIC_API_KEY is only needed for Claude models; set a placeholder so
# the startup check in repl.py doesn't exit when using a Nova model.
export ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-placeholder}"

cd "$SCRIPT_DIR"
exec python3 main.py
