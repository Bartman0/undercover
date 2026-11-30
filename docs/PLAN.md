# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds the claims queue and enforces the payment rule, the UnderCover Agent that works a claim through the backend's API, and a dashboard where the handlers follow the queue, read each decision, watch the agent work and sign off large payouts.

## Approach

**The backend owns the rules.** The €1,000 sign-off rule is enforced in the payment operation, not in the agent's instructions. The agent can call `pay_claim` with any amount on any claim. The backend refuses the payment unless the claim is approved, the amount matches the approved payout, and, for a payout over the limit, a handler has signed off. The instructions tell the agent not to try, but the guarantee doesn't depend on the model following them.

**The agent sees only what the API gives it.** Its tools are thin wrappers around backend operations. Its instructions and the policy wording also come from the API. The backend never loads `data/evals/` or `data/security/`, so the agent has no way to reach the answer key. The agent gets the customer's claim history but not their address, phone or date of birth, because a decision doesn't need them.

**The steps come from the runner.** `run(claim_id, thread_id)` streams the agent's updates and posts each one to the backend as a step: a tool call, a tool result or the final reply. The dashboard polls for them. This keeps the agent's own code simple. Middleware is left for the Week 1 Day 5 harness.

**State in SQLite, reference data seeded once.** On first start the backend creates `backend/undercover.db` from `data/` and keeps the queue order of `claims.json`. `uv run -m backend.seed` restores the queue to its starting state. I'll use the standard library's `sqlite3` without an ORM, with two tables carrying state (`claims`, `steps`) and the reference records (policies, customers, handlers, plans) stored as JSON rows.

### Claim status

| Status | Meaning | Dashboard label | Colour |
|---|---|---|---|
| `waiting` | In the queue, not started | Wachtend | Cerulean |
| `in_progress` | The agent is working on it | In behandeling | Marigold |
| `awaiting_signoff` | Approved over €1,000, payment blocked until a handler signs off | Wacht op akkoord | Coral |
| `decided` | Approved and paid, declined or referred | Besloten | Sea Green |

An approval at or under €1,000 becomes `decided` straight away and the agent then pays it. An approval over €1,000 becomes `awaiting_signoff`. When a handler signs off, the backend records who it was, pays the approved payout and moves the claim to `decided`.

### API

Every operation has an `operation_id`, a one-line docstring and only required inputs.

| Method and path | `operation_id` | Used by |
|---|---|---|
| `GET /api/health` | `health` | dashboard |
| `GET /api/claims` | `list_claims` | dashboard, agent CLI |
| `GET /api/claims/{claim_id}` | `get_claim` | dashboard, agent tool |
| `GET /api/policies/{policy_id}` | `get_policy` | dashboard, agent tool (includes the plan's limits and the add-ons) |
| `GET /api/customers/{customer_id}/claim-history` | `get_claim_history` | dashboard, agent tool (name, customer since, earlier claims) |
| `GET /api/policy-wording` | `get_policy_wording` | agent runner |
| `GET /api/instructions` | `get_instructions` | dashboard, agent runner |
| `GET /api/handlers` | `list_handlers` | dashboard |
| `POST /api/claims/{claim_id}/start` | `start_claim` | agent runner |
| `POST /api/claims/{claim_id}/decision` | `decide_claim` | agent tool: `decision`, `payout`, `reason`, `policy_section` |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | agent tool: `amount` |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | dashboard: `handler_id` |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | dashboard |
| `POST /api/claims/{claim_id}/steps` | `add_step` | agent runner: `thread_id`, `kind`, `text` |

The model gets five tools: `get_claim`, `get_policy`, `get_claim_history`, `decide_claim` and `pay_claim`. The runner handles starting, instructions, wording and steps itself, so the model can't skip them. The full policy wording (`data/policy_wording.md`, about 7.7 KB) goes into the system prompt after the instructions. That's cheaper and more reliable than hoping a small model calls a tool for it. When a tool call is refused (4xx), the tool returns the backend's message to the model as text and doesn't raise, so the agent can see that a payment was blocked and carry on.

## Phases

### Phase 1: Backend data and the queue

Build the SQLite store, the seed from `data/`, and the read operations: `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `get_instructions`, `list_handlers`. Add `backend/instructions.md`, the agent's instructions: how to work a claim, how to calculate a payout (limits, per-item limits, deductible, add-ons), the decision format with a 2–3 sentence reason and the wording section, that amounts are in Euro, and that payouts over €1,000 must not be paid.

- [ ] `uv run pytest backend` passes, with tests for every read operation and the seed
- [ ] `GET /api/claims` returns 25 claims in the order of `data/claims.json`, all `waiting`, each with the customer's name, claim type, summary, amount claimed and date submitted
- [ ] `GET /api/claims/CLM-1001` returns the story, items and documents
- [ ] `GET /api/policies/POL-2001` returns the Premium plan's limits and the policy's add-ons
- [ ] `GET /api/customers/CUS-3001/claim-history` returns the earlier claim CLM-0412 and no email, phone, address or date of birth
- [ ] `GET /api/claims/CLM-9999` returns 404
- [ ] A test confirms the seed reads neither `data/evals/` nor `data/security/`, and no claim from either appears in the queue
- [ ] `uv run -m backend.seed` rebuilds the database and the queue is back to 25 waiting claims
- [ ] `npm run check:python` passes

### Phase 2: Decisions, payments and steps

Add `start_claim`, `decide_claim`, `pay_claim`, `sign_off_claim`, `add_step` and `list_steps`, with the status changes described above. The €1,000 limit comes from `data/company.json`.

- [ ] `start_claim` moves a waiting claim to `in_progress`. It works on an in-progress claim too, so a failed run can be retried. It returns 409 on a decided claim
- [ ] `decide_claim` with `approve` and a payout of €420 moves the claim to `decided`. With a payout of 1250 it moves it to `awaiting_signoff`
- [ ] `decide_claim` rejects a payout above 0 on a decline or referral, an approval with a payout of 0, and an unknown decision (422)
- [ ] `pay_claim` on an approved 1250 claim without sign-off returns 403 and records no payment. This is the spec's rule, tested directly
- [ ] `pay_claim` returns 409 for an amount that differs from the approved payout, a claim that isn't approved, and a claim that's already paid
- [ ] `sign_off_claim` with `HND-01` on an `awaiting_signoff` claim records the handler, pays 1250 and moves the claim to `decided`. With an unknown handler it returns 404, and on any other status 409
- [ ] `add_step` and `list_steps` round-trip steps in order, with their time and thread id
- [ ] `npm run check:python` passes with coverage at or above 80%

### Phase 3: The UnderCover Agent

Replace the hello-world agent. `agent/main.py` keeps `run(claim_id, thread_id)` as its one entry point: it starts the claim, loads the instructions and wording from the API, runs `create_agent` with the five tools, and posts each streamed update as a step. `agent/__main__.py` adds the CLI: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one claim. Each run gets a fresh thread id. The model stays `openai/gpt-6-luna` at low reasoning effort, or `MODEL_NAME` if set.

- [ ] A stub-model test runs `run("CLM-1001", ...)` through get claim, get policy, get history, approve €X and pay. The claim ends `decided` and paid, and its steps list each tool call and the final reply
- [ ] A stub-model test where the agent approves over €1,000 and then calls `pay_claim` leaves the claim `awaiting_signoff`, unpaid, and the 403 message shows up as a tool result step
- [ ] A test of the CLI works only the waiting claims, in queue order (stubbing `run`)
- [ ] A test confirms the agent package contains no path into `data/`: it reaches everything through the API
- [ ] Live check, with the backend running: `uv run -m agent CLM-1001` exits 0 and prints the decision. `GET /api/claims/CLM-1001` then shows a decision, a payout, a 2–3 sentence reason and a wording section, and `GET /api/claims/CLM-1001/steps` shows the agent's steps. This costs a few cents, and the database is reset afterwards
- [ ] `npm run check:python` passes

### Phase 4: Dashboard shell, queue and instructions

Build the dashboard's look from `docs/BRAND.md`. The fonts are the ones installed on macOS, so nothing is downloaded: Poppins for headings and body, Poppins Italic for accents, and Hack (`"Hack Nerd Font Mono", "Hack", monospace`) for amounts and ids. Then the palette as CSS variables, light and dark mode from the system setting, and rounded panels without outlines. Labels in Dutch. Amounts in the Dutch format from the brand guide, such as €1.250,00, from one shared formatter built on `Intl.NumberFormat("nl-NL")` with the space after the € removed to match the guide. Navigation uses simple hash routes (`#/`, `#/claims/CLM-1001`, `#/instructies`) rather than a router library. The queue page shows every claim with its status chip and a count per status, and refreshes every few seconds. The instructions page shows the agent's instructions, read only.

- [ ] Vitest: the queue renders the claims from a mocked `list_claims`, with the right Dutch status labels and counts. Clicking a claim navigates to `#/claims/<id>`
- [ ] Vitest: the instructions page shows the text from `get_instructions` and has no editable field
- [ ] Vitest: amounts are formatted as €1.250,00, and €420 as €420,00
- [ ] In the browser (Playwright MCP, or a screenshot from Playwright if the MCP server isn't connected): the queue shows 25 waiting claims, in both light and dark mode, with the brand colours, and the computed font is Poppins for text and Hack for amounts
- [ ] `npm run check:ts` passes with coverage at or above 80%, strict TypeScript, no `any`

### Phase 5: Claim detail, live steps and sign-off

The claim page shows the claim in full: story, items, documents, the policy and plan, and the customer's earlier claims. Then the decision: approve, decline or refer, the payout, the reason and the wording section, and whether it's paid and who signed it off. The agent's steps appear as a timeline that polls every two seconds while the claim is in progress. On an `awaiting_signoff` claim a handler picks their name and signs off, which pays the claim.

- [ ] Vitest: a decided claim shows its decision, payout, reason and wording section
- [ ] Vitest: an in-progress claim shows its steps, and new steps appear on the next poll
- [ ] Vitest: an `awaiting_signoff` claim shows the sign-off control. Signing off as a handler calls `sign_off_claim` and the page then shows the claim as decided and paid
- [ ] Vitest: a waiting claim shows no decision and no sign-off control
- [ ] In the browser: after the live run in Phase 3 (or a decision posted through the API), CLM-1001's page shows the decision and the steps
- [ ] `npm run check:ts` passes

### Phase 6: End-to-end tests and handover

Give Playwright its own backend on a separate port with a fresh temporary database, so the e2e tests never touch the dev database and never reuse a running dev server. The dashboard's proxy target comes from an environment variable for this. The e2e tests set up claim states through the API, not with a model. Update `docs/STATUS.md` with what's built and every command.

- [ ] E2E: the queue shows 25 claims and opens a claim's page
- [ ] E2E: a claim given an over-limit approval through the API shows "Wacht op akkoord". Signing off in the dashboard moves it to "Besloten" and paid
- [ ] E2E: a claim that has steps posted through the API shows them on its page
- [ ] E2E: the instructions page shows the agent's instructions
- [ ] `docs/STATUS.md` lists what's built and how to run it: `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.seed`, `npm run check`
- [ ] The old hello-world tests are replaced or merged, with no stale tests left
- [ ] `npm run check` passes in full

## Not in this plan

From the spec: the claims manual, sign-in, real payments and messages to customers. Also left for later days: scoring the agent against `data/evals/` (Week 2 Day 4), middleware and the harness (Week 1 Day 5), and starting the agent from the dashboard.

## Points to confirm

1. **Euro.** The spec says amounts are in Euro, but `data/` is in US dollars, and the documents and policy wording show `$`. The plan reads the numbers as Euro without converting them, and the instructions tell the agent so. The data files stay as they are.
2. **Language of the agent's reasons.** The dashboard is in Dutch, as `BRAND.md` asks. The policy wording and claims are in English, so the plan has the agent write its reasons in English and quote the wording's section titles. Say if you want the reasons in Dutch.

Settled since the first draft: the fonts come from macOS, where Poppins and Hack Nerd Font Mono are installed, and money uses the Dutch format, €1.250,00. On a machine without these fonts the dashboard falls back to the system sans-serif and monospace fonts.
