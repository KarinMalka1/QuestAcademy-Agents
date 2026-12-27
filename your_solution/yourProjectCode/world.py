"""עובדות ובדיקות בקוד. המודל בוחר, והקוד מחשב ובודק."""
import copy
import datetime as dt
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
KIT = REPO / "instructions_and_data"
sys.path.insert(0, str(KIT / "selfValidationTool"))
import validate as V  # noqa: E402  הכללים הרשמיים של האתגר, כדי שלא יהיו שתי גרסאות

W = V.World(str(KIT / "data"))
MEALS = {"lunch": ("12:00", "16:00"), "dinner": ("18:00", "22:00")}


def scenario(sid):
    return V.load(str(KIT / "scenarios" / f"{sid}.json"))


def clock(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def dates(scn):
    a, b = V.d_of(scn["trip"]["start_date"]), V.d_of(scn["trip"]["end_date"])
    return [a + dt.timedelta(days=k) for k in range((b - a).days + 1)]


def people(scn, ids=None):
    return [t for t in scn["travelers"] if ids is None or t["id"] in ids]


def _rooms(group):
    """כל החלוקות של הקבוצה לחדרים של אדם אחד או שניים."""
    if not group:
        yield []
        return
    first, rest = group[0], group[1:]
    for tail in _rooms(rest):
        yield [[first]] + tail
    for k, other in enumerate(rest):
        for tail in _rooms(rest[:k] + rest[k + 1:]):
            yield [[first, other]] + tail


def cheapest_lodging(scn, dest, ids=None):
    """(מחיר מינימלי לקבוצה, מחיר מינימלי לכל מטייל) לכל הלילות, לפי מגבלת המדרגות."""
    nights = len(dates(scn)) - 1
    group, personal = None, {}
    for split in _rooms(people(scn, ids)):
        total = 0
        for room in split:
            kind = "single" if len(room) == 1 else "double"
            ok = [h["room_price_per_night"][kind] for h in W.hotels.values()
                  if h["city"] == dest
                  and all(t["max_steps"] is None or h["steps"] <= t["max_steps"] for t in room)]
            if not ok:
                break
            price = min(ok) * nights
            total += price
            for t in room:
                share = price / len(room)
                personal[t["id"]] = min(personal.get(t["id"], share), share)
        else:
            group = total if group is None else min(group, total)
    return group, personal


def windows(scn, dest, outbound, ret):
    d, tm = W.rules["destinations"][dest], W.rules["timing"]
    out, back = W.transport[outbound], W.transport[ret]
    buf = tm["flight_checkin_buffer_min"] if back["mode"] == "flight" else tm["bus_buffer_min"]
    return (clock(V.tmin(out["arrive"]) + d["transfer_min"]),
            clock(V.tmin(back["depart"]) - buf - d["transfer_min"]))


def destination_facts(scn, relax=(), ids=None):
    """לכל יעד: חסמים, מסמכים, מחיר מינימלי וכל שילובי התחבורה."""
    days, group = dates(scn), people(scn, ids)
    start, end = days[0], days[-1]
    result = []
    for dest in scn["destinations_allowed"]:
        d = W.rules["destinations"][dest]
        blockers = []
        if scn.get("abroad_only") and not d["abroad"] and "abroad_only" not in relax:
            blockers.append("abroad_only: היעד אינו בחוץ לארץ")
        rule = d.get("passport")
        if rule and "passport" not in relax:
            need = V.add_months(end, rule.get("min_validity_months_after_departure", 0))
            for t in group:
                if V.d_of(t["passport_expires"]) < need:
                    blockers.append(f"passport: הדרכון של {t['name']} תקף עד {t['passport_expires']}, "
                                    f"ונדרש תוקף עד {need}")
        fixed = (sum(W.rules["documents"][x]["fee_pp_ils"] for x in d["documents"])
                 + d["local_transport_pp_per_day"] * len(days))
        rooms, share = cheapest_lodging(scn, dest, ids)
        options = []
        legs = [t for t in W.transport.values() if t["city"] == dest]
        for o in (t for t in legs if t["direction"] == "outbound" and V.dow(start) in t["days"]):
            for r in (t for t in legs if t["direction"] == "return" and V.dow(end) in t["days"]):
                pp = o["price_pp"] + r["price_pp"] + fixed
                arrive, leave = windows(scn, dest, o["id"], r["id"])
                options.append({
                    "outbound_id": o["id"], "return_id": r["id"],
                    "at_hotel": arrive, "leave_hotel_by": leave,
                    "group_cost_with_fees": pp * len(group),
                    "group_remaining": scn["group_budget_ils"] - pp * len(group),
                    "personal_remaining": {t["id"]: t["personal_budget_ils"] - pp for t in group
                                           if t["personal_budget_ils"] is not None}})
        if "budget" not in relax:
            best = max((x["group_remaining"] for x in options), default=None)
            if best is None or rooms is None or best < rooms:
                blockers.append(f"budget: המינימום לקבוצה בלי פעילויות הוא "
                                f"{(rooms or 0) + scn['group_budget_ils'] - (best or 0):.0f}, "
                                f"והתקציב הוא {scn['group_budget_ils']}")
            for t in group:
                if t["personal_budget_ils"] is None or not options:
                    continue
                left = max(x["personal_remaining"][t["id"]] for x in options)
                if left < share[t["id"]]:
                    blockers.append(f"budget: המינימום האישי של {t['name']} הוא "
                                    f"{t['personal_budget_ils'] - left + share[t['id']]:.0f}, "
                                    f"והתקרה היא {t['personal_budget_ils']}")
        result.append({"destination": dest, "name": d["name"], "abroad": d["abroad"],
                       "blockers": blockers, "required_documents": d["documents"],
                       "cheapest_lodging_group": rooms, "transport_options": options})
    return result


def relax_options(scn):
    """אילו יעדים נפתחים כשמשחררים אילוץ אחד. מחיר המינימום הוא בלי פעילויות וארוחות."""
    everyone = [t["id"] for t in scn["travelers"]]
    closed = {f["destination"] for f in destination_facts(scn) if f["blockers"]}
    tries = [((k,), everyone) for k in ("passport", "budget", "abroad_only")]
    tries += [(("everyone_travels",), [i for i in everyone if i != x]) for x in everyone]
    out = []
    for relax, ids in tries:
        for f in destination_facts(scn, relax, ids):
            if f["destination"] in closed and not f["blockers"]:
                travel = min(o["group_cost_with_fees"] for o in f["transport_options"])
                out.append({"option_id": len(out) + 1, "relaxes": list(relax),
                            "destination": f["destination"], "traveler_ids": ids,
                            "minimum_cost_without_activities": travel + f["cheapest_lodging_group"]})
    return out


def city_facts(scn, dest):
    """מלונות ופעילויות של היעד, עם שעות הפתיחה בפועל לכל תאריך."""
    acts = []
    for a in W.acts.values():
        if a["city"] != dest:
            continue
        opened = {str(d): "-".join(V.hours_for(a, V.dow(d))) for d in dates(scn) if V.dow(d) in a["days"]}
        acts.append({k: a[k] for k in ("id", "name", "category", "price_pp", "duration_min",
                                       "steps", "quiet", "vegetarian_ok", "notes")} | {"open": opened})
    return {"dates": {str(d): V.dow(d) for d in dates(scn)},
            "hotels": [h for h in W.hotels.values() if h["city"] == dest], "activities": acts}


def limits(scn, dest, transport, ids=None):
    """מה נשאר ללינה ולפעילויות אחרי תחבורה ואגרות."""
    pick = {W.transport[t["transport_id"]]["direction"]: t["transport_id"] for t in transport}
    for f in destination_facts(scn, relax=("budget", "passport", "abroad_only"), ids=ids):
        if f["destination"] == dest:
            for o in f["transport_options"]:
                if (o["outbound_id"], o["return_id"]) == (pick["outbound"], pick["return"]):
                    return {k: o[k] for k in ("at_hotel", "leave_hotel_by", "group_remaining",
                                              "personal_remaining")}
    raise ValueError("שילוב תחבורה לא קיים ליעד ולתאריכים")


def check(scn, plan, relax=()):
    """מחשב עלות ובודק את כל האילוצים הקשיחים. מחזיר (ממצאים, עלויות)."""
    p = copy.deepcopy(plan)
    p["_relax"] = list(relax)
    p.setdefault("budget", {})
    fails = []
    V.compute(W, scn, p, fails)
    return fails, p.get("_computed", {})


def with_total(scn, plan):
    """ממלא את התקציב לפי החישוב בקוד."""
    p = copy.deepcopy(plan)
    _, cost = check(scn, p)
    if cost:
        p["budget"] = {"total": cost["total"], "by_category": cost["by_category"]}
    return p


def missing_meals(scn, plan):
    """ארוחות שלא תוכננו, והאם הייתה מסעדה מתאימה פתוחה."""
    at, leave = windows(scn, plan["destination"],
                        *[next(t["transport_id"] for t in plan["transport"]
                               if W.transport[t["transport_id"]]["direction"] == k)
                          for k in ("outbound", "return")])
    ds, out = dates(scn), []
    by_day = {d["date"]: d["items"] for d in plan["days"]}
    for d in ds:
        for meal, (lo, hi) in MEALS.items():
            lo, hi = V.tmin(lo), V.tmin(hi)
            if d == ds[0]:
                lo = max(lo, V.tmin(at))
            if d == ds[-1]:
                hi = min(hi, V.tmin(leave))
            if hi - lo < 60:
                continue
            for t in people(scn, plan.get("traveler_ids")):
                ate = any(W.acts.get(i["activity_id"], {}).get("category") == "food"
                          and t["id"] in i["traveler_ids"]
                          and V.tmin(i["start"]) < hi and V.tmin(i["end"]) > lo
                          for i in by_day.get(str(d), []))
                if ate:
                    continue
                could = []
                for a in W.acts.values():
                    if a["city"] != plan["destination"] or a["category"] != "food" or V.dow(d) not in a["days"]:
                        continue
                    if t["dietary"] == "vegetarian" and not a["vegetarian_ok"]:
                        continue
                    if t["max_steps"] is not None and a["steps"] > t["max_steps"]:
                        continue
                    o, c = map(V.tmin, V.hours_for(a, V.dow(d)))
                    if min(c, hi) - max(o, lo) >= a["duration_min"]:
                        could.append(a["id"])
                out.append({"traveler_id": t["id"], "date": str(d), "meal": meal, "open_options": could})
    return out
