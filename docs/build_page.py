"""Embed the latest run outputs into docs/index.html. Usage: python3 docs/build_page.py"""
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "instructions_and_data" / "data"
SCN = REPO / "instructions_and_data" / "scenarios"
OUT = REPO / "your_solution" / "outputs"
PAGE = Path(__file__).resolve().parent / "index.html"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def ids_in(plan):
    found = {"transport_id", "hotel_id", "activity_id"}
    seen = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in found:
                    seen.add(v)
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(plan)
    return seen


def main():
    rules = load(DATA / "rules.json")
    acts = {a["id"]: a for a in load(DATA / "activities.json")}
    hotels = {h["id"]: h for h in load(DATA / "hotels.json")}
    transport = {t["id"]: t for t in load(DATA / "transport.json")}
    scenarios, used = [], set()
    for sid in ("s1", "s2", "s3", "s4"):
        scn = load(SCN / f"{sid}.json")
        plan = load(OUT / f"trip_plan_{sid}.json")
        trace = load(OUT / f"trace_{sid}.json")
        used |= ids_in(plan)
        scenarios.append({k: scn[k] for k in ("scenario_id", "title", "story", "trip", "group_budget_ils",
                                              "abroad_only", "destinations_allowed", "travelers")}
                         | {"plan": plan, "trace": trace})
    data = {
        "scenarios": scenarios,
        "destinations": {k: {"name": v["name"], "abroad": v["abroad"]} for k, v in rules["destinations"].items()},
        "activities": {i: {k: acts[i][k] for k in ("name", "category", "price_pp", "steps", "vegetarian_ok")}
                       for i in sorted(used) if i in acts},
        "hotels": {i: {k: hotels[i][k] for k in ("name", "stars", "steps", "room_price_per_night")}
                   for i in sorted(used) if i in hotels},
        "transport": {i: {k: transport[i][k] for k in ("name", "mode", "depart", "arrive", "from", "to", "price_pp")}
                      for i in sorted(used) if i in transport},
    }
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = PAGE.read_text(encoding="utf-8")
    html, n = re.subn(r'(<script id="trip-data" type="application/json">).*?(</script>)',
                      lambda m: m.group(1) + blob + m.group(2), html, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("index.html has no trip-data block")
    PAGE.write_text(html, encoding="utf-8", newline="\n")
    print(f"Updated {PAGE.relative_to(REPO)} ({len(blob) // 1024} KB of data)")


if __name__ == "__main__":
    main()
