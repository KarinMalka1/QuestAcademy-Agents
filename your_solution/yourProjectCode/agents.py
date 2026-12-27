"""הפעלת סוכן יחיד דרך Claude Code, בלי כלים ובלי גישה לקבצים."""
import json
import os
import re
import shutil
import subprocess
import tempfile

import world

AGENTS = world.REPO / "your_solution" / "stage3-agents"
TRAVEL = world.REPO / "your_solution" / "stage4-travel-agent" / "travel-agent.md"
KEYS = {"budget": {"status", "destination", "transport", "documents", "rejected", "summary"},
        "itinerary": {"lodging", "days", "tradeoffs", "summary"},
        "traveler_advocate": {"verdict", "issues", "summary"}}


def prompt_of(name):
    """ההוראות נקראות מתוך agent.md, כך שמה שמוגש הוא מה שרץ."""
    path = TRAVEL if name == "travel_agent" else AGENTS / name / "agent.md"
    text = path.read_text(encoding="utf-8")
    body = text.split("<!-- prompt:start -->")[1].split("<!-- prompt:end -->")[0]
    return re.sub(r"</?div[^>]*>", "", body).strip()


def facts_for(name, data):
    scn = world.scenario(data["scenario_id"])
    ids, relax = data.get("traveler_ids"), data.get("relax", [])
    base = {"trip": scn["trip"], "group_budget_ils": scn["group_budget_ils"],
            "abroad_only": scn["abroad_only"], "travelers": world.people(scn, ids)}
    if name == "budget":
        return base | {"destinations": world.destination_facts(scn, relax, ids)}
    if name == "itinerary":
        return base | {"limits": world.limits(scn, data["destination"], data["transport"], ids)} \
            | world.city_facts(scn, data["destination"])
    plan = data["proposal"]
    fails, cost = world.check(scn, plan, relax)
    return base | {"code_findings": fails, "computed_cost": cost,
                   "missing_meals": world.missing_meals(scn, plan)} \
        | world.city_facts(scn, plan["destination"])


def parse(text):
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < a:
        raise ValueError("הסוכן לא החזיר JSON")
    return json.loads(text[a:b + 1])


def ask(prompt):
    exe = shutil.which("claude")
    if not exe:
        raise SystemExit("לא נמצאה הפקודה claude. מתקינים את Claude Code ומתחברים אליו.")
    cmd = [exe, "-p", "--output-format", "json", "--model", os.environ.get("TRIP_MODEL", "opus"),
           "--tools", "", "--strict-mcp-config", "--no-session-persistence"]
    # תיקייה ריקה: הסוכן רואה רק את מה שנשלח אליו
    with tempfile.TemporaryDirectory() as empty:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                           cwd=empty, timeout=900)
    try:
        reply = json.loads(r.stdout)
    except ValueError:
        reply = None
    if r.returncode or not isinstance(reply, dict) or reply.get("is_error"):
        why = reply.get("result") if isinstance(reply, dict) else None
        raise SystemExit("Claude Code החזיר שגיאה:\n" + str(why or r.stderr.strip() or r.stdout[-1500:]))
    return reply["result"]


def run(name, data, facts=None, keys=None):
    """facts ו-keys נמסרים רק לסוכן הנסיעות. לשאר הם נקבעים לפי שם הסוכן."""
    facts = facts_for(name, data) if facts is None else facts
    keys = keys or KEYS[name]
    prompt = "\n\n".join([
        prompt_of(name),
        "## הקלט\n" + json.dumps(data, ensure_ascii=False, indent=1),
        "## עובדות שחושבו בקוד מחבילת הנתונים\n" + json.dumps(facts, ensure_ascii=False),
        "החזר אובייקט JSON אחד בלבד, בלי טקסט לפניו או אחריו."])
    error = ""
    for _ in range(2):  # ניסיון חוזר אחד, רק על פורמט שבור
        reply = ask(prompt + error)
        try:
            out = parse(reply)
            lack = keys - set(out)
            if lack:
                raise ValueError("חסרים שדות: " + ", ".join(sorted(lack)))
            return out
        except ValueError as ex:
            error = f"\n\nהתשובה הקודמת נפסלה: {ex}. החזר JSON תקין ומלא."
    raise SystemExit(f"הסוכן {name} החזיר פעמיים פורמט לא תקין")
