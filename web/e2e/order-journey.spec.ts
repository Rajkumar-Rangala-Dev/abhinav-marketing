import { expect, test } from "@playwright/test";

import {
  ADMIN,
  addAddress,
  addStockedItemToCart,
  newCustomer,
  raiseCartAboveMinimum,
  register,
  signIn,
  signOut,
} from "./helpers";

/**
 * The order lifecycle, end to end, across both roles.
 *
 * This is the test worth having: register, order, then accept and drive the
 * order to delivered as the shop, checking the customer's tracking page keeps
 * up. It covers the money path, the status machine and the two authorisation
 * boundaries in one go.
 *
 * Runs as a single test rather than several, because each step depends on the
 * last and splitting them would mean re-driving the whole journey per assertion.
 */
test("cash-on-delivery order, from registration to delivered", async ({ page }) => {
  test.slow(); // a long journey with two sign-ins

  const customer = newCustomer();

  // --- Customer places the order -------------------------------------------
  await register(page, customer);
  await addStockedItemToCart(page);
  // The cheapest pack is below the shop's minimum order, so raise the quantity
  // until checkout is actually reachable.
  await raiseCartAboveMinimum(page, { signedIn: true });

  await page.goto("/checkout");
  await expect(page.getByRole("heading", { name: /checkout/i })).toBeVisible();

  // A brand new account has no saved address, so the form is already open.
  await addAddress(page, customer);

  // Serviceability is resolved from the pincode; the fee depends on distance.
  await expect(page.getByText(/km away/i).first()).toBeVisible();

  // Cash on delivery is the default, and the only method while online payment
  // is switched off in store settings.
  const cod = page.locator('input[name="payment_method"][value="cod"]');
  await expect(cod).toBeChecked();

  const placeOrder = page.getByRole("button", { name: /place order/i });
  await expect(placeOrder).toBeEnabled();
  await placeOrder.click();

  // Landing on the tracking page means the order was accepted by the API.
  await expect(page).toHaveURL(/\/orders\/AM-\d{4}-\d{6}/, { timeout: 45_000 });
  const orderUrl = page.url();
  const orderNumber = orderUrl.match(/AM-\d{4}-\d{6}/)?.[0];
  expect(orderNumber, "an order number should be in the URL").toBeTruthy();

  await expect(page.getByText("Order placed").first()).toBeVisible();
  await expect(page.getByText(/cash on delivery/i).first()).toBeVisible();

  // --- Shop works the order ------------------------------------------------
  await signOut(page);
  await signIn(page, ADMIN.email, ADMIN.password);

  await page.goto(`/admin/orders/${orderNumber}`);
  await expect(page.getByText(orderNumber!).first()).toBeVisible();

  // Walk the happy path. Each label only appears once the previous step is done,
  // which is itself the assertion that the status machine advanced.
  for (const action of [
    "Accept order",
    "Mark as packed",
    "Send out for delivery",
    "Mark as delivered",
  ]) {
    const button = page.getByRole("button", { name: action });
    await expect(button, `"${action}" should be offered`).toBeVisible({ timeout: 30_000 });
    await button.click();
    // Wait for the server round-trip to re-render before looking for the next one.
    await expect(button).toBeHidden({ timeout: 30_000 });
  }

  await expect(page.getByText(/this order is closed/i)).toBeVisible();

  // --- Customer sees the finished timeline ----------------------------------
  await signOut(page);
  await signIn(page, customer.email, customer.password);
  await page.goto(`/orders/${orderNumber}`);

  await expect(page.getByText("Delivered").first()).toBeVisible();
  for (const stage of ["Order placed", "Accepted by store", "Packed", "Out for delivery"]) {
    await expect(page.getByText(stage).first(), `${stage} should be on the timeline`)
      .toBeVisible();
  }
});

test("a customer cannot reach the admin console", async ({ page }) => {
  const customer = newCustomer();
  await register(page, customer);

  await page.goto("/admin");
  // Redirected away rather than shown a 403 page, so the console's existence
  // is not advertised.
  await expect(page).not.toHaveURL(/\/admin/);
});

test("a signed-out visitor cannot reach the admin console", async ({ page }) => {
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/login/);
});
