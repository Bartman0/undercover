# Status

The claims pilot, being built from `docs/PLAN.md`.

## Built

- `backend/`: FastAPI on SQLite. On first use it seeds `backend/undercover.db` from `data/`, never from `data/evals/` or `data/security/`. It serves the queue in order, each claim in full, policies with their plan and add-ons, a customer's claim history without contact details, the policy wording, the agent's instructions (`backend/instructions.md`) and the handlers.
- `agent/`: still the hello-world skeleton.
- `dashboard/`: still the hello-world page.

## Run it

- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173.
- `uv run -m backend.seed` restores the queue to its starting state, with all 25 claims waiting. Set `UNDERCOVER_DB` to use another database file.
- `npm run check` runs every check.
