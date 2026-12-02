"""Buildings from the game config (catalog.json, tools/extract_gamedata.py): factories with
their recipes and slot upgrades, mines, the warehouse and the repair stations.

Prices are in tools (spatula, angle grinder, jackhammer) and sometimes other resources.
A factory's price on a slot level buys the next one; a mine's, warehouse's or station's
price on a level is what that level costs.
"""
from web import tasks
from web.gamedata import CAT, nice, text

TOOLS = ("spatula_supply", "angle_grinder_supply", "jackhammer_supply")
MAX_LEVEL = tasks.MAX_LEVEL


def cost(price):
    """{resource: amount} -> [{resource, amount}], tools first."""
    order = {t: i for i, t in enumerate(TOOLS)}
    return [{"resource": tasks.resource(rid), "amount": n}
            for rid, n in sorted((price or {}).items(), key=lambda kv: (order.get(kv[0], 9), kv[0])) if n]


def total(prices):
    out = {}
    for price in prices:
        for rid, n in (price or {}).items():
            out[rid] = out.get(rid, 0) + n
    return out


def recipe(recipe_id):
    r = CAT.get("recipes", {}).get(recipe_id)
    if not r:
        return None
    return {"id": recipe_id, "seconds": r["seconds"],
            "inputs": [{"resource": tasks.resource(rid), "amount": n} for rid, n in r["inputs"]],
            "output": {"resource": tasks.resource(r["output"][0]), "amount": r["output"][1]}}


def _event_region(event_id):
    region = (CAT.get("passes", {}).get(event_id) or {}).get("region")
    return tasks.region_name(region) if region else None


def _picture(folder, entry):
    return f"/static/{folder}/{entry['file']}" if entry.get("file") else None


def factories():
    """Main factories by unlock level, then event ones."""
    out = []
    for fid, f in CAT.get("factories", {}).items():
        slots = [dict(s, cost=cost(s["price"])) for s in f["slots"]]
        out.append({"id": fid, "name": nice(text(f["name_key"])) or tasks.humanize(fid),
                    "picture": _picture("factories", f), "level": f["level"],
                    "event": _event_region(f["event"]) if f.get("event") else None,
                    "recipes": [r for r in (recipe(rid) for rid in f["recipes"]) if r],
                    "slots": slots, "total": cost(total(s["price"] for s in f["slots"]))})
    return sorted(out, key=lambda f: (bool(f["event"]), f["level"] or 0, f["name"]))


def mines():
    """[(region name, is main region, [mine])] in the game's region order."""
    groups = {}
    for mid, m in CAT.get("mines", {}).items():
        levels = [dict(lv, cost=cost(lv["price"]),
                       per_hour=round(3600 * (lv["refill"] or 0) / lv["refill_secs"]) if lv.get("refill_secs") else None)
                  for lv in m["levels"]]
        groups.setdefault(m["region"], []).append({
            "id": mid, "name": nice(text(m["name_key"])) or tasks.humanize(mid),
            "desc": text(m.get("desc_key")), "picture": _picture("mines", m),
            "resource": tasks.resource(m["resource"]),
            "after": tasks.task_label(m["after"]) if m.get("after") else None,
            "levels": levels, "total": cost(total(lv["price"] for lv in m["levels"]))})
    main = [rid for rid, _unlock in tasks.MAIN_REGIONS]
    order = main + sorted(set(groups) - set(main))
    return [(tasks.region_name(rid), rid in main, sorted(groups[rid], key=lambda m: m["name"]))
            for rid in order if rid in groups]


def storage():
    """Warehouse levels with the running total of what they cost."""
    rows, spent = [], {}
    for i, lv in enumerate(CAT.get("storage", [])):
        spent = total([spent, lv["price"]])
        rows.append({"level": i + 1, "capacity": lv["capacity"], "player_level": lv["player_level"],
                     "cost": cost(lv["price"]), "spent": cost(spent)})
    return rows


def repair_stations():
    """Stations of the regions in the game now (others open above the level cap)."""
    regions = CAT.get("regions", {})
    out = []
    for sid, st in CAT.get("repair", {}).items():
        reg = regions.get(st["region"]) or {}
        if reg.get("unavailable") or (st["open_level"] or 0) > MAX_LEVEL:
            continue
        out.append({"id": sid, "region": tasks.region_name(st["region"]), "order": reg.get("order") or 99,
                    "open_level": st["open_level"], "slots": st["slots"],
                    "levels": [dict(lv, cost=cost(lv["price"])) for lv in st["levels"]],
                    "total": cost(total(lv["price"] for lv in st["levels"]))})
    return sorted(out, key=lambda s: s["order"])
