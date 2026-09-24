import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Price } from "./price";

describe("Price", () => {
  it("shows the selling price", () => {
    render(<Price pricePaise={4500} />);

    expect(screen.getByText("\u20b945")).toBeInTheDocument();
  });

  it("shows the struck-through MRP and the saving", () => {
    render(<Price pricePaise={4500} mrpPaise={5500} />);

    expect(screen.getByText("\u20b955").tagName).toBe("S");
    expect(screen.getByText("18% off")).toBeInTheDocument();
  });

  it("labels the MRP for screen readers so it is not mistaken for the price", () => {
    render(<Price pricePaise={4500} mrpPaise={5500} />);

    expect(screen.getByText("Maximum retail price")).toBeInTheDocument();
  });

  it("hides the MRP when it does not beat the price", () => {
    render(<Price pricePaise={4500} mrpPaise={4500} />);

    expect(screen.queryByText("0% off")).not.toBeInTheDocument();
  });

  it("renders a range when a product has several pack prices", () => {
    render(<Price pricePaise={4500} maxPricePaise={9900} />);

    expect(screen.getByText(/\u20b945/)).toBeInTheDocument();
    expect(screen.getByText(/\u20b999/)).toBeInTheDocument();
  });

  it("omits the discount on a range, since it would be ambiguous", () => {
    render(<Price pricePaise={4500} mrpPaise={5500} maxPricePaise={9900} />);

    expect(screen.queryByText("18% off")).not.toBeInTheDocument();
  });
});
