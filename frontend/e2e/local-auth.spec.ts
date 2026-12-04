import { test, expect } from "./fixtures";

test("first start can choose public access, then create an account in settings", async ({
  page,
  scenario,
}) => {
  let status = {
    configured: false,
    enabled: false,
    authenticated: false,
    username: "",
  };
  await page.route("**/api/v1/auth/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/setup")) {
      expect(route.request().postDataJSON().enabled).toBe(false);
      status = { ...status, configured: true };
    } else if (path.endsWith("/account")) {
      expect(route.request().postDataJSON().password).toBe(
        "a long admin password",
      );
      status = {
        configured: true,
        enabled: true,
        authenticated: true,
        username: "admin",
      };
    }
    await route.fulfill({ json: status });
  });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Bienvenue dans ChauffAssistant" }),
  ).toBeVisible();
  await page.getByLabel("Continuer sans compte", { exact: true }).check();
  await page
    .getByRole("button", { name: "Continuer sans compte", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Maisons", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("navigation", { name: "Navigation principale", exact: true })
    .getByRole("button", { name: "Réglages", exact: true })
    .click();
  await page
    .getByRole("navigation", { name: "Catégories des réglages" })
    .getByRole("button", { name: "Accès local", exact: true })
    .click();
  await page
    .getByLabel("Mot de passe", { exact: true })
    .fill("a long admin password");
  await page
    .getByLabel("Confirmer le mot de passe", { exact: true })
    .fill("a long admin password");
  await page
    .getByRole("button", { name: "Activer le compte administrateur" })
    .click();
  await expect(
    page.getByRole("button", { name: "Se déconnecter (admin)" }),
  ).toBeVisible();
  await expect(page.getByLabel("Mot de passe actuel")).toBeVisible();
});

test("protected installation hides equipment until login and after logout", async ({
  page,
  scenario,
}) => {
  let authenticated = false;
  let devicesRequests = 0;
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/v1/devices")
      devicesRequests++;
  });
  await page.route("**/api/v1/auth/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/login")) {
      if (route.request().postDataJSON().password !== "correct password") {
        await route.fulfill({
          status: 401,
          json: { error: "Identifiant ou mot de passe incorrect" },
        });
        return;
      }
      authenticated = true;
    }
    if (path.endsWith("/logout")) authenticated = false;
    await route.fulfill({
      json: {
        configured: true,
        enabled: true,
        authenticated,
        username: authenticated ? "admin" : "",
      },
    });
  });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Se connecter", exact: true }),
  ).toBeVisible();
  expect(devicesRequests).toBe(0);
  await page.getByLabel("Mot de passe", { exact: true }).fill("incorrect");
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.locator(".auth-card").getByRole("alert")).toContainText(
    "Identifiant ou mot de passe incorrect",
  );
  await page
    .getByLabel("Mot de passe", { exact: true })
    .fill("correct password");
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Maison principale", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Se déconnecter (admin)" }).click();
  await expect(
    page.getByRole("heading", { name: "Se connecter", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Maison principale", exact: true }),
  ).toHaveCount(0);
});
