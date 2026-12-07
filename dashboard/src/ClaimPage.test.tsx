import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ClaimPage } from "./ClaimPage";
import { claim, claimRoutes, mockApi, step } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("shows the claim in full with the agent's decision", async () => {
  mockApi(
    claimRoutes(
      claim({
        status: "decided",
        decision: "approve",
        payout: 245,
        reason: "The delay was covered.",
        policy_section: "3. Trip Delay",
        paid_amount: 245,
      }),
    ),
  );
  render(<ClaimPage claimId="CLM-1001" />);

  expect(await screen.findByText("The delay was covered.")).toBeDefined();
  expect(screen.getByText("Goedgekeurd")).toBeDefined();
  expect(screen.getByText("Polisvoorwaarden: 3. Trip Delay")).toBeDefined();
  expect(screen.getByText(/Uitbetaald/u).textContent).toBe(
    "Uitbetaald: €245,00",
  );
  expect(
    screen.getByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByText("Hotel receipt")).toBeDefined();
  expect(await screen.findByText("UnderCover Premium")).toBeDefined();
  expect(await screen.findByText(/Bag arrived late/u)).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});

it("shows a waiting claim with no decision and no sign-off", async () => {
  mockApi(claimRoutes(claim()));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("Nog geen besluit.")).toBeDefined();
  expect(screen.getByText("De agent heeft nog niets gedaan.")).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});

it("shows the agent's steps as they come in", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const routes = claimRoutes(claim({ status: "in_progress" }), [
    step(1, "tool_call", 'get_claim({"claim_id": "CLM-1001"})'),
  ]);
  mockApi(routes);
  render(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText('get_claim({"claim_id": "CLM-1001"})'),
  ).toBeDefined();

  routes["GET /api/claims/CLM-1001/steps"] = [
    step(1, "tool_call", 'get_claim({"claim_id": "CLM-1001"})'),
    step(2, "tool_result", 'get_claim: {"claim_id": "CLM-1001"}'),
    step(3, "message", "Approved."),
  ];
  await vi.advanceTimersByTimeAsync(2000);
  expect(await screen.findByText("Approved.")).toBeDefined();
  expect(screen.getByText("get_claim", { selector: "summary" })).toBeDefined();
  expect(screen.getAllByText(/Actie|Resultaat|Bericht/u)).toHaveLength(3);
});

it("lets a handler sign off a payout over the limit", async () => {
  const waiting = claim({
    status: "awaiting_signoff",
    decision: "approve",
    payout: 1250,
    reason: "Covered.",
    policy_section: "5. Baggage and Personal Effects",
  });
  const routes = claimRoutes(waiting);
  const signedOff = {
    ...waiting,
    status: "decided",
    signed_off_by: "HND-02",
    paid_amount: 1250,
  };
  routes["POST /api/claims/CLM-1001/sign-off"] = signedOff;
  const fetchMock = mockApi(routes);
  render(<ClaimPage claimId="CLM-1001" />);

  const select = await screen.findByLabelText("Behandelaar");
  fireEvent.change(select, { target: { value: "HND-02" } });
  fireEvent.click(
    screen.getByRole("button", { name: "Akkoord geven en uitbetalen" }),
  );

  expect(await screen.findByText("Besloten")).toBeDefined();
  expect(screen.getByText(/Uitbetaald/u).textContent).toBe(
    "Uitbetaald: €1.250,00, met akkoord van Marcus Oyelaran",
  );
  expect(screen.queryByRole("button")).toBeNull();
  expect(fetchMock).toHaveBeenCalledWith("/api/claims/CLM-1001/sign-off", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handler_id: "HND-02" }),
  });
});

it("lists the sections the agent read and shows its errors", async () => {
  mockApi(
    claimRoutes(claim({ status: "for_handler", failures: 2 }), [
      step(1, "read", "Claims manual 9. Repeat claims\n\nA third claim..."),
      step(2, "read", "Policy wording 3. Trip Delay\n\nWe pay when..."),
      step(3, "read", "Claims manual 9. Repeat claims\n\nA third claim..."),
      step(4, "error", "TimeoutError: the provider timed out"),
    ]),
  );
  render(<ClaimPage claimId="CLM-1001" />);
  const read = within(
    await screen.findByRole("list", { name: "Gelezen secties" }),
  );
  expect(read.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "Claims manual 9. Repeat claims",
    "Policy wording 3. Trip Delay",
  ]);
  expect(
    screen.getAllByText("Policy wording 3. Trip Delay", {
      selector: "summary",
    }),
  ).toHaveLength(1);
  expect(
    screen.getByText("TimeoutError: the provider timed out"),
  ).toBeDefined();
  expect(screen.getByText("Fout")).toBeDefined();
  expect(screen.getByText(/Een behandelaar neemt hem over/u)).toBeDefined();
  expect(screen.getAllByText("Voor behandelaar")).toHaveLength(1);
});
