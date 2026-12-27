# TripSquad AI

A team of AI agents for planning a group trip.

We built a team of four agents that plans a trip for five people with different wishes and constraints: a Travel Agent who manages the team, a Destination & Budget agent, a Lodging & Itinerary agent, and a Traveler Advocate who reviews the plan and may veto it. When there is no solution, the team stops and presents alternatives to Noa.

**[See the team, the plans and every run step on the project page](https://karinmalka1.github.io/QuestAcademy-Agents/)**

The model chooses and explains its reasoning, and the code calculates costs and checks the hard constraints. The tool and model:

```text
Claude Code, Opus
Python 3.9+
```

To run, sign in to the tool once and run from the repo root:

```bash
python3 your_solution/yourProjectCode/run_team.py all
python3 instructions_and_data/selfValidationTool/validate.py
```
