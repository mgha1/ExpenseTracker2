#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
MCP_DIR="$ROOT_DIR/mcp-server"
AGENT_DIR="$ROOT_DIR/agent"
NPM_CACHE_DIR="$ROOT_DIR/.npm-cache"

mkdir -p "$NPM_CACHE_DIR"
export npm_config_cache="$NPM_CACHE_DIR"

cleanup() {
  echo "Stopping services..."
  kill ${FRONTEND_PID:-0} ${MCP_PID:-0} ${AGENT_PID:-0} 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[1/3] Setting up frontend..."
cd "$FRONTEND_DIR"
if [ ! -d node_modules ]; then
  npm install --cache "$NPM_CACHE_DIR"
fi

echo "[2/3] Setting up mcp-server venv..."
cd "$MCP_DIR"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt


deactivate

echo "[3/3] Setting up agent venv..."
cd "$AGENT_DIR"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt
if [ ! -f .env ]; then
  cp .env.example .env
fi

deactivate

echo "Starting MCP server on :8001"
cd "$MCP_DIR"
source .venv/bin/activate
python server.py > "$ROOT_DIR/mcp-server.log" 2>&1 &
MCP_PID=$!
deactivate

echo "Starting Agent server on :8000"
cd "$AGENT_DIR"
source .venv/bin/activate
python app.py > "$ROOT_DIR/agent.log" 2>&1 &
AGENT_PID=$!
deactivate

echo "Starting Frontend on :5173"
cd "$FRONTEND_DIR"
npm run dev > "$ROOT_DIR/frontend.log" 2>&1 &
FRONTEND_PID=$!

echo "Services running:"
echo "- Frontend: http://127.0.0.1:5173"
echo "- Agent:    http://127.0.0.1:8000"
echo "- MCP:      http://127.0.0.1:8001/mcp"
echo "Press Ctrl+C to stop all"

wait $FRONTEND_PID $MCP_PID $AGENT_PID
