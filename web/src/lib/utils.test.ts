import { describe, expect, it } from "vitest";

import { cn, discountPercent, formatDistance, formatPaise, formatUnit } from "./utils";

describe("formatPaise", () => {
  it("drops decimals for whole rupee amounts", () => {
    expect(formatPaise(4500)).toBe("\u20b945");
    expect(formatPaise(0)).toBe("\u20b90");
  });

  it("shows paise when there is a remainder", () => {
    expect(formatPaise(4550)).toBe("\u20b945.50");
    expect(formatPaise(1)).toBe("\u20b90.01");
  });

  it("can be forced to always show paise, for aligned columns", () => {
    expect(formatPaise(4500, { alwaysShowPaise: true })).toBe("\u20b945.00");
  });

  it("uses Indian digit grouping", () => {
    expect(formatPaise(100000)).toBe("\u20b91,000");
    expect(formatPaise(12345678900)).toBe("\u20b912,34,56,789");
  });

  it("handles negatives, as used for refunds", () => {
    expect(formatPaise(-4500)).toBe("-\u20b945");
  });
});

describe("formatUnit", () => {
  it.each([
    ["g", 200, "200 g"],
    ["kg", 1, "1 kg"],
    ["ml", 500, "500 ml"],
    ["l", 1, "1 litre"],
    ["l", 2, "2 litres"],
    ["piece", 1, "1 piece"],
    ["piece", 4, "4 pieces"],
    ["packet", 1, "1 pack"],
  ])("formats %s %d as %s", (unit, value, expected) => {
    expect(formatUnit(unit, value)).toBe(expected);
  });
});

describe("formatDistance", () => {
  it("switches to metres below a kilometre", () => {
    expect(formatDistance(0.8)).toBe("800 m away");
  });

  it("shows one decimal for kilometres", () => {
    expect(formatDistance(1)).toBe("1.0 km away");
    expect(formatDistance(4.24)).toBe("4.2 km away");
    expect(formatDistance(19.96)).toBe("20.0 km away");
  });
});

describe("discountPercent", () => {
  it("returns the rounded saving", () => {
    expect(discountPercent(4500, 5500)).toBe(18);
  });

  it("returns null when there is no genuine discount", () => {
    expect(discountPercent(4500, null)).toBeNull();
    expect(discountPercent(4500, 4500)).toBeNull();
    expect(discountPercent(4500, 4000)).toBeNull();
  });
});

describe("cn", () => {
  it("lets later Tailwind classes win", () => {
    expect(cn("px-2 py-1", "px-4")).toBe("py-1 px-4");
  });

  it("ignores falsy values", () => {
    expect(cn("px-2", false, undefined, null, "text-sm")).toBe("px-2 text-sm");
  });
});
