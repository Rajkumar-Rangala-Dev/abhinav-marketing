import { expect, test } from "@playwright/test";

/**
 * Browsing and the cart, for a visitor who is not signed in.
 *
 * Deliberately no account: this is the path most visitors take before they ever
 * think about registering, and it is the one that has to survive a redesign.
 */
test.describe("storefront", () => {
  test("home page shows the shop and its categories", async ({ page }) => {
    await page.goto("/");

    await expect(page.getByRole("heading", { level: 1 })).toContainText(/mushrooms/i);
    await expect(page.getByRole("link", { name: /start shopping/i })).toBeVisible();
    await expect(page.getByRole("heading", { name: /shop by category/i })).toBeVisible();
  });

  test("products page lists stock and a product page opens", async ({ page }) => {
    await page.goto("/products");

    const tiles = page.locator('a[href^="/products/"]');
    await expect(tiles.first()).toBeVisible();
    expect(await tiles.count()).toBeGreaterThan(0);

    await tiles.first().click();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByText(/choose a pack size/i)).toBeVisible();
  });

  test("a guest can fill a cart and is asked to sign in at checkout", async ({ page }) => {
    await page.goto("/products");
    await page.locator('a[href^="/products/"]').first().click();
    await page.getByRole("button", { name: "Add to cart" }).first().click();

    await page.goto("/cart");
    await expect(page.getByRole("heading", { name: /your cart/i })).toBeVisible();

    // A guest is offered sign-in rather than checkout, because an order needs an
    // account to attach to.
    await expect(page.getByRole("link", { name: /sign in to check out/i })).toBeVisible();

    await page.goto("/checkout");
    await expect(page).toHaveURL(/\/login/);
  });

  test("the policy pages Razorpay requires are all reachable", async ({ page }) => {
    // These block payment-gateway activation when missing, so a broken link here
    // is a launch blocker rather than a cosmetic problem.
    for (const path of [
      "/about",
      "/contact",
      "/terms",
      "/privacy",
      "/refund-policy",
      "/delivery-area",
    ]) {
      const response = await page.goto(path);
      expect(response?.status(), `${path} should return 200`).toBe(200);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    }
  });

  test("search narrows the catalogue", async ({ page }) => {
    await page.goto("/products?q=mushroom");
    const tiles = page.locator('a[href^="/products/"]');
    await expect(tiles.first()).toBeVisible();
  });
});
