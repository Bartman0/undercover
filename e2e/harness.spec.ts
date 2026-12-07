import { expect, test } from "@playwright/test";

test("the queue page shows the agent's to-do list as it changes", async ({
  page,
  request,
}) => {
  const run = (await (
    await request.post("/api/runs", { data: { cap: 2 } })
  ).json()) as { run_id: number };
  const write = (todos: [string, string][]) =>
    request.put(`/api/runs/${String(run.run_id)}/todos`, {
      data: { todos: todos.map(([content, status]) => ({ content, status })) },
    });

  await write([
    ["CLM-1004: bag stolen in Lisbon", "in_progress"],
    ["CLM-1001: flight canceled", "to_do"],
  ]);
  await page.goto("/");
  const list = page.getByRole("list", { name: "Takenlijst" });
  await expect(list.getByRole("listitem").first()).toHaveText(
    "BezigCLM-1004: bag stolen in Lisbon",
  );

  await write([
    ["CLM-1004: bag stolen in Lisbon", "done"],
    ["CLM-1001: flight canceled", "in_progress"],
  ]);
  await expect(list.getByRole("listitem").first()).toHaveText(
    "KlaarCLM-1004: bag stolen in Lisbon",
  );
  await request.post(`/api/runs/${String(run.run_id)}/finish`, {
    data: { summary: "Two claims worked." },
  });
  await expect(page.getByText("Two claims worked.")).toBeVisible();
});

test("a claim page lists the sections the agent read", async ({
  page,
  request,
}) => {
  await request.post("/api/claims/CLM-1015/steps", {
    data: {
      thread_id: "e2e",
      kind: "read",
      text: "Claims manual 9. Repeat claims\n\nBefore deciding any claim...",
    },
  });
  await page.goto("/#/claims/CLM-1015");
  await expect(
    page
      .getByRole("list", { name: "Gelezen secties" })
      .getByText("Claims manual 9. Repeat claims"),
  ).toBeVisible();
});
