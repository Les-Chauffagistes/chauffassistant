import { test, expect } from "./fixtures";

test("keyboard users can skip navigation and identify the current settings category", async ({
  page,
  scenario,
}) => {
  await page.goto("/");
  await page.getByRole("heading", { name: "Maisons", exact: true }).waitFor();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Aller au contenu principal" });
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  await page
    .getByRole("navigation", { name: "Navigation principale", exact: true })
    .getByRole("button", { name: "Réglages", exact: true })
    .click();
  const categories = page.getByRole("navigation", {
    name: "Catégories des réglages",
  });
  await categories.getByRole("button", { name: "Accès local" }).focus();
  await page.keyboard.press("Enter");
  await expect(
    categories.getByRole("button", { name: "Accès local" }),
  ).toHaveAttribute("aria-current", "true");
  await expect(
    page.getByRole("heading", { name: "Accès local", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: `../artifacts/ui-proposal/settings-cloud-${test.info().project.name}.png`,
    fullPage: true,
  });
});
