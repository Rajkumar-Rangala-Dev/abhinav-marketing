import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { CartProvider, useCart } from "./cart-context";

const STORAGE_KEY = "abhinav.cart.v1";

function Harness() {
  const { lines, itemCount, addItem, setQty, removeItem, clear, qtyOf } = useCart();

  return (
    <div>
      <output data-testid="count">{itemCount}</output>
      <output data-testid="lines">{JSON.stringify(lines)}</output>
      <output data-testid="qty-7">{qtyOf(7)}</output>
      <button onClick={() => addItem(7)}>add 7</button>
      <button onClick={() => addItem(7, 3, 4)}>add 7 x3 max4</button>
      <button onClick={() => addItem(9, 2)}>add 9 x2</button>
      <button onClick={() => setQty(7, 5)}>set 7 to 5</button>
      <button onClick={() => setQty(7, 0)}>set 7 to 0</button>
      <button onClick={() => removeItem(7)}>remove 7</button>
      <button onClick={clear}>clear</button>
    </div>
  );
}

function renderCart() {
  return render(
    <CartProvider>
      <Harness />
    </CartProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
});

describe("CartProvider", () => {
  it("starts empty", () => {
    renderCart();

    expect(screen.getByTestId("count")).toHaveTextContent("0");
  });

  it("adds an item", async () => {
    const user = userEvent.setup();
    renderCart();

    await user.click(screen.getByText("add 7"));

    expect(screen.getByTestId("count")).toHaveTextContent("1");
    expect(screen.getByTestId("qty-7")).toHaveTextContent("1");
  });

  it("accumulates quantity for the same variant instead of duplicating the line", async () => {
    const user = userEvent.setup();
    renderCart();

    await user.click(screen.getByText("add 7"));
    await user.click(screen.getByText("add 7"));

    expect(JSON.parse(screen.getByTestId("lines").textContent!)).toEqual([
      { variantId: 7, qty: 2 },
    ]);
  });

  it("respects the maximum when adding", async () => {
    const user = userEvent.setup();
    renderCart();

    await user.click(screen.getByText("add 7 x3 max4"));
    await user.click(screen.getByText("add 7 x3 max4"));

    expect(screen.getByTestId("qty-7")).toHaveTextContent("4");
  });

  it("counts every line", async () => {
    const user = userEvent.setup();
    renderCart();

    await user.click(screen.getByText("add 7"));
    await user.click(screen.getByText("add 9 x2"));

    expect(screen.getByTestId("count")).toHaveTextContent("3");
  });

  it("sets an explicit quantity", async () => {
    const user = userEvent.setup();
    renderCart();

    await user.click(screen.getByText("add 7"));
    await user.click(screen.getByText("set 7 to 5"));

    expect(screen.getByTestId("qty-7")).toHaveTextContent("5");
  });

  it("removes the line when the quantity reaches zero", async () => {
    const user = userEvent.setup();
    renderCart();

    await user.click(screen.getByText("add 7"));
    await user.click(screen.getByText("set 7 to 0"));

    expect(JSON.parse(screen.getByTestId("lines").textContent!)).toEqual([]);
  });

  it("removes an item", async () => {
    const user = userEvent.setup();
    renderCart();

    await user.click(screen.getByText("add 7"));
    await user.click(screen.getByText("remove 7"));

    expect(screen.getByTestId("count")).toHaveTextContent("0");
  });

  it("clears everything", async () => {
    const user = userEvent.setup();
    renderCart();

    await user.click(screen.getByText("add 7"));
    await user.click(screen.getByText("add 9 x2"));
    await user.click(screen.getByText("clear"));

    expect(screen.getByTestId("count")).toHaveTextContent("0");
  });

  it("persists to localStorage", async () => {
    const user = userEvent.setup();
    renderCart();

    await user.click(screen.getByText("add 7"));

    expect(JSON.parse(window.localStorage.getItem(STORAGE_KEY)!)).toEqual([
      { variantId: 7, qty: 1 },
    ]);
  });

  it("restores a saved cart on load", () => {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify([{ variantId: 7, qty: 4 }]));

    renderCart();

    expect(screen.getByTestId("count")).toHaveTextContent("4");
  });

  it("ignores corrupt storage rather than breaking the shop", () => {
    window.localStorage.setItem(STORAGE_KEY, "{not json");

    renderCart();

    expect(screen.getByTestId("count")).toHaveTextContent("0");
  });

  it("drops malformed lines", () => {
    window.localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify([{ variantId: 7, qty: 2 }, { variantId: "x", qty: 1 }, { qty: 3 }]),
    );

    renderCart();

    expect(JSON.parse(screen.getByTestId("lines").textContent!)).toEqual([
      { variantId: 7, qty: 2 },
    ]);
  });

  it("drops non-positive quantities", () => {
    window.localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify([{ variantId: 7, qty: 0 }, { variantId: 8, qty: -2 }]),
    );

    renderCart();

    expect(screen.getByTestId("count")).toHaveTextContent("0");
  });

  it("picks up a change made in another tab", async () => {
    renderCart();

    window.localStorage.setItem(STORAGE_KEY, JSON.stringify([{ variantId: 7, qty: 9 }]));
    await act(async () => {
      window.dispatchEvent(new StorageEvent("storage", { key: STORAGE_KEY }));
    });

    expect(screen.getByTestId("count")).toHaveTextContent("9");
  });
});
