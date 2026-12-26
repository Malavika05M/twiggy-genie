# Prompt for Gemini (paste with core.py and app.py)
Extend this working project. Do not weaken or duplicate rules in core.py. Do one task at a time and give full files.
1. agent.py: POST /api/chat (SSE), auth by bearer token, Gemini tool calling over the MCP tools, keep history per user.
   - The model must NOT get place_order. After preview_order, the server stores the confirmation id and the UI shows the cart with a Yes button. Only a separate user request (POST /api/confirm) calls core.place. Over Rs 2000 needs a second Yes.
   - Ask one question only if required info is missing ("make it two" with empty cart, "something nice"). "Two" means set quantity 2.
   - Price limits in the user's text must be passed as max_price and max_total.
   - Allergies mentioned in chat must be respected even if absent from the profile (add a stricter-only session filter in core).
2. static/index.html: signup/login with profile form, streaming chat, visible tool calls, live cart panel, order status polling.
3. evals.py: run 25+ intents from data/intents.json through the agent. Verify against cart/DB state, not reply text. Report success, violations, avg tool calls, latency, cost. Include all distinct intents plus our own traps (restaurants R023, R041, R058, R096, R111, R118).
4. ARCHITECTURE.md, then deploy (Render: start `python app.py`; SQLite resets on redeploy, so use a disk or move to Postgres).
