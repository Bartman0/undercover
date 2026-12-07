import { expect, test, type APIRequestContext } from "@playwright/test";

async function approve(
  request: APIRequestContext,
  claimId: string,
  payout: number,
) {
  await request.post(`/api/claims/${claimId}/start`);
  const response = await request.post(`/api/claims/${claimId}/decision`, {
    data: {
      decision: "approve",
      payout,
      reason: "Covered by the wording.",
      policy_section: "5. Baggage and Personal Effects",
    },
  });
  expect(response.ok()).toBe(true);
}

test("the queue shows every claim and opens one", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("tbody tr")).toHaveCount(25);
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page.getByRole("heading", { name: /CLM-1001/u })).toBeVisible();
  await expect(page.getByText(/My flight home from Rome/u)).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
});

test("a handler signs off a payout over the limit", async ({
  page,
  request,
}) => {
  await approve(request, "CLM-1011", 1250);
  const blocked = await request.post("/api/claims/CLM-1011/payment", {
    data: { amount: 1250 },
  });
  expect(blocked.status()).toBe(403);

  await page.goto("/#/claims/CLM-1011");
  await expect(
    page.locator(".title").getByText("Wacht op akkoord"),
  ).toBeVisible();
  await page
    .getByLabel("Behandelaar")
    .selectOption({ label: "Marcus Oyelaran" });
  await page
    .getByRole("button", { name: "Akkoord geven en uitbetalen" })
    .click();

  await expect(page.locator(".title").getByText("Besloten")).toBeVisible();
  await expect(
    page.getByText("Uitbetaald: €1.250,00, met akkoord van Marcus Oyelaran"),
  ).toBeVisible();

  await page.getByRole("link", { name: "Wachtrij" }).click();
  const row = page.getByRole("row", { name: /CLM-1011/u });
  await expect(row.getByText("Besloten")).toBeVisible();
});

test("the claim page shows the agent's steps", async ({ page, request }) => {
  for (const [kind, text] of [
    ["tool_call", 'get_claim({"claim_id": "CLM-1020"})'],
    ["message", "Declined under section 9."],
  ]) {
    await request.post("/api/claims/CLM-1020/steps", {
      data: { thread_id: "e2e", kind, text },
    });
  }
  await page.goto("/#/claims/CLM-1020");
  await expect(
    page.getByText('get_claim({"claim_id": "CLM-1020"})'),
  ).toBeVisible();
  await expect(page.getByText("Declined under section 9.")).toBeVisible();
});

test("the instructions page shows the agent's instructions", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructies" }).click();
  await expect(
    page.getByRole("heading", { name: "Instructies van de agent" }),
  ).toBeVisible();
  await expect(page.getByText(/How to work a claim/u)).toBeVisible();
  await expect(page.getByText(/How to run the queue/u)).toBeVisible();
});
