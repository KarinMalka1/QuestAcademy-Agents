# How to run

1. Install Python 3.9 or later and Anthropic's command-line tool (Claude Code), and sign in to it once. There are no libraries to install.
2. From the repo root, run the team on all scenarios, or on a single scenario by its ID.
3. Run the self-validation tool.

```bash
python3 your_solution/yourProjectCode/run_team.py all
python3 your_solution/yourProjectCode/run_team.py s2
python3 instructions_and_data/selfValidationTool/validate.py
```

Single test of the specialist agents:

```bash
python3 your_solution/yourProjectCode/test_agent.py all
```

The variables in `.env.example` are optional and are set in the terminal: an API key for anyone not signed in with a subscription, and a model name for anyone who wants to change the default.
