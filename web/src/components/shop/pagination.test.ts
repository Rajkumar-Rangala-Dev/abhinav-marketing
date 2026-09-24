import { describe, expect, it } from "vitest";

import { pageNumbers } from "./pagination";

describe("pageNumbers", () => {
  it("lists every page when there are few", () => {
    expect(pageNumbers(1, 5)).toEqual([1, 2, 3, 4, 5]);
  });

  it("shows all seven without gaps", () => {
    expect(pageNumbers(4, 7)).toEqual([1, 2, 3, 4, 5, 6, 7]);
  });

  it("gaps the tail when near the start", () => {
    expect(pageNumbers(2, 20)).toEqual([1, 2, 3, "gap", 20]);
  });

  it("gaps both sides in the middle", () => {
    expect(pageNumbers(10, 20)).toEqual([1, "gap", 9, 10, 11, "gap", 20]);
  });

  it("gaps the head when near the end", () => {
    expect(pageNumbers(19, 20)).toEqual([1, "gap", 18, 19, 20]);
  });

  it("always includes the first and last page", () => {
    const pages = pageNumbers(10, 50);

    expect(pages[0]).toBe(1);
    expect(pages.at(-1)).toBe(50);
  });

  it("never repeats a page number", () => {
    const pages = pageNumbers(3, 20).filter((page): page is number => page !== "gap");

    expect(new Set(pages).size).toBe(pages.length);
  });
});
