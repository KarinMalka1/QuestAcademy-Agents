"""סוכן הנסיעות: מנהל את הצוות. שימוש: python3 run_team.py s1 | s2 | s3 | s4 | all"""
import json
import sys

import agents
import world
from world import V

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROUNDS = 3
OUT = world.REPO / "your_solution" / "outputs"


class Trace(list):
    def add(self, agent, action, summary, round_=1):
        self.append({"step": len(self) + 1, "agent": agent, "action": action,
                     "summary": summary, "round": round_})
        print(f"  [{round_}] {agent} · {action} · {summary}", flush=True)


def choose_travel(scn, trace, case, tag):
    """יעד ותחבורה. בחירה שלא עוברת את בדיקת הקוד חוזרת לתיקון."""
    data = {"scenario_id": scn["scenario_id"], **case}
    want = data.pop("destination", None)
    if want:
        data["message_from_travel_agent"] = (
            f"זו חלופה לנועה. האילוצים ששוחררו: {', '.join(case['relax'])}. היעד לחלופה הזו: {want}.")
    ids, relax = case.get("traveler_ids"), case.get("relax", [])
    facts = {f["destination"]: f for f in world.destination_facts(scn, relax, ids)}
    open_ = [d for d, f in facts.items() if not f["blockers"]]
    for n in range(1, ROUNDS + 1):
        out = agents.run("budget", data)
        if not open_:
            why = [f"{f['name']}: {b}" for f in facts.values() for b in f["blockers"]]
            trace.add("budget", "veto", tag + "כל היעדים חסומים. " + "; ".join(why), n)
            return None
        dest = out.get("destination")
        if out.get("status") != "ok" or dest not in open_ or (want and dest != want):
            bad = [f"היעד {dest} לא מתאים. יעדים אפשריים: {[want] if want else open_}"]
        else:
            plan = {"destination": dest, "transport": out["transport"], "documents": out["documents"],
                    "lodging": [], "days": []}
            if ids:
                plan["traveler_ids"] = ids
            try:
                bad = [f for f in world.check(scn, plan, relax)[0] if not f.startswith(("lodging", "budget"))]
            except (KeyError, TypeError, AttributeError) as ex:
                bad = [f"מבנה לא תקין: {ex!r}"]
            if not bad:
                legs = " + ".join(sorted({t["transport_id"] for t in out["transport"]}))
                trace.add("budget", "propose" if n == 1 else "revise", f"{tag}{facts[dest]['name']}, {legs}", n)
                return plan
        trace.add("travel_agent", "veto", tag + "בחירת היעד או התחבורה לא עברה בדיקת קוד: " + "; ".join(bad), n)
        data["vetoes"] = bad
    return None


def malformed(out):
    try:
        for lo in out["lodging"]:
            lo["hotel_id"], lo["check_in"], lo["check_out"]
            for room in lo["rooms"]:
                room["room_type"], room["traveler_ids"]
        for day in out["days"]:
            V.d_of(day["date"])
            for i in day["items"]:
                i["activity_id"], i["traveler_ids"], V.tmin(i["start"]), V.tmin(i["end"])
        for t in out["tradeoffs"]:
            t["issue"], t["decision"], t["reason"]
    except (KeyError, TypeError, ValueError, AttributeError) as ex:
        return f"מבנה לא תקין: {ex!r}"
    return None


def build(scn, trace, case=None, tag=""):
    """מציע, בודק ומתקן עד 3 סבבים. מחזיר (תוכנית מאושרת או None, האם היה יעד, פסילות פתוחות)."""
    case = case or {}
    relax = case.get("relax", [])
    base = choose_travel(scn, trace, case, tag)
    if base is None:
        return None, False, []
    data = {"scenario_id": scn["scenario_id"], "destination": base["destination"],
            "transport": base["transport"], "documents": base["documents"]}
    if "traveler_ids" in base:
        data["traveler_ids"] = base["traveler_ids"]
    if relax:
        data["relax"] = relax
        data["message_from_travel_agent"] = f"זו חלופה לנועה. האילוצים ששוחררו: {', '.join(relax)}."
        if "budget" in relax:
            data["message_from_travel_agent"] += (
                " מותר לעבור את מסגרת התקציב ואת התקרה האישית, אבל שמור על עלות נמוכה ככל האפשר,"
                " בלי לוותר על ארוחות. כתוב פשרה אם התקרה האישית של מישהו נחצתה.")
    vetoes = []
    for n in range(1, ROUNDS + 1):
        out = agents.run("itinerary", data)
        broken = malformed(out)
        if broken:
            vetoes = [{"rule": "schema", "problem": broken, "fix": "להחזיר את המבנה הנדרש"}]
            trace.add("travel_agent", "veto", tag + broken, n)
            data["vetoes"] = vetoes
            continue
        plan = world.with_total(scn, base | {k: out[k] for k in ("lodging", "days", "tradeoffs")})
        fails, cost = world.check(scn, plan, relax)
        hotels = ", ".join(sorted({lo["hotel_id"] for lo in plan["lodging"]}))
        count = sum(len(d["items"]) for d in plan["days"])
        trace.add("itinerary", "propose" if n == 1 else "revise",
                  f"{tag}לינה ב-{hotels}, {count} פעילויות וארוחות, עלות {cost['total']}", n)

        money = [f for f in fails if f.startswith("budget")]
        trace.add("budget", "veto" if money else "approve",
                  tag + ("; ".join(money) or f"עלות {cost['total']}, בתוך מה שמותר"), n)

        ask = {"scenario_id": scn["scenario_id"], "proposal": plan}
        if relax:
            ask |= {"relax": relax, "message_from_travel_agent":
                    f"האילוצים ששוחררו: {', '.join(relax)}. אל תפסול בגללם."}
        if "traveler_ids" in base:
            ask["traveler_ids"] = base["traveler_ids"]
        view = agents.run("traveler_advocate", ask)
        issues = view["issues"] if view["verdict"] == "veto" else []
        hard = [f for f in fails if f not in money]
        if hard and not issues:  # ממצא של הקוד גובר על אישור של המודל
            issues = [{"rule": "code", "problem": f, "fix": "לתקן לפי הממצא"} for f in hard]
        if view["verdict"] == "veto" and not issues:
            issues = [{"rule": "judgement", "problem": view["summary"], "fix": "לתקן לפי ההסבר"}]
        trace.add("traveler_advocate", "veto" if issues else "approve",
                  tag + ("; ".join(str(i.get("problem")) for i in issues) or "כל המטיילים נבדקו, אין פסילות"), n)

        vetoes = [{"rule": "budget", "problem": f, "fix": "להוזיל"} for f in money] + issues
        if not vetoes and not fails:
            return plan, True, []
        if n < ROUNDS:
            trace.add("travel_agent", "revise",
                      f"{tag}מחזיר לסוכן לינה ומסלול {len(vetoes)} פסילות לתיקון", n + 1)
            data["previous_proposal"] = {k: plan[k] for k in ("lodging", "days", "tradeoffs")}
            data["vetoes"] = vetoes
    return None, True, vetoes


def ask_noa(scn, trace, reasons):
    """אין פתרון: בונה לפחות שתי חלופות מלאות ומנסח שאלה אחת לנועה."""
    options = world.relax_options(scn)
    trace.add("travel_agent", "escalate", "אין תוכנית שעומדת בכל האילוצים. מכין חלופות לנועה")
    out = agents.run("travel_agent", {"mode": "choose_options", "scenario_id": scn["scenario_id"]},
                     {"story": scn["story"], "travelers": scn["travelers"], "reasons": reasons,
                      "options": options}, {"chosen", "reason"})
    known = {o["option_id"]: o for o in options}
    order = [i for i in out["chosen"] if i in known]
    need = max(2, min(3, len(order)))
    order += [i for i in known if i not in order]
    alternatives, tried = [], 0
    for i in order:
        if len(alternatives) >= need or (len(alternatives) >= 2 and tried >= need):
            break
        tried += 1
        o = known[i]
        case = {"relax": o["relaxes"], "destination": o["destination"]}
        if "everyone_travels" in o["relaxes"]:
            case["traveler_ids"] = o["traveler_ids"]
        plan, _, _ = build(scn, trace, case, f"חלופה ({', '.join(o['relaxes'])}, {o['destination']}): ")
        if plan:
            alternatives.append({"relaxes": o["relaxes"], **plan})
    if len(alternatives) < 2:
        raise SystemExit("לא נבנו שתי חלופות תקינות. מריצים שוב את התרחיש.")
    short = [{"relaxes": a["relaxes"], "destination": a["destination"],
              "traveler_ids": a.get("traveler_ids", "כולם"), "total": a["budget"]["total"]} for a in alternatives]
    say = agents.run("travel_agent", {"mode": "ask_noa", "scenario_id": scn["scenario_id"]},
                     {"story": scn["story"], "group_budget_ils": scn["group_budget_ils"],
                      "travelers": scn["travelers"], "reasons": reasons, "alternatives": short},
                     {"violated_constraints", "question_for_human"})
    trace.add("travel_agent", "escalate", "שאלה לנועה: " + say["question_for_human"])
    return {"scenario_id": scn["scenario_id"], "status": "infeasible",
            "violated_constraints": say["violated_constraints"],
            "question_for_human": say["question_for_human"], "alternatives": alternatives}


def run(sid):
    scn, trace = world.scenario(sid), Trace()
    print(f"\n=== {scn['title']} ({sid}) ===", flush=True)
    trace.add("travel_agent", "propose", "פותח משימה ומחלק לסוכנים. ראשון: סוכן יעד ותקציב")
    plan, had_destination, vetoes = build(scn, trace)
    if plan:
        trace.add("travel_agent", "approve", "כל הסוכנים אישרו. התוכנית מוכנה", trace[-1]["round"])
        result = {"scenario_id": sid, "status": "feasible", **plan}
    else:
        reasons = ([str(v.get("problem")) for v in vetoes] if had_destination else
                   [f"{f['name']}: {b}" for f in world.destination_facts(scn) for b in f["blockers"]])
        result = ask_noa(scn, trace, reasons)
    OUT.mkdir(exist_ok=True)
    for name, body in (("trip_plan", result), ("trace", list(trace))):
        (OUT / f"{name}_{sid}.json").write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n",
                                                encoding="utf-8")
    bad = V.check_trip_plan(world.W, scn, json.loads(json.dumps(result)))[0]
    bad += V.check_trace(list(trace), scn, result["status"])[0]
    print(f"  סטטוס: {result['status']}", "✓ עבר" if not bad else "✗ " + "; ".join(bad), flush=True)
    return not bad


def main():
    known = ["s1", "s2", "s3", "s4"]
    want = sys.argv[1:] or [""]
    todo = known if want == ["all"] else want
    if not set(todo) <= set(known):
        raise SystemExit(__doc__)
    results = [run(s) for s in todo]
    sys.exit(not all(results))


if __name__ == "__main__":
    main()
