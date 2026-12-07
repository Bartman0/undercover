import type { Decision, Status, Step, TodoStatus } from "./api";

const euro = new Intl.NumberFormat("nl-NL", {
  style: "currency",
  currency: "EUR",
});

/** €1.250,00, as in the brand guide: Dutch format with no space after the sign. */
export function money(amount: number): string {
  return euro.format(amount).replace(/\s/u, "");
}

/** 24-06-2026 */
export function date(iso: string): string {
  return new Date(iso).toLocaleDateString("nl-NL", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

/** 14:03:09 */
export function time(iso: string): string {
  return new Date(iso).toLocaleTimeString("nl-NL");
}

export const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "awaiting_signoff",
  "decided",
  "for_handler",
];

export const statusLabels: Record<Status, string> = {
  waiting: "Wachtend",
  in_progress: "In behandeling",
  awaiting_signoff: "Wacht op akkoord",
  decided: "Besloten",
  for_handler: "Voor behandelaar",
};

export const todoLabels: Record<TodoStatus, string> = {
  to_do: "Te doen",
  in_progress: "Bezig",
  done: "Klaar",
  for_handler: "Voor behandelaar",
};

export const decisionLabels: Record<Decision, string> = {
  approve: "Goedgekeurd",
  decline: "Afgewezen",
  refer: "Doorverwezen",
};

export const stepLabels: Record<Step["kind"], string> = {
  message: "Bericht",
  tool_call: "Actie",
  tool_result: "Resultaat",
  read: "Gelezen",
  error: "Fout",
};

const claimTypes: Record<string, string> = {
  baggage: "Bagage",
  baggage_delay: "Vertraagde bagage",
  emergency_medical: "Medische noodhulp",
  passport: "Paspoort en reisdocumenten",
  trip_cancellation: "Annulering",
  trip_delay: "Reisvertraging",
  trip_interruption: "Reisonderbreking",
};

export function claimType(type: string): string {
  return claimTypes[type] ?? type;
}
