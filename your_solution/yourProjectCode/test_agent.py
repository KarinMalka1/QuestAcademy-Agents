"""בדיקה בודדת לסוכן. שימוש: python3 test_agent.py budget | itinerary | traveler_advocate | all"""
import json
import sys

import agents
import world

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def problems(name, data, out):
    scn = world.scenario(data["scenario_id"])
    if name == "budget":
        facts = {f["destination"]: f for f in world.destination_facts(scn)}
        open_ = [d for d, f in facts.items() if not f["blockers"]]
        if out["status"] != ("ok" if open_ else "blocked"):
            return [f"status שגוי, יעדים אפשריים לפי הקוד: {open_}"]
        if not open_:
            return []
        if out["destination"] not in open_:
            return [f"נבחר יעד חסום: {out['destination']}"]
        plan = {"destination": out["destination"], "transport": out["transport"],
                "documents": out["documents"], "lodging": [], "days": []}
        bad = [f for f in world.check(scn, plan)[0] if not f.startswith(("lodging", "budget"))]
        told = {r["destination"] for r in out["rejected"]}
        return bad + [f"יעד חסום בלי הסבר: {d}" for d in facts if d not in open_ and d not in told]
    if name == "itinerary":
        plan = {k: data[k] for k in ("destination", "transport", "documents")}
        plan |= {k: out[k] for k in ("lodging", "days", "tradeoffs")}
        plan = world.with_total(scn, plan)
        print("  עלות כוללת לפי הקוד:", plan["budget"].get("total"), "מתוך", scn["group_budget_ils"])
        return world.check(scn, plan)[0]
    found = world.check(scn, data["proposal"])[0]
    print("  ממצאי הקוד:", found or "אין")
    if found and out["verdict"] != "veto":
        return ["הסוכן אישר הצעה שהקוד פסל"]
    if out["verdict"] == "veto" and not out["issues"]:
        return ["וטו בלי הסבר"]
    return []


def main():
    want = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(agents.KEYS) if want == "all" else [want]
    if not set(names) <= set(agents.KEYS):
        raise SystemExit(__doc__)
    failed = False
    for name in names:
        folder = agents.AGENTS / name
        print(f"\n=== {name} ===", flush=True)
        data = json.loads((folder / "test_input.json").read_text(encoding="utf-8"))
        out = agents.run(name, data)
        (folder / "test_output.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                                                 encoding="utf-8")
        print("  סיכום הסוכן:", out["summary"])
        bad = problems(name, data, out)
        for b in bad:
            print("  ✗", b)
        if not bad:
            print("  ✓ עבר")
        failed |= bool(bad)
    sys.exit(failed)


if __name__ == "__main__":
    main()
