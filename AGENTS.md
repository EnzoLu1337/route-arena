# Route Arena

Read [PROJECT_RULES.md](PROJECT_RULES.md) before changing selection logic, simulation, scoring or fixtures. It defines the regression checks for this project. Keep the rules there and update them when a verified contract changes.

- Use English for code, tests, documentation and commit messages. Communicate with the owner in Russian.
- This repository contains the public offline selector and simulator. Keep examples and fixtures synthetic. Keep infrastructure details, credentials, real traces and operational scripts outside the repository.
- Start with the relevant part of [README.md](README.md). The selector is in `route_arena.py`, replay and scoring in `simulate.py`, and the scenario runner in `cases.py`. CI runs the offline checks in `.github/workflows/simulation.yml`.
- Before a policy edit, capture a baseline and write the new cases. After the edit, run the full suite and the paired comparison in the rules. Report any regression by protocol, including the case ID and first failing window.
- A local test, a published revision and a live rollout are separate outcomes. Report only steps actually completed.

Follow the Git and documentation workflow in [PROJECT_RULES.md](PROJECT_RULES.md) for all changes. The Russian README is the translation exception to the English documentation rule.
