# Twiggy Genie

MCP-enabled food delivery backend, remote Streamable HTTP MCP server, and streaming AI ordering web app across 6 Indian cities (120 restaurants, 3,000 dishes).

## Architecture

Single-service Python app (`Starlette` + `FastMCP` + `SQLite`) where **all business rules and guardrails live in `core.py`**:
* **Commerce API (`/api/*`):** Auth, profile (`GET/PATCH /api/profile`), search with Haversine ETA, menus, carts, previews, orders, SSE order-status push (`/api/orders/{id}/events`), and `/healthz`.
* **Remote MCP Server (`/mcp`):** Streamable HTTP with per-user Bearer auth and Pydantic output schemas for all 8 tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
* **Genie Web Agent (`/`, `/api/chat`, `/api/confirm`):** React + Tailwind streaming UI with visible tool calls, live cart, profile editor, preference memory (G2), live SSE order updates in chat (G3), and Hinglish support. The LLM **never** receives `place_order`—orders can only be placed after explicit user confirmation (`Yes` button or typing `"yes"` in chat), with a mandatory second confirmation above ₹2,000.

See [`ARCHITECTURE.md`](./ARCHITECTURE.md) for design details and walkthrough notes.

## Quick Start (Local)

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY="your_google_ai_studio_key"
export GEMINI_MODEL="gemini-3.5-flash-lite"
python app.py
