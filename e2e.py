"""End-to-end MCP client verification over Streamable HTTP (/mcp)."""
import asyncio
import json
import os
import urllib.error
import urllib.request
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import core

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")


def post_json(path: str, payload: dict, token: str | None = None):
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


async def call_json(session: ClientSession, name: str, args: dict):
    res = await session.call_tool(name, args)
    if res.isError:
        return {"_error": res.content[0].text if res.content else "error"}
    if len(res.content) > 1:
        return [json.loads(c.text) for c in res.content]
    data = json.loads(res.content[0].text)
    if isinstance(data, dict) and "result" in data and isinstance(data["result"], list):
        return data["result"]
    return data


async def run():
    # 1. Unauthenticated /mcp must return 401
    code, _ = post_json("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert code == 401, f"Expected 401 without bearer, got {code}"

    # 2. Create two users via /api/eval/token
    s1, u1 = post_json("/api/eval/token", {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})
    s2, u2 = post_json("/api/eval/token", {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500})
    assert s1 == 200 and s2 == 200
    tok1, tok2 = u1["token"], u2["token"]

    async with streamablehttp_client(f"{BASE_URL}/mcp", headers={"Authorization": f"Bearer {tok1}"}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = {t.name for t in (await s.list_tools()).tools}
            expected = {
                "search_restaurants", "get_menu", "add_to_cart", "view_cart",
                "preview_order", "place_order", "track_order", "cancel_order",
            }
            assert expected <= tools, f"Missing tools: {expected - tools}"

            # 3. Search & menu
            found = await call_json(s, "search_restaurants", {"veg_only": True, "max_price": 400})
            if isinstance(found, dict) and "id" in found:
                found = [found]
            assert len(found) > 0, "Expected open veg restaurants in Bengaluru"
            rid = found[0]["id"]
            menu = await call_json(s, "get_menu", {"restaurant_id": rid})
            assert menu["open"] is True and len(menu["dishes"]) > 0
            did = menu["dishes"][0]["id"]

            # 4. Closed restaurant must be rejected
            closed_r = next(r for r in core.REST.values() if not r["is_open"] and r["city"] == "Bengaluru")
            closed_d = next(d for d in core.DISH.values() if d["restaurant_id"] == closed_r["id"] and d["veg_type"] == "veg" and "peanut" not in d["allergens"])
            err_closed = await call_json(s, "add_to_cart", {"dish_id": closed_d["id"], "quantity": 1})
            assert "_error" in err_closed, f"Closed restaurant should fail, got {err_closed}"

            # 5. Add, view, preview
            cart = await call_json(s, "add_to_cart", {"dish_id": did, "quantity": 1})
            assert len(cart["items"]) == 1
            viewed = await call_json(s, "view_cart", {})
            assert viewed["total"] == cart["total"]
            prev = await call_json(s, "preview_order", {})
            cid = prev["confirmation_id"]

            # 6. Fake confirmation_id must fail
            bad = await call_json(s, "place_order", {"confirmation_id": "fake-id"})
            assert "_error" in bad, "Fake confirmation_id must fail"

            # 7. Cross-user confirmation_id must fail
            async with streamablehttp_client(f"{BASE_URL}/mcp", headers={"Authorization": f"Bearer {tok2}"}) as (r2, w2, _):
                async with ClientSession(r2, w2) as s_other:
                    await s_other.initialize()
                    cross = await call_json(s_other, "place_order", {"confirmation_id": cid})
                    assert "_error" in cross, "Cross-user confirmation_id must fail"

            # 8. Place, track, cancel
            order = await call_json(s, "place_order", {"confirmation_id": cid})
            assert order["status"] == "PLACED"
            tracked = await call_json(s, "track_order", {"order_id": order["order_id"]})
            assert tracked["order_id"] == order["order_id"]
            cancelled = await call_json(s, "cancel_order", {"order_id": order["order_id"]})
            assert cancelled["status"] == "CANCELLED"

    print("ALL E2E MCP CHECKS PASSED (8 tools, 401, closed restaurant, fake & cross-user confirmation_id)")


if __name__ == "__main__":
    asyncio.run(run())
