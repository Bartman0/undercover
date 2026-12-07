# Plan: the harness

This plan builds `docs/HARNESS.md`. The UnderCover Agent stops being fed one claim at a time and starts running the queue itself. It plans its work as a to-do list that the team can watch, gives each claim to a fresh helper, looks up the wording and the claims manual section by section, and recovers from failures without anyone stepping in.

## Approach

**Two agents, both LangChain's `create_agent`.** No new framework, as the brief asks. Deep Agents and the Claude Agent SDK from the labs stay in the labs.

- The **queue agent** runs the queue. It has four tools: `list_waiting_claims`, `write_todos`, `work_claim` and `finish_run`. Its context stays small, because each claim comes back as one line.
- The **claim agent** works one claim. It is the pilot's agent with the full wording taken out of its prompt and three lookup tools added. `work_claim` builds a new claim agent with a new thread for every claim, so each claim starts clean and the cost of a claim doesn't grow as the run goes on.

```
uv run -m agent --cap 5
  └─ queue agent: list_waiting_claims, write_todos, work_claim, finish_run
        └─ work_claim("CLM-1004") ─ claim agent with a fresh thread
              get_claim, get_policy, get_claim_history,
              list_sections, search_documents, read_section,
              decide_claim, pay_claim
           ◄─ "CLM-1004: approve €420.00, paid"
```

**The harness makes the guarantees, the instructions describe the job.** As in the pilot, where the backend enforces the €1,000 rule, anything that must always hold lives in code and not in the prompt:

| Guarantee | Where it is enforced |
|---|---|
| The run works at most `cap` claims | `work_claim` refuses a new claim once the run has worked `cap` different claims. Trying a claim again doesn't count as another claim |
| One bad claim never stops the run | `work_claim` catches any failure of the claim agent and returns it as the one-line report |
| A claim never stays in progress | A claim agent that fails, or ends without recording a decision, goes through `fail_claim`. At the start of every run, claims an interrupted run left in progress go through `fail_claim` as well |
| A failed claim is tried again, and left for a handler after two failures | `fail_claim` in the backend counts failures. After the first it puts the claim back to `waiting`, after the second it sets the new status `for_handler` |
| No claim is decided or paid twice | The backend: `start_claim` only starts a `waiting` claim, `decide_claim` only decides an `in_progress` one, and `pay_claim` refuses a second payment (already in the pilot) |
| No waiting claim is missed within the cap | Middleware on the queue agent: when the agent tries to finish while claims are still waiting and the cap isn't reached, it adds a message naming those claims and sends the agent back to work. It nudges at most three times, so a confused model can't loop forever |
| Provider errors and timeouts | `ChatOpenAI` with a timeout and LangChain's `ModelRetryMiddleware` on both agents, set to raise once its retries run out so that `work_claim` sees the failure. `ModelCallLimitMiddleware` stops a claim agent that goes round in circles, which also counts as a failure |

**The to-do list lives in the backend.** LangChain's `TodoListMiddleware` keeps its list inside the agent's memory, where the dashboard can't see it. So I'll write our own `write_todos` tool with the same idea: the agent rewrites the whole list each time it changes, and the tool saves it through the API. Each item has text and a status: `to_do`, `in_progress`, `done` or `for_handler`. A run is a row in a `runs` table with its cap, start time, to-do list and final summary. The queue page shows the latest run.

**The manual and the wording are looked up by section.** The backend splits both documents into their numbered `##` sections, and lists the bold-led notes inside a section, such as "Wild animals." in the manual's section 7, as topics. The claim agent gets three tools:

- `list_sections()`: the table of contents of both documents, with the topics
- `search_documents(query)`: the sections that contain every word of the query, with the matching lines
- `read_section(document, section)`: one section in full, such as `("manual", "9")`

The runner records each `read_section` result as a step of the new kind `read`, whose first line names the section, such as "Claims manual 9. Repeat claims". The claim page lists these steps in a panel of the sections the agent read, and shows them in the timeline too.

**One-line reports come from the claim's record, not from the model.** After the claim agent finishes, `work_claim` reads the claim back from the API and writes the line itself, such as `CLM-1004: approve €420.00, paid`, `CLM-1011: approve €1,250.00, waiting for sign-off`, `CLM-1007: failed (timeout), back in the queue` or `CLM-1007: failed twice, left for a handler`. That is cheaper and always accurate.

**The instructions become two files.** `backend/instructions/queue.md` covers running the queue: plan the to-do list, choose the order (oldest submission first unless there's a reason not to), give each claim to `work_claim`, try failed claims again, check for missed claims and write the summary. `backend/instructions/claim.md` covers working a claim, following the manual's own order in section 4: what to look up and when, and that the wording comes first and the manual covers what it leaves open. I'll write both from the wording and the manual only. I won't open `data/evals/`.

### Claim status

The pilot's four statuses stay, and one is added:

| Status | Meaning | Dashboard label | Colour |
|---|---|---|---|
| `for_handler` | The agent failed on it twice. A handler needs to pick it up | Voor behandelaar | Raspberry |

A failed claim that goes back in the queue is `waiting` again, and its failures show on its page as steps of kind `error`.

### API changes

| Method and path | `operation_id` | Change |
|---|---|---|
| `GET /api/documents/sections` | `list_sections` | New: both documents' sections and topics |
| `GET /api/documents/search?query=` | `search_documents` | New |
| `GET /api/documents/{document}/sections/{section}` | `read_section` | New: `document` is `wording` or `manual` |
| `GET /api/policy-wording` | `get_policy_wording` | Removed: nothing reads the whole wording any more |
| `GET /api/instructions` | `get_instructions` | Now returns `{queue, claim}` |
| `POST /api/claims/{claim_id}/start` | `start_claim` | Only from `waiting`, otherwise 409 |
| `POST /api/claims/{claim_id}/failure` | `fail_claim` | New: `reason`. Only from `in_progress`. Records an `error` step and counts the failure |
| `POST /api/runs` | `start_run` | New: `cap` |
| `GET /api/runs/current` | `get_current_run` | New: the latest run with its to-do list and summary, or `null` |
| `PUT /api/runs/{run_id}/todos` | `write_todos` | New: `todos`, which replaces the list |
| `POST /api/runs/{run_id}/finish` | `finish_run` | New: `summary` |

`add_step` also accepts the kinds `read` and `error`. The rules on every operation stay as in the pilot: an `operation_id`, a one-line docstring and no optional inputs.

### The command line

- `uv run -m agent` runs the whole queue. The cap is the number of claims waiting.
- `uv run -m agent --cap 5` runs a capped trial. The queue agent picks which five, and the others stay waiting.
- `uv run -m agent CLM-1001` works one named claim with the claim agent, with the same failure handling and without a run or a to-do list.

The CLI prints the queue agent's tool calls as they happen, then the summary.

## Phases

### Phase 1: Sections, failures and the new status in the backend

Add the section parser and the three document operations, the `failures` column, the `for_handler` status and `fail_claim`. Make `start_claim` start only waiting claims, and remove `get_policy_wording`. Split the instructions into `backend/instructions/queue.md` and `backend/instructions/claim.md`, with placeholder text that Phase 3 finishes, and return both from `get_instructions`.

- [x] `GET /api/documents/sections` lists the wording's sections 1 to 12 and the manual's sections 1 to 14. Manual section 7 lists "Wild animals" and "Pre-existing conditions" among its topics
- [x] `GET /api/documents/manual/sections/9` returns "9. Repeat claims" with the text about the third claim in 12 months. An unknown document or section returns 404
- [x] `GET /api/documents/search?query=wild animal` returns manual section 7 with the matching line. `query=meals receipts` finds manual section 10
- [x] `fail_claim` on an in-progress claim records an `error` step and puts the claim back to `waiting`. After a second failure the claim is `for_handler`. On a claim that isn't in progress it returns 409, so a decided claim can never be sent back
- [x] `start_claim` returns 409 on `in_progress`, `for_handler`, `awaiting_signoff` and `decided` claims
- [x] `GET /api/instructions` returns `queue` and `claim`. `GET /api/policy-wording` returns 404
- [x] `npm run check:python` passes

### Phase 2: Runs and the to-do list in the backend

Add the `runs` table, with each run's to-do list stored on it as JSON because the agent always replaces the whole list, and `start_run`, `write_todos`, `get_current_run` and `finish_run`.

- [x] `start_run` with a cap of 5 returns a run id. `get_current_run` returns it with an empty list and no summary
- [x] `write_todos` replaces the list, in order. Each item's status must be `to_do`, `in_progress`, `done` or `for_handler`, and any other status returns 422
- [x] `finish_run` stores the summary and the finish time
- [x] `get_current_run` always returns the latest run, and returns `null` before the first one
- [x] `npm run check:python` passes with coverage at or above 80%

### Phase 3: The claim agent

Rework `agent/main.py` into the claim agent: the three lookup tools, no wording in the prompt, the claim instructions from the API, `ModelRetryMiddleware` and `ModelCallLimitMiddleware`, and `read` steps. `work_claim(claim_id, llm)` starts the claim, runs a claim agent on a fresh thread, sends the claim through `fail_claim` if the agent raises or ends without a decision, and returns the one-line report. The default model becomes `deepseek/deepseek-v4.1-flash` at low reasoning effort, and `MODEL_NAME` still overrides it. Write `backend/instructions/claim.md` in full from the wording and the manual. `uv run -m agent CLM-1001` works through `work_claim`.

- [x] Stub-model test: the claim agent calls `list_sections`, `read_section` on the wording and on the manual, then decides and pays. The claim is decided and paid, the report is `CLM-1001: approve €420.00, paid`, and the steps include two `read` steps naming the sections
- [x] Stub-model test: a model that raises leaves the claim `waiting` with one `error` step, and the report says it failed and went back in the queue. A second failure leaves it `for_handler`
- [x] Stub-model test: an agent that ends without deciding counts as a failure, so the claim isn't left in progress
- [x] Stub-model test: `work_claim` on a decided claim reports that it is already decided and calls no model
- [x] The system prompt holds the claim instructions and no section of the wording or the manual
- [x] `model()` defaults to `deepseek/deepseek-v4.1-flash` with low reasoning effort, and `MODEL_NAME` overrides it
- [x] The agent package still has no path into `data/` (existing test)
- [x] `npm run check:python` passes

### Phase 4: The queue agent

Add `run_queue(cap, queue_llm, claim_llm)`: it sends claims an interrupted run left in progress through `fail_claim`, starts a run, and runs the queue agent with `list_waiting_claims`, `write_todos`, `work_claim` (with the cap) and `finish_run`, the missed-claims middleware and `ModelRetryMiddleware`. Write `backend/instructions/queue.md` in full. The CLI gets `--cap`.

- [x] Stub-model test, the to-do list: the queue agent writes a list of three claims and ticks them off. `get_current_run` shows each `write_todos` result and the final summary
- [x] Stub-model test, the cap: with a cap of 2 the agent tries three claims. The third is refused with "cap reached" and stays `waiting`, as do the claims it never tried
- [x] Stub-model test, a failure doesn't stop the run: the claim model raises on one claim, and the run carries on and decides the next claim
- [x] Stub-model test, a retry: a claim that fails once is worked again in the same run, decided the second time, and counts once against the cap
- [x] Stub-model test, two failures: the claim ends `for_handler`, its to-do item is marked `for_handler`, and the run finishes
- [x] Stub-model test, missed claims: the agent tries to finish with claims still waiting inside its cap. The middleware names them, and the agent works them before it finishes
- [x] Test: a claim left `in_progress` before the run starts is back in `waiting` with an `error` step
- [x] Test of the CLI: `--cap 5` passes the cap, no arguments uses the number of waiting claims, and a claim id goes to `work_claim`
- [x] `npm run check:python` passes

### Phase 5: The dashboard

The queue page gets a to-do list panel for the current run: when it started, the cap, each item with a status chip (Te doen, Bezig, Klaar, Voor behandelaar) and the summary once the run has finished. It refreshes with the queue. `for_handler` gets its own status chip and count. The claim page gets a panel of the sections the agent read, and shows `read` and `error` steps in the timeline. The instructions page shows both sets of instructions, read only.

- [x] Vitest: the to-do panel renders the items and statuses from a mocked `get_current_run`, shows the summary when the run is finished, and shows a short message when there is no run yet
- [x] Vitest: the queue counts and labels `for_handler` claims as "Voor behandelaar"
- [x] Vitest: the claim page lists the sections read, and shows `error` steps
- [x] Vitest: the instructions page shows the queue instructions and the claim instructions, with no editable field
- [x] E2E: a run with a to-do list posted through the API shows on the queue page, and updates when the list is rewritten
- [x] E2E: a claim with a `read` step posted through the API lists that section on its page
- [x] `npm run check:ts` passes, with strict TypeScript and no `any`

### Phase 6: Live run and the docs

Update `docs/SPEC.md` (the manual is in, under the wording, and leaves "Not for now"), `docs/TECH_STACK.md` (two agents, the model, the middleware) and `docs/STATUS.md` (what's built, the new commands and statuses). Then reseed and run a capped trial on the default model. This costs a few cents.

- [x] `uv run -m backend.seed`, then `uv run -m agent --cap 5` with `npm run dev` running, exits 0 and prints five claims' reports and a summary
- [x] In the browser (Playwright screenshots, as the Playwright MCP server wasn't connected): the queue page's to-do list fills in and gets ticked off during the run, and ends with the summary. Five claims are decided, waiting for sign-off or for a handler, and the other 20 are still `waiting`
- [x] In the browser: each of the five claims' pages shows its steps and the sections it read
- [x] `GET /api/claims` confirms that no claim is left `in_progress`
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is
- [x] `npm run check` passes in full

Result of the live run on 7 December 2026: five claims in 1 minute 44 seconds. CLM-1001 approved and paid €420.00, CLM-1008 approved €2,240.00 and CLM-1011 approved €1,150.00 (both waiting for sign-off), CLM-1018 referred for proof of value, and CLM-1010 declined. The other 20 claims stayed waiting. The queue agent marked the referral's to-do item `for_handler`, so the queue instructions now say that only a claim that failed twice is marked `for_handler`, and a decided claim, a referral included, is `done`.

## Not in this plan

- A way for a handler to put a `for_handler` claim back in the queue, or to finish it themselves. For now it stays visible with its error steps.
- Running two runs at once. One run at a time, as in the pilot.
- Starting a run from the dashboard.
- Scoring against `data/evals/` (Week 2 Day 4), durable state (Week 2 Day 3) and subagents in parallel (Week 2 Day 4).

## Decisions

Confirmed on review:

1. **A claim that fails twice** gets a new status, "Voor behandelaar", rather than a referral. A referral is a decision the agent made, and this claim has no decision.
2. **The cap counts different claims.** Trying a failed claim again in the same run doesn't use up the cap. A trial capped at five therefore never touches a sixth claim.
3. **A claim approved but not yet paid when its run failed** (decided, then the provider fails before `pay_claim`) is decided, so it can't go back in the queue without risking a second decision. The report line says "approved, not paid" and the summary flags it for the handlers. The harness doesn't pay it automatically.
4. **One named claim** (`uv run -m agent CLM-1001`) runs without a run or a to-do list, so the queue page keeps showing the last full run.
5. **Euro.** The sign-off limit is €1,000, as in `docs/SPEC.md` and `docs/HARNESS.md`. As in the pilot, the agent reads the `$` amounts in the data as Euro.
