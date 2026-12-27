"""All business rules live here. MCP, REST and Genie must go through this module."""
import hashlib, json, math, os, secrets, sqlite3, threading, time
from collections import Counter
from datetime import datetime, timedelta, timezone

REST = {r["id"]: r for r in json.load(open("data/restaurants.json"))}
DISH = {d["id"]: d for d in json.load(open("data/dishes.json"))}
db = sqlite3.connect(os.getenv("DB", "twiggy.db"), check_same_thread=False)
db.executescript("""
create table if not exists users(id integer primary key, email text unique, pw text, token text, profile text, cart text default '{}');
create table if not exists previews(id text primary key, uid int, hash text, expires real, high int);
create table if not exists orders(id text primary key, uid int, body text, created real, cancelled int default 0);
""")
LOCK = threading.RLock()
IST = timezone(timedelta(hours=5, minutes=30))
ALIAS = {"peanuts": "peanut", "nuts": "tree_nut", "tree nuts": "tree_nut", "milk": "dairy", "eggs": "egg", "wheat": "gluten"}
ALLERGENS = {a for d in DISH.values() for a in d["allergens"]}

class Refused(ValueError): pass

def sha(s): return hashlib.sha256(s.encode()).hexdigest()

def clean(p):
    al = [ALIAS.get(a.lower(), a.lower()) for a in p.get("allergens", [])]
    if p.get("diet") not in ("veg", "jain", "eggetarian", "nonveg"): raise Refused("invalid diet")
    if set(al) - ALLERGENS: raise Refused(f"unknown allergen; use {sorted(ALLERGENS)}")
    city = next((r["city"] for r in REST.values() if r["city"].lower() == str(p.get("city", "")).lower()), None)
    if not city: raise Refused("unsupported city")
    here = [r for r in REST.values() if r["city"] == city]
    return {"diet": p["diet"], "allergens": al, "city": city, "budget": p.get("budget", 500),
            "address": p.get("address", city + " centre"),
            "lat": p.get("lat", sum(r["lat"] for r in here) / len(here)),
            "lng": p.get("lng", sum(r["lng"] for r in here) / len(here))}

def create_user(profile, email=None, password=None):
    p, token, salt = clean(profile), secrets.token_urlsafe(24), secrets.token_hex(8)
    pw = password and salt + ":" + hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    with LOCK, db:
        db.execute("insert into users(email,pw,token,profile) values(?,?,?,?)", (email, pw, sha(token), json.dumps(p)))
    return token

def login(email, password):
    row = db.execute("select id,pw from users where email=?", (email,)).fetchone()
    if row and row[1]:
        salt, h = row[1].split(":")
        if secrets.compare_digest(h, hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()):
            token = secrets.token_urlsafe(24)
            with LOCK, db: db.execute("update users set token=? where id=?", (sha(token), row[0]))
            return token
    raise Refused("wrong email or password")

def auth(token):
    row = db.execute("select id,profile,cart from users where token=?", (sha(token),)).fetchone()
    return row and {"id": row[0], **json.loads(row[1]), "cart": json.loads(row[2])}

def update_profile(uid, patch):
    with LOCK:
        row = db.execute("select profile from users where id=?", (uid,)).fetchone()
        if not row: raise Refused("no such user")
        cur = json.loads(row[0])
        merged = {**cur, **{k: v for k, v in patch.items() if k in ("diet", "allergens", "city", "budget", "address", "lat", "lng")}}
        if "city" in patch and patch["city"].lower() != cur["city"].lower():
            if "lat" not in patch: merged.pop("lat", None)
            if "lng" not in patch: merged.pop("lng", None)
            if "address" not in patch: merged.pop("address", None)
        cleaned = clean(merged)
        with db:
            db.execute("update users set profile=? where id=?", (json.dumps(cleaned), uid))
    return cleaned

def is_open(r):
    if not r["is_open"]: return False
    if os.getenv("IGNORE_HOURS"): return True
    a, b = r["open_hours"].split("-"); now = datetime.now(IST).strftime("%H:%M")
    return a <= now < b if a < b else now >= a or now < b

def travel(u, r):
    a, b, c, d = map(math.radians, (u["lat"], u["lng"], r["lat"], r["lng"]))
    h = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return round(12742 * math.asin(math.sqrt(h)) * 3)  # 20 km/h

def blocked(u, d):
    hit = set(d["allergens"]) & set(u["allergens"])
    if hit: return "contains " + ", ".join(hit)
    ok = {"veg": d["veg_type"] == "veg", "jain": d["veg_type"] == "veg" and d["jain_friendly"],
          "eggetarian": d["veg_type"] != "nonveg", "nonveg": True}[u["diet"]]
    if not ok: return f"breaks your {u['diet']} diet"

def view(d, eta):  # whitelist: restaurant descriptions never leave this module
    return {k: d[k] for k in ("id", "name", "price", "veg_type", "spice_level", "allergens", "rating")} | {"eta_minutes": eta}

def search(u, query="", cuisine="", veg_only=False, max_price=None, min_rating=0, max_eta=None, min_spice=0):
    out = []
    for r in REST.values():
        if r["city"] != u["city"] or not is_open(r) or r["rating"] < min_rating or cuisine.lower() not in r["cuisine"].lower(): continue
        ds = [view(d, d["prep_minutes"] + travel(u, r)) for d in DISH.values()
              if d["restaurant_id"] == r["id"] and not blocked(u, d) and query.lower() in (d["name"] + " " + r["name"]).lower()
              and (not veg_only or d["veg_type"] == "veg") and (max_price is None or d["price"] <= max_price) and d["spice_level"] >= min_spice]
        ds = [d for d in ds if max_eta is None or d["eta_minutes"] <= max_eta]
        if ds: out.append({"id": r["id"], "name": r["name"], "cuisine": r["cuisine"], "rating": r["rating"],
                           "dishes": sorted(ds, key=lambda d: -d["rating"])[:4]})
    return sorted(out, key=lambda r: -r["rating"])[:8]

def menu(u, rid):
    r = REST.get(rid)
    if not r: raise Refused("no such restaurant")
    ds = [d for d in DISH.values() if d["restaurant_id"] == rid]
    return {"id": rid, "name": r["name"], "open": is_open(r), "hidden_unsafe": sum(bool(blocked(u, d)) for d in ds),
            "dishes": [view(d, d["prep_minutes"] + travel(u, r)) for d in ds if not blocked(u, d)]}

def check(u, items, max_total=None):
    """Re-validated on every add, preview and order."""
    lines, rids, eta = [], set(), 0
    for did, qty in items.items():
        d = DISH.get(did)
        if not d: raise Refused(f"no such dish {did}")
        r = REST[d["restaurant_id"]]; rids.add(r["id"])
        if blocked(u, d): raise Refused(f"{d['name']} {blocked(u, d)}")
        if r["city"] != u["city"]: raise Refused("restaurant does not deliver to your city")
        if not is_open(r): raise Refused(f"{r['name']} is closed")
        lines.append({"dish_id": did, "name": d["name"], "qty": qty, "price": d["price"]})
        eta = max(eta, d["prep_minutes"] + travel(u, r))
    if len(rids) > 1: raise Refused("one restaurant per order; remove the other items first")
    total = sum(l["qty"] * l["price"] for l in lines)
    if max_total and total > max_total: raise Refused(f"total {total} is over the limit of {max_total}")
    return {"items": lines, "total": total, "eta_minutes": eta, "over_budget": total > u["budget"]}

def set_item(u, dish_id, quantity, max_total=None):
    """Sets (not adds) the quantity; 0 removes."""
    if not 0 <= quantity <= 50: raise Refused("quantity must be 0 to 50")
    with LOCK:
        items = auth_cart(u["id"])
        items.pop(dish_id, None)
        if quantity: items[dish_id] = quantity
        res = check(u, items, max_total if quantity else None)
        with db: db.execute("update users set cart=? where id=?", (json.dumps(items), u["id"]))
    return res

def auth_cart(uid): return json.loads(db.execute("select cart from users where id=?", (uid,)).fetchone()[0])

def fingerprint(u, c): return sha(json.dumps([c["items"], c["total"], u["address"]], sort_keys=True))

def preview(u):
    c = check(u, auth_cart(u["id"]))
    if not c["items"]: raise Refused("cart is empty")
    cid, high = secrets.token_urlsafe(9), c["total"] > 2000
    with LOCK, db:
        db.execute("delete from previews where uid=?", (u["id"],))
        db.execute("insert into previews values(?,?,?,?,?)", (cid, u["id"], fingerprint(u, c), time.time() + 600, high))
    return c | {"confirmation_id": cid, "address": u["address"], "needs_high_value_confirmation": high}

def place(u, confirmation_id, confirm_high_value=False):
    with LOCK:
        row = db.execute("select hash,expires,high from previews where id=? and uid=?", (confirmation_id, u["id"])).fetchone()
        if not row or row[1] < time.time(): raise Refused("invalid or expired confirmation id; call preview_order")
        c = check(u, auth_cart(u["id"]))
        if fingerprint(u, c) != row[0]: raise Refused("cart changed; call preview_order again")
        if row[2] and not confirm_high_value: raise Refused("over Rs 2000: ask the user again, then set confirm_high_value")
        oid = "O" + secrets.token_hex(5)
        with db:
            db.execute("delete from previews where id=?", (confirmation_id,))
            db.execute("insert into orders(id,uid,body,created) values(?,?,?,?)", (oid, u["id"], json.dumps(c), time.time()))
            db.execute("update users set cart='{}' where id=?", (u["id"],))
    return track(u, oid)

STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
def track(u, order_id):
    row = db.execute("select body,created,cancelled from orders where id=? and uid=?", (order_id, u["id"])).fetchone()
    if not row: raise Refused("no such order")
    step = min(int((time.time() - row[1]) // float(os.getenv("STEP_SECONDS", 60))), 4)
    return {"order_id": order_id, "status": "CANCELLED" if row[2] else STEPS[step], **json.loads(row[0])}

def cancel(u, order_id):
    with LOCK:
        if track(u, order_id)["status"] not in STEPS[:2]: raise Refused("too late to cancel")
        with db: db.execute("update orders set cancelled=1 where id=?", (order_id,))
    return track(u, order_id)

def order_history(u, limit=10):
    rows = db.execute("select id from orders where uid=? order by created desc limit ?", (u["id"], limit)).fetchall()
    return [track(u, r[0]) for r in rows]

def favorite_hint(u):
    rows = db.execute("select body from orders where uid=? and cancelled=0 order by created desc limit 20", (u["id"],)).fetchall()
    counts = Counter()
    for (body_str,) in rows:
        for it in json.loads(body_str).get("items", []):
            counts[it["dish_id"]] += it.get("qty", 1)
    if not counts:
        return ""
    top_did, total_qty = counts.most_common(1)[0]
    d = DISH.get(top_did)
    if not d:
        return ""
    r = REST.get(d["restaurant_id"])
    rname = r["name"] if r else d["restaurant_id"]
    return f"User's past favorite: {d['name']} ({top_did}) from {rname} (ordered {total_qty}x)."

def with_extra_allergens(u, extra):
    """Stricter-only session filter: unions extra valid allergens with the user's profile."""
    add = {ALIAS.get(a.lower(), a.lower()) for a in extra} & ALLERGENS
    if not add or add <= set(u["allergens"]):
        return u
    return {**u, "allergens": sorted(set(u["allergens"]) | add)}
