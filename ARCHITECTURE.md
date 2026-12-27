# Twiggy Genie — Architecture

Twiggy Genie is a food-ordering backend, remote MCP server, and web agent built on a single Python (Starlette + FastMCP) service with a shared domain layer (`core.py`).

## System Overview

```text
┌───────────────────────────┐       ┌─────────────────────────────────┐
│  External MCP Clients     │       │  Genie Web UI (static/index.html)│
│  (Claude, Cursor, Inspect)│       │  React 18 + Tailwind + SSE      │
└─────────────┬─────────────┘       └───────────┬────────────┬────────┘
              │ Streamable HTTP /mcp            │ POST /api/chat (SSE)
              │ (Bearer token)                  │ POST /api/confirm
              ▼                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        app.py (Starlette + FastMCP)                 │
│  • 8 typed MCP tools (Pydantic output models)                       │
│  • REST API (/api/search, /menu, /cart, /preview, /place, /track)   │
│  • Auth Guard (Bearer token → SHA-256 lookup per user)              │
└───────────────────┬───────────────────────────────┬─────────────────┘
                    │                               │
                    │                               ▼
                    │                     ┌──────────────────────────┐
                    │                     │ agent.py (Gemini Tool    │
                    │                     │ Calling — 7 tools ONLY,  │
                    │                     │ NO place_order access)   │
                    │                     └─────────────┬────────────┘
                    ▼                                   ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      core.py (Single Source of Truth)               │
│  • Auth, per-user isolation, diet/allergen/budget/open-hours rules  │
│  • Haversine ETA = prep_minutes + travel(20 km/h)                   │
│  • Confirmation-ID state machine (preview → place)                  │
│  • Time-driven order simulator (PLACED → DELIVERED)                 │
└───────────────────────────────────┬─────────────────────────────────┘
                                    ▼
                           SQLite (twiggy.db)
                   users | previews | orders (seeded from data/)
