import { expect, test } from "./fixtures";

test("navigation and settings fit a narrow smartphone", async ({ page, scenario }) => {
  test.skip(test.info().project.name !== "mobile", "Smartphone layout");
  await page.setViewportSize({ width: 320, height: 700 });
  await page.route("**/api/v1/updates", (route) => route.fulfill({ json: { current_version: "0.2.10", enabled: false } }));
  await page.goto("/");
  const navigation = page.getByRole("navigation", { name: "Navigation principale" });
  await expect(navigation).toHaveCSS("position", "fixed");

  for (const name of ["Maisons", "Thermostats", "Historique", "Documentation", "Réglages"]) {
    await navigation.getByRole("button", { name, exact: true }).click();
    await expect(page.getByRole("heading", { name, exact: true, level: 1 })).toBeVisible();
    await expect(navigation).toBeInViewport();
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
  }

  const categories = page.getByRole("navigation", { name: "Catégories des réglages" });
  for (const name of ["Mineurs", "Capteurs", "Thermostats", "Pools", "Mises à jour", "Accès local"]) {
    await categories.getByRole("button", { name, exact: true }).click();
    await expect(page.getByRole("heading", { name: "Réglages / " + name })).toBeFocused();
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
    await page.getByRole("button", { name: "Catégories des réglages" }).click();
    await expect(categories).toBeFocused();
  }
});
