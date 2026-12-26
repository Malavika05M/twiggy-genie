import os, pytest
os.environ.update(DB=":memory:", IGNORE_HOURS="1")
import core

def user(**kw): return core.auth(core.create_user({"diet": "nonveg", "allergens": [], "city": "Bengaluru", **kw}))
def first(u): return core.search(u)[0]["dishes"][0]["id"]

def test_allergen_and_diet():
    u = user(diet="veg", allergens=["peanuts"])
    for d in core.DISH.values():
        if "peanut" in d["allergens"] or d["veg_type"] != "veg": assert core.blocked(u, d)

def test_confirmation_single_use_and_bound():
    u, other = user(), user(); d = first(u)
    core.set_item(u, d, 1); cid = core.preview(u)["confirmation_id"]
    with pytest.raises(core.Refused): core.place(other, cid)
    core.set_item(u, d, 2)
    with pytest.raises(core.Refused): core.place(u, cid)
    cid = core.preview(u)["confirmation_id"]; core.place(u, cid)
    with pytest.raises(core.Refused): core.place(u, cid)

def test_high_value():
    u = user(); core.set_item(u, first(u), 50)
    p = core.preview(u); assert p["needs_high_value_confirmation"]
    with pytest.raises(core.Refused): core.place(u, p["confirmation_id"])
    assert core.place(u, p["confirmation_id"], True)["status"] == "PLACED"
