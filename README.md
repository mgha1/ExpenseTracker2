# Full-Stack Expense Tracker (Frontend + MCP + Agent)

## Structure
- `frontend/`: React + Vite + Tailwind + Recharts
- `mcp-server/`: Python FastMCP server (in-memory), runs on `8001`
- `agent/`: Python FastAPI + Anthropic tool-use agent, runs on `8000`
- `run.sh`: starts all three services together

## Quick Start
```bash
cd /Users/patilmeghana/Documents/Projects/Volunteering2/project2Expensetracker
./run.sh
```

## URLs
- Frontend: `http://127.0.0.1:5173`
- Agent API: `http://127.0.0.1:8000`
- MCP endpoint: `http://127.0.0.1:8001/mcp`

## Anthropic setup
1. Copy env:
   ```bash
   cp agent/.env.example agent/.env
   ```
2. Set `ANTHROPIC_API_KEY` in `agent/.env`
3. Restart `./run.sh`

If the API key is missing, the agent still works with deterministic parsing and summary fallback.

## Test prompts
- `I spent 500 on food and 200 on transport this week`
- `Show my spending summary`
- `What is my largest spend?`
- `Give me 3 practical savings suggestions`
