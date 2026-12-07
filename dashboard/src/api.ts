export type Status =
  "waiting" | "in_progress" | "awaiting_signoff" | "decided" | "for_handler";
export type Decision = "approve" | "decline" | "refer";

export interface ClaimState {
  status: Status;
  decision: Decision | null;
  payout: number | null;
  reason: string | null;
  policy_section: string | null;
  signed_off_by: string | null;
  paid_amount: number | null;
  failures: number;
}

export interface ClaimSummary extends ClaimState {
  claim_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  amount_claimed: number;
  submitted_on: string;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Claim extends ClaimState {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: Item[];
  amount_claimed: number;
  documents: ClaimDocument[];
}

export interface Policy {
  policy_id: string;
  purchased_on: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
  plan_details: { name: string; deductible: number };
  add_on_details: { add_on: string; name: string }[];
}

export interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface ClaimHistory {
  name: string;
  customer_since: string;
  previous_claims: PreviousClaim[];
}

export interface Step {
  step_id: number;
  kind: "message" | "tool_call" | "tool_result" | "read" | "error";
  text: string;
  created_at: string;
}

export type TodoStatus = "to_do" | "in_progress" | "done" | "for_handler";

export interface Todo {
  content: string;
  status: TodoStatus;
}

export interface Run {
  run_id: number;
  cap: number;
  started_at: string;
  finished_at: string | null;
  summary: string | null;
  todos: Todo[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
}

async function send<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok)
    throw new Error(`${path} returned ${String(response.status)}`);
  return (await response.json()) as T;
}

export function getJson<T>(path: string): Promise<T> {
  return send<T>(path);
}

export function postJson<T>(path: string, body: unknown): Promise<T> {
  return send<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
