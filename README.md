# Twiggy Genie
Run: `pip install -r requirements.txt && python app.py` (MCP at http://localhost:8000/mcp)
Test token: `curl -X POST localhost:8000/api/eval/token -d '{"diet":"veg","allergens":[],"city":"Pune","budget":500}'`
MCP Inspector: `npx @modelcontextprotocol/inspector`, Streamable HTTP, header `Authorization: Bearer <token>`.
Tests: `PYTHONPATH=. pytest tests`. MCP check (server running): `python e2e.py`.
Env: DB, PORT, STEP_SECONDS, IGNORE_HOURS=1 (skips opening hours, not `is_open`).

Limitation: a confirmation id proves a preview happened, not that a human agreed. Genie enforces the human yes; external MCP clients rely on their own tool approval.
