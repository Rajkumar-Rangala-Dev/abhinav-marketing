import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CartProvider } from "@/lib/cart/cart-context";
import { buildProductDetail, buildVariant } from "@/test/factories";

import { VariantPicker } from "./variant-picker";

vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

function renderPicker(product = buildProductDetail()) {
  return render(
    <CartProvider>
      <VariantPicker product={product} />
    </CartProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
});

describe("VariantPicker", () => {
  it("lists every pack size as a radio option", () => {
    renderPicker();

    expect(screen.getAllByRole("radio")).toHaveLength(2);
    // Each option's accessible name comes from its wrapping label.
    expect(screen.getByRole("radio", { name: /200 g/ })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /500 g/ })).toBeInTheDocument();
  });

  it("preselects the cheapest available pack", () => {
    renderPicker();

    const [first] = screen.getAllByRole("radio");
    expect(first).toBeChecked();
  });

  it("skips a sold-out pack when choosing the default", () => {
    renderPicker(
      buildProductDetail({
        variants: [
          buildVariant({ label: "200 g", available_qty: 0 }),
          buildVariant({ label: "500 g", price_paise: 9900, available_qty: 12 }),
        ],
      }),
    );

    const radios = screen.getAllByRole("radio");
    expect(radios[0]).not.toBeChecked();
    expect(radios[1]).toBeChecked();
  });

  it("disables a sold-out pack and says so", () => {
    renderPicker(
      buildProductDetail({
        variants: [
          buildVariant({ label: "200 g", available_qty: 0 }),
          buildVariant({ label: "500 g", price_paise: 9900, available_qty: 5 }),
        ],
      }),
    );

    expect(screen.getAllByRole("radio")[0]).toBeDisabled();
    expect(screen.getByText("Currently sold out")).toBeInTheDocument();
  });

  it("switches the headline price when another pack is chosen", async () => {
    const user = userEvent.setup();
    renderPicker();

    await user.click(screen.getAllByRole("radio")[1]!);

    // The 500 g pack costs Rs 99; it now appears both in the option and the summary.
    expect(screen.getAllByText("\u20b999").length).toBeGreaterThan(1);
  });

  it("adds the chosen quantity to the cart", async () => {
    const user = userEvent.setup();
    renderPicker();

    await user.click(screen.getByRole("button", { name: /increase quantity/i }));
    await user.click(screen.getByRole("button", { name: /add to cart/i }));

    expect(screen.getByText("2 already in your cart")).toBeInTheDocument();
  });

  it("resets the quantity to one after adding", async () => {
    const user = userEvent.setup();
    renderPicker();

    await user.click(screen.getByRole("button", { name: /increase quantity/i }));
    await user.click(screen.getByRole("button", { name: /add to cart/i }));

    expect(screen.getByText("Quantity:").parentElement).toHaveTextContent("1");
  });

  it("cannot add more than the available stock", async () => {
    const user = userEvent.setup();
    renderPicker(
      buildProductDetail({ variants: [buildVariant({ label: "200 g", available_qty: 2 })] }),
    );

    const increase = screen.getByRole("button", { name: /increase quantity/i });
    await user.click(increase);
    expect(increase).toBeDisabled();          // 2 is the ceiling

    await user.click(screen.getByRole("button", { name: /add to cart/i }));

    expect(screen.getByText("2 already in your cart")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /add to cart/i })).toBeDisabled();
    expect(screen.getByText(/that is all we have of this pack/i)).toBeInTheDocument();
  });

  it("warns when stock is below the per-order maximum", () => {
    renderPicker(
      buildProductDetail({
        variants: [buildVariant({ label: "200 g", available_qty: 3, max_order_qty: 20 })],
      }),
    );

    expect(screen.getByText("Only 3 left in stock.")).toBeInTheDocument();
  });

  it("shows a sold-out button when nothing is available", () => {
    renderPicker(
      buildProductDetail({
        variants: [buildVariant({ label: "200 g", available_qty: 0 })],
      }),
    );

    expect(screen.getByRole("button", { name: /sold out/i })).toBeDisabled();
  });
});
