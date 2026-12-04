import { test, expect } from "./fixtures";
test("updates require local confirmation and cloud carries its development label", async ({
  page,
  scenario,
}) => {
  const actions: string[] = [];
  await page.route("**/api/v1/updates**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    actions.push(path);
    await route.fulfill({
      json: {
        current_version: "0.2.0",
        enabled: true,
        managed: true,
        can_install: false,
        available: true,
        platform: "linux-x64",
        channel: "stable",
        release: { version: "0.2.1", published_at: "2026-11-17T10:00:00Z" },
        pending_install: false,
        result: null,
      },
    });
  });
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Navigation principale", exact: true })
    .getByRole("button", { name: "Réglages", exact: true })
    .click();
  const nav = page.getByRole("navigation", { name: "Catégories des réglages" });
  await nav.getByRole("button", { name: "Mises à jour", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Mises à jour du serveur" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Rechercher une mise à jour" })
    .click();
  await expect(
    page.getByRole("button", { name: "Installer et redémarrer" }),
  ).toBeDisabled();
  await expect(
    page.getByText("Pour installer, ouvrez", { exact: false }),
  ).toBeVisible();
  expect(actions).not.toContain("/api/v1/updates/install");
  await expect(nav.getByRole("button", { name: /Accès à distance/ })).toBeDisabled();
  await expect(
    page.getByText("En développement", { exact: true }),
  ).toBeVisible();
  expect(scenario.cloud.linked).toBe(false);
});

test("local installation requires confirmation and locks once accepted", async ({
  page,
  scenario,
}) => {
  const requests: string[] = [];
  await page.route("**/api/v1/updates**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/download") || path.endsWith("/install")) requests.push(path);
    await route.fulfill({
      json: {
        current_version: "0.2.0",
        enabled: true,
        managed: true,
        can_install: true,
        available: true,
        platform: "windows-x64",
        channel: "stable",
        release: { version: "0.2.1", published_at: "2026-11-17T10:00:00Z" },
        pending_install: false,
        result: null,
      },
    });
  });
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Navigation principale", exact: true })
    .getByRole("button", { name: "Réglages", exact: true })
    .click();
  await page
    .getByRole("navigation", { name: "Catégories des réglages" })
    .getByRole("button", { name: "Mises à jour", exact: true })
    .click();
  const install = page.getByRole("button", { name: "Installer et redémarrer" });
  await expect(install).toBeDisabled();
  await page.getByRole("button", { name: "Rechercher une mise à jour" }).click();
  page.once("dialog", (dialog) => dialog.dismiss());
  await install.click();
  expect(requests).toEqual([]);
  page.once("dialog", (dialog) => dialog.accept());
  await install.click();
  await expect(page.getByRole("status").filter({ hasText: "Installation demandée" })).toBeVisible();
  await expect(install).toBeDisabled();
  expect(requests).toEqual(["/api/v1/updates/download", "/api/v1/updates/install"]);
  expect(scenario.cloud.linked).toBe(false);
});
