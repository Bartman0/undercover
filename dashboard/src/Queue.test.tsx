import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Queue } from "./Queue";
import { mockApi, summary } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the queue with each claim's status and the counts", async () => {
  mockApi({
    "GET /api/claims": [
      summary(),
      summary({ claim_id: "CLM-1002", status: "in_progress" }),
      summary({
        claim_id: "CLM-1003",
        status: "awaiting_signoff",
        decision: "approve",
        payout: 1250,
      }),
      summary({
        claim_id: "CLM-1004",
        status: "decided",
        decision: "decline",
        payout: 0,
      }),
    ],
  });
  render(<Queue />);

  const link = await screen.findByRole("link", { name: "CLM-1003" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1003");
  const row = link.closest("tr");
  if (!row) throw new Error("no row");
  expect(within(row).getByText("Wacht op akkoord")).toBeDefined();
  expect(within(row).getByText("Goedgekeurd")).toBeDefined();
  expect(within(row).getByText("€1.250,00")).toBeDefined();
  expect(screen.getByText("Afgewezen")).toBeDefined();

  const counts = within(
    screen.getByRole("list", { name: "Claims per status" }),
  );
  for (const label of [
    "Wachtend",
    "In behandeling",
    "Wacht op akkoord",
    "Besloten",
  ]) {
    expect(counts.getByText(label).nextSibling?.textContent).toBe("1");
  }
});
