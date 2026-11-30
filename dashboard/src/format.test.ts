import { expect, it } from "vitest";
import { claimType, date, money } from "./format";

it("formats money the Dutch way, as the brand guide shows", () => {
  expect(money(1250)).toBe("€1.250,00");
  expect(money(420)).toBe("€420,00");
});

it("formats dates and claim types in Dutch", () => {
  expect(date("2026-06-24")).toBe("24-06-2026");
  expect(claimType("trip_delay")).toBe("Reisvertraging");
  expect(claimType("something_new")).toBe("something_new");
});
