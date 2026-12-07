import { vi } from "vitest";
import type { Claim, ClaimSummary, Handler, Policy, Step } from "./api";

export type Routes = Record<string, unknown>;

/** Stub fetch with canned replies, keyed like "GET /api/claims". */
export function mockApi(routes: Routes) {
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    return Promise.resolve(
      key in routes
        ? Response.json(routes[key])
        : new Response("{}", { status: 404 }),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const state = {
  status: "waiting",
  decision: null,
  payout: null,
  reason: null,
  policy_section: null,
  signed_off_by: null,
  paid_amount: null,
  failures: 0,
} as const;

export function summary(overrides: Partial<ClaimSummary> = {}): ClaimSummary {
  return {
    ...state,
    claim_id: "CLM-1001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled",
    amount_claimed: 420,
    submitted_on: "2026-06-24",
    ...overrides,
  };
}

export function claim(overrides: Partial<Claim> = {}): Claim {
  return {
    ...state,
    claim_id: "CLM-1001",
    policy_id: "POL-2001",
    customer_id: "CUS-3001",
    claim_type: "trip_delay",
    submitted_on: "2026-06-24",
    incident_date: "2026-06-18",
    incident_location: "Rome, Italy",
    summary: "Flight home canceled",
    story: "My flight home from Rome was canceled.",
    items: [
      { description: "Airport hotel", category: "accommodation", amount: 245 },
    ],
    amount_claimed: 245,
    documents: [
      { name: "Hotel receipt", type: "receipt", content: "One night." },
    ],
    ...overrides,
  };
}

export const policy: Policy = {
  policy_id: "POL-2001",
  purchased_on: "2026-04-22",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: 3100,
  },
  travelers: ["Maya Patel"],
  plan_details: { name: "UnderCover Premium", deductible: 50 },
  add_on_details: [],
};

export const handlers: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
  },
  { handler_id: "HND-02", name: "Marcus Oyelaran", role: "Claims Handler" },
];

export function step(step_id: number, kind: Step["kind"], text: string): Step {
  return { step_id, kind, text, created_at: "2026-11-30T10:00:00+00:00" };
}

export function claimRoutes(current: Claim, steps: Step[] = []): Routes {
  return {
    "GET /api/claims/CLM-1001": current,
    "GET /api/claims/CLM-1001/steps": steps,
    "GET /api/policies/POL-2001": policy,
    "GET /api/customers/CUS-3001/claim-history": {
      name: "Maya Patel",
      customer_since: "2023-04-11",
      previous_claims: [
        {
          claim_id: "CLM-0412",
          filed_on: "2024-08-19",
          claim_type: "baggage_delay",
          summary: "Bag arrived late",
          outcome: "approved",
          amount_paid: 140,
        },
      ],
    },
    "GET /api/handlers": handlers,
  };
}
