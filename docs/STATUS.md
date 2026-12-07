# Status

The claims pilot from `docs/PLAN.md` is built. The harness from `docs/PLAN_HARNESS.md` is being built; its phases are ticked off there.

## Built

- `backend/`: FastAPI on SQLite. On first use it seeds `backend/undercover.db` from `data/`, never from `data/evals/` or `data/security/`. It serves the queue in order, each claim in full, policies with their plan and add-ons, a customer's claim history without contact details, the policy wording, the agent's instructions (`backend/instructions.md`) and the handlers.
  - A claim moves from `waiting` to `in_progress` (`start_claim`), then to `decided`, or to `awaiting_signoff` when the agent approves a payout over €1.000,00 (`decide_claim`).
  - `pay_claim` pays an approved claim exactly its payout. Over the limit it refuses with 403 until a handler signs off. `sign_off_claim` records the handler, pays the payout and moves the claim to `decided`.
  - `add_step` and `list_steps` record and list what the agent does on a claim.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` at low reasoning effort, or `MODEL_NAME`). `run(claim_id, thread_id)` starts the claim, loads the instructions and the policy wording from the API, and posts every step to the backend as it happens. The model has five tools: `get_claim`, `get_policy`, `get_claim_history`, `decide_claim` and `pay_claim`.
- `dashboard/`: React, in Dutch, in the UnderCover brand with light and dark mode. It uses Poppins and Hack Nerd Font Mono as installed on macOS, and falls back to the system fonts elsewhere.
  - `#/`: the queue, with each claim's status and decision and a count per status. It refreshes every 3 seconds.
  - `#/claims/CLM-1001`: the claim in full (story, items, documents, policy, the customer's earlier claims), the agent's decision with its reason and wording section, and the agent's steps, refreshed every 2 seconds. A claim waiting for sign-off has a form where a handler picks their name and signs off, which pays it.
  - `#/instructies`: the agent's instructions, read only.
- `e2e/`: Playwright tests of the queue, a claim page, the sign-off and the instructions. They start their own backend on port 8001 with a fresh `e2e/e2e.db` and their own dashboard on port 5174, so they never touch the dev database.

## Run it

- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173.
- `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one claim. The backend must be running on port 8000.
- `uv run -m backend.seed` restores the queue to its starting state, with all 25 claims waiting. Set `UNDERCOVER_DB` to use another database file.
- `npm run check` runs every check. `npm run e2e` runs only the end-to-end tests.

## Not built yet

The claims manual, sign-in, real payments, messages to customers, and scoring the agent against `data/evals/`.
