import { expect, type Page } from "@playwright/test";

/** Seeded admin. Override when the handover password has been changed. */
export const ADMIN = {
  email: process.env.E2E_ADMIN_EMAIL ?? "admin@abhinavmarketing.in",
  password: process.env.E2E_ADMIN_PASSWORD ?? "Admin@12345",
};

/**
 * A fresh customer per run.
 *
 * Unique so repeated runs never collide on the email unique constraint, and so a
 * failed run leaves evidence rather than poisoning the next one.
 */
export function newCustomer() {
  const stamp = Date.now().toString(36);
  return {
    name: "E2E Shopper",
    email: `e2e+${stamp}@example.com`,
    phone: "+919876500000",
    password: "E2ePass@123",
  };
}

/** A serviceable Visakhapatnam address, ~4 km from the seeded store location. */
export const ADDRESS = {
  line1: "Flat 12, Sea Breeze Apartments",
  line2: "Beach Road",
  area: "MVP Colony",
  city: "Visakhapatnam",
  pincode: "530017",
};

export async function register(page: Page, customer: ReturnType<typeof newCustomer>) {
  await page.goto("/register");
  await page.getByLabel("Full name").fill(customer.name);
  await page.getByLabel("Email").fill(customer.email);
  await page.getByLabel("Mobile number").fill(customer.phone);
  await page.getByLabel("Password").fill(customer.password);
  await page.getByRole("button", { name: "Create account" }).click();
  // Registration signs you straight in and returns to the shop.
  await expect(page).not.toHaveURL(/\/register/, { timeout: 30_000 });
}

/** Fill and save the checkout address form, shown when a customer has none. */
export async function addAddress(page: Page, customer: ReturnType<typeof newCustomer>) {
  await page.getByLabel("Who is receiving it").fill(customer.name);
  await page.getByLabel("Mobile number").fill(customer.phone);
  await page.getByLabel("Flat, house number, building").fill(ADDRESS.line1);
  await page.getByLabel("Street or colony").fill(ADDRESS.line2);
  await page.getByLabel("Area").fill(ADDRESS.area);
  await page.getByLabel("City").fill(ADDRESS.city);
  // Pincode drives serviceability. 530017 resolves via the offline Visakhapatnam
  // table even with no Maps key configured, so this works in CI.
  await page.getByLabel("Pincode").fill(ADDRESS.pincode);
  await page.getByRole("button", { name: "Save address" }).click();
}

export async function signIn(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}

export async function signOut(page: Page) {
  await page.goto("/");

  // Targeted by its ARIA role relationship rather than by position in the
  // header: the cart button also lives there, and "the last button" picked that
  // one instead.
  const trigger = page.locator('header button[aria-haspopup="menu"]');
  await expect(trigger, "the account menu trigger should be present").toBeVisible({
    timeout: 30_000,
  });
  await trigger.click();

  const signOutButton = page.getByRole("menuitem", { name: /sign out/i });
  await expect(signOutButton).toBeVisible({ timeout: 15_000 });
  await signOutButton.click();

  // The logout action clears the session and redirects to the home page. Just
  // wait for the account menu to disappear: navigating here ourselves would
  // abort the in-flight server action and leave the session intact.
  await expect(
    trigger,
    "the account menu should be gone once signed out",
  ).toHaveCount(0, { timeout: 30_000 });
}

/**
 * Put the first in-stock product in the cart.
 *
 * Only adds one unit; use `raiseCartAboveMinimum` afterwards to clear the
 * minimum order value.
 */
export async function addStockedItemToCart(page: Page) {
  await page.goto("/products");
  const firstProduct = page.locator('a[href^="/products/"]').first();
  await expect(firstProduct).toBeVisible();
  await firstProduct.click();

  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText(/choose a pack size/i)).toBeVisible();

  await page.getByRole("button", { name: "Add to cart" }).first().click();
}

/**
 * Raise quantities on the cart page until checkout is no longer blocked.
 *
 * Driven by the page's own state rather than arithmetic on prices: the shop has
 * a minimum order value, and the cheapest pack is well under it, so a single
 * unit always falls short. Reading whether the control is still blocked keeps
 * this working whatever the catalogue or the minimum happens to be.
 */
export async function raiseCartAboveMinimum(page: Page, { signedIn }: { signedIn: boolean }) {
  await page.goto("/cart");
  await expect(page.getByRole("heading", { name: /your cart/i })).toBeVisible();

  // A guest gets a link to sign in; a signed-in customer gets the real button.
  const proceed = signedIn
    ? page.getByRole("button", { name: /proceed to checkout/i })
    : page.getByRole("link", { name: /sign in to check out/i });
  await expect(proceed).toBeVisible();

  const increase = page.getByRole("button", { name: /increase quantity/i }).first();
  await expect(increase, "the cart line should have a quantity stepper").toBeVisible();

  const minimumWarning = page.getByText(/minimum order/i).first();

  // Hard cap so a genuine failure surfaces as the assertion below rather than an
  // endless loop.
  for (let i = 0; i < 25; i += 1) {
    if (!(await minimumWarning.isVisible().catch(() => false))) return;

    // The stepper is disabled while the cart re-prices on the server. Wait that
    // out rather than treating it as "no more stock", which would stop the loop
    // after a single click.
    try {
      await expect(increase).toBeEnabled({ timeout: 10_000 });
    } catch {
      break; // genuinely at the stock or per-order ceiling
    }

    await increase.click();
    // Clicking disables the stepper; waiting for it to come back means the
    // server round-trip finished and the totals on screen are current.
    await expect(increase).toBeDisabled({ timeout: 5_000 }).catch(() => undefined);
    await expect(increase).toBeEnabled({ timeout: 15_000 }).catch(() => undefined);
  }

  await expect(
    minimumWarning,
    "cart should have cleared the minimum order value",
  ).toBeHidden();
}
