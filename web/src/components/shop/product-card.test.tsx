import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { buildProductSummary } from "@/test/factories";

import { ProductCard } from "./product-card";

describe("ProductCard", () => {
  it("links to the product page", () => {
    render(<ProductCard product={buildProductSummary({ slug: "button-mushrooms" })} />);

    expect(screen.getByRole("link")).toHaveAttribute("href", "/products/button-mushrooms");
  });

  it("shows the name, category and description", () => {
    render(<ProductCard product={buildProductSummary()} />);

    expect(screen.getByRole("heading", { name: "Button Mushrooms" })).toBeInTheDocument();
    expect(screen.getByText("Mushrooms")).toBeInTheDocument();
    expect(screen.getByText("Fresh white button mushrooms")).toBeInTheDocument();
  });

  it("shows a price range for a multi-pack product", () => {
    render(
      <ProductCard
        product={buildProductSummary({
          min_price_paise: 4500,
          max_price_paise: 9900,
          has_price_range: true,
        })}
      />,
    );

    expect(screen.getByText(/\u20b945/)).toBeInTheDocument();
    expect(screen.getByText(/\u20b999/)).toBeInTheDocument();
  });

  it("summarises how many pack sizes are on offer", () => {
    render(<ProductCard product={buildProductSummary({ variant_count: 3 })} />);

    expect(screen.getByText("3 pack sizes")).toBeInTheDocument();
  });

  it("uses the singular for a single pack size", () => {
    render(<ProductCard product={buildProductSummary({ variant_count: 1 })} />);

    expect(screen.getByText("1 pack size")).toBeInTheDocument();
  });

  it("shows the discount flag when there is a genuine saving", () => {
    render(
      <ProductCard
        product={buildProductSummary({ discount_percent: 18, stock_status: "in_stock" })}
      />,
    );

    expect(screen.getByText("18% off")).toBeInTheDocument();
  });

  it("marks a sold-out product and drops the discount flag", () => {
    render(
      <ProductCard
        product={buildProductSummary({ stock_status: "out_of_stock", discount_percent: 18 })}
      />,
    );

    expect(screen.getByText("Sold out")).toBeInTheDocument();
    expect(screen.queryByText("18% off")).not.toBeInTheDocument();
  });

  it("flags low stock", () => {
    render(<ProductCard product={buildProductSummary({ stock_status: "low_stock" })} />);

    expect(screen.getByText("Only a few left")).toBeInTheDocument();
  });

  it("stays quiet when stock is healthy", () => {
    render(<ProductCard product={buildProductSummary({ stock_status: "in_stock" })} />);

    expect(screen.queryByText("In stock")).not.toBeInTheDocument();
  });

  it("falls back to a labelled tile when there is no photo", () => {
    render(<ProductCard product={buildProductSummary({ image_url: null })} />);

    expect(
      screen.getByRole("img", { name: /Button Mushrooms \(no photo available\)/ }),
    ).toBeInTheDocument();
  });
});
