import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { claim, claimRoutes, mockApi, summary } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("routes between the queue, a claim and the instructions", async () => {
  mockApi({
    "GET /api/claims": [summary()],
    "GET /api/runs/current": null,
    "GET /api/instructions": {
      queue: "# Running the queue\n\nWork the queue.",
      claim: "# Working a claim\n\nWork the claim.",
    },
    ...claimRoutes(claim()),
  });
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Wachtrij" }),
  ).toBeDefined();

  act(() => {
    window.location.hash = "#/claims/CLM-1001";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(
    await screen.findByText("My flight home from Rome was canceled."),
  ).toBeDefined();

  act(() => {
    window.location.hash = "#/instructies";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(await screen.findByText(/Work the claim\./u)).toBeDefined();
  expect(screen.getByText(/Work the queue\./u)).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "De wachtrij afwerken" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Een claim behandelen" }),
  ).toBeDefined();
  expect(screen.getByText(/Alleen lezen/u)).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
});
