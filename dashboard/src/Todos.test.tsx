import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Run } from "./api";
import { mockApi } from "./testing";
import { Todos } from "./Todos";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const run: Run = {
  run_id: 1,
  cap: 5,
  started_at: "2026-12-07T10:00:00+00:00",
  finished_at: null,
  summary: null,
  todos: [],
};

it("says when the agent hasn't run yet", async () => {
  mockApi({ "GET /api/runs/current": null });
  render(<Todos />);
  expect(
    await screen.findByText("De agent heeft de wachtrij nog niet gedraaid."),
  ).toBeDefined();
});

it("shows the to-do list filling in and the summary at the end", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const routes = { "GET /api/runs/current": run as Run | null };
  mockApi(routes);
  render(<Todos />);
  expect(await screen.findByText("De agent maakt zijn plan.")).toBeDefined();
  expect(screen.getByText(/Bezig\./u)).toBeDefined();

  routes["GET /api/runs/current"] = {
    ...run,
    todos: [
      { content: "CLM-1004: bag stolen in Lisbon", status: "done" },
      { content: "CLM-1001: flight canceled", status: "in_progress" },
      { content: "CLM-1007: hotel fire", status: "for_handler" },
      { content: "Check for missed claims", status: "to_do" },
    ],
  };
  await vi.advanceTimersByTimeAsync(3000);
  const list = within(await screen.findByRole("list", { name: "Takenlijst" }));
  expect(list.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "KlaarCLM-1004: bag stolen in Lisbon",
    "BezigCLM-1001: flight canceled",
    "Voor behandelaarCLM-1007: hotel fire",
    "Te doenCheck for missed claims",
  ]);

  routes["GET /api/runs/current"] = {
    ...run,
    finished_at: "2026-12-07T10:05:00+00:00",
    summary: "Three claims worked.",
  };
  await vi.advanceTimersByTimeAsync(3000);
  expect(await screen.findByText("Three claims worked.")).toBeDefined();
  expect(screen.getByRole("heading", { name: "Samenvatting" })).toBeDefined();
  expect(screen.getByText(/Klaar om/u)).toBeDefined();
});
