# Status

The claims pilot from `docs/PLAN.md` and the harness from `docs/PLAN_HARNESS.md` are built.

## Built

- `backend/`: FastAPI on SQLite. On first use it seeds `backend/undercover.db` from `data/`, never from `data/evals/` or `data/security/`. It serves the queue in order, each claim in full, policies with their plan and add-ons, a customer's claim history without contact details, the handlers and the agent's instructions (`backend/instructions/queue.md` and `backend/instructions/claim.md`).
  - The policy wording and the claims manual are split into their numbered sections: `list_sections` gives both tables of contents with the topics inside each section, `search_documents` finds the sections that hold every word of a query, and `read_section` returns one section.
  - A claim moves from `waiting` to `in_progress` (`start_claim`, only from `waiting`), then to `decided`, or to `awaiting_signoff` when the agent approves a payout over €1.000,00 (`decide_claim`).
  - `fail_claim` records a failed try on a claim in progress as an `error` step. After the first failure the claim goes back to `waiting`, and after the second it is `for_handler`. A decided claim can't be sent back, so it is never decided twice.
  - `pay_claim` pays an approved claim exactly its payout. Over the limit it refuses with 403 until a handler signs off. `sign_off_claim` records the handler, pays the payout and moves the claim to `decided`.
  - `start_run`, `write_todos`, `finish_run` and `get_current_run` store each run of the queue with its cap, its to-do list and its summary.
  - `add_step` and `list_steps` record and list what the agent does on a claim, including the sections it read (`read`) and its failures (`error`).
- `agent/`: the UnderCover Agent, two agents built with LangChain's `create_agent` on OpenRouter (`deepseek/deepseek-v4.1-flash` at low reasoning effort, or `MODEL_NAME`).
  - The queue agent (`agent/queue_agent.py`, `run_queue(cap)`) lists the waiting claims, plans a to-do list, hands each claim to `work_claim`, keeps the list up to date and finishes with a summary for the handlers. The harness refuses a claim beyond the cap, and middleware sends the agent back to work if it tries to finish while claims within its cap are still waiting, at most three times. At the start of every run, claims an interrupted run left in progress go back to the queue.
  - The claim agent (`agent/main.py`, `work_claim(claim_id)`) works one claim on a fresh thread with eight tools: `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `search_documents`, `read_section`, `decide_claim` and `pay_claim`. Its prompt is only its instructions: it looks up the wording and the manual itself. It posts every step to the backend and reports back in one line. A claim agent that fails, or ends without a decision, sends its claim through `fail_claim`. Model calls are retried twice and capped at 30 per claim.
- `dashboard/`: React, in Dutch, in the UnderCover brand with light and dark mode. It uses Poppins and Hack Nerd Font Mono as installed on macOS, and falls back to the system fonts elsewhere.
  - `#/`: the agent's to-do list for the latest run, with its summary once the run has finished, then the queue with each claim's status and decision and a count per status. It refreshes every 3 seconds.
  - `#/claims/CLM-1001`: the claim in full (story, items, documents, policy, the customer's earlier claims), the agent's decision with its reason and section, the sections of the wording and the manual the agent read, and the agent's steps, refreshed every 2 seconds. A claim waiting for sign-off has a form where a handler picks their name and signs off, which pays it.
  - `#/instructies`: the agent's instructions for running the queue and for working a claim, read only.
- `e2e/`: Playwright tests of the queue, the to-do list, a claim page with its steps and sections read, the sign-off and the instructions. They start their own backend on port 8001 with a fresh `e2e/e2e.db` and their own dashboard on port 5174, so they never touch the dev database.

## Run it

- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173.
- `uv run -m agent` runs the whole queue, `uv run -m agent --cap 5` runs a trial on at most five claims and leaves the rest waiting, and `uv run -m agent CLM-1001` works one claim. The backend must be running on port 8000. Run one at a time.
- `uv run -m backend.seed` restores the queue to its starting state, with all 25 claims waiting and no runs. Reseed after pulling this build, because the database has new columns and tables.
- `npm run check` runs every check. `npm run e2e` runs only the end-to-end tests.

## Not built yet

Sign-in, real payments, messages to customers, scoring the agent against `data/evals/`, a way for a handler to put a claim left for a handler back in the queue, and starting a run from the dashboard.
