import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { test, expect } from "./fixtures";

test("generate documentation screenshots with demonstration data only", async ({
  page,
  scenario,
}, info) => {
  test.skip(
    process.env.UPDATE_GUIDE_SCREENSHOTS !== "1" ||
      info.project.name !== "desktop",
    "Explicit guide capture generation only",
  );
  await page.setViewportSize({ width: 1360, height: 1040 });
  await page.route("**/api/v1/history?*", async (route) => {
    const now = Date.now();
    await route.fulfill({
      json: Array.from({ length: 90 }, (_, i) => ({
        id: "s1",
        kind: "sensor",
        name: "Sonde séjour",
        time: new Date(now - i * 60000).toISOString(),
        data: {
          temperature: Number(
            (19.2 + Math.sin(i / 16) * 0.6 + i * 0.008).toFixed(2),
          ),
          humidity: 46,
          state: "online",
        },
      })),
    });
  });
  const directory = path.resolve("public/documentation");
  await mkdir(directory, { recursive: true });
  const captures: Record<string, unknown> = {};
  const navigation = page.getByRole("navigation", {
    name: "Navigation principale",
    exact: true,
  });
  const settings = async (name: string) => {
    await navigation
      .getByRole("button", { name: "Réglages", exact: true })
      .click();
    await page
      .getByRole("navigation", { name: "Catégories des réglages" })
      .getByRole("button", { name, exact: true })
      .click();
  };
  async function capture(
    id: string,
    locators: ReturnType<typeof page.locator>[],
  ) {
    const markers = [];
    for (const locator of locators) {
      await expect(locator.first()).toBeVisible();
      const box = await locator.first().boundingBox();
      if (box)
        markers.push({
          x: Math.max(90, box.x + box.width * 0.5),
          y: Math.max(
            70,
            box.y +
              Math.min(box.height / 2, 30) +
              (await page.evaluate(() => window.scrollY)),
          ),
        });
    }
    await page.screenshot({
      path: path.join(directory, `${id}.png`),
      animations: "disabled",
      fullPage: true,
    });
    captures[id] = {
      width: 1360,
      height: await page.evaluate(() => document.documentElement.scrollHeight),
      markers,
    };
  }
  await page.goto("/");
  await page.addStyleTag({
    content:
      ".layout > aside { position: static !important; } .skip-link { display: none !important; }",
  });
  await expect(
    page.getByRole("heading", { name: "Maison principale", exact: true }),
  ).toBeVisible();
  await capture("overview", [
    page.locator(".stats"),
    page.locator(".room-temperature"),
    page.getByRole("button", {
      name: "Historique de Sonde séjour",
      exact: true,
    }),
  ]);
  await settings("Maisons et pièces");
  await capture("organization", [
    page.getByPlaceholder("Maison principale"),
    page.getByRole("heading", { name: "Ajouter une pièce" }),
    page.getByRole("button", {
      name: "Enregistrer l’organisation",
      exact: true,
    }),
  ]);
  await navigation
    .getByRole("button", { name: "Thermostats", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Pièces de vie", exact: true }),
  ).toBeVisible();
  await capture("thermostats", [
    page.locator(".thermostat-strip"),
    page.locator(".thermal-zone"),
    page.getByText("Mesures et calcul", { exact: true }),
  ]);
  await settings("Thermostats");
  await page
    .getByRole("button", { name: "Ajouter une plage horaire", exact: true })
    .first()
    .click();
  await page.locator(".schedule-row input[type=number]").first().fill("18");
  await capture("schedule", [
    page.locator(".settings-content .check").first(),
    page.locator(".schedule-row"),
    page
      .getByRole("button", { name: "Enregistrer la régulation", exact: true })
      .first(),
  ]);
  await settings("Mineurs");
  await page.evaluate(() => window.scrollTo(0, 0));
  await capture("miners", [
    page.getByRole("heading", { name: "Mineurs", exact: true }),
    page.getByRole("heading", { name: "S9 · Séjour", exact: true }),
    page
      .locator(".miner")
      .first()
      .or(page.locator(".settings-content article").first())
      .first(),
  ]);
  await settings("Pools");
  await capture("pools", [
    page.getByRole("heading", { name: "Pools de minage", exact: true }),
    page.locator(".settings-content fieldset").first(),
    page.getByRole("button", { name: "Enregistrer les réglages", exact: true }),
  ]);
  await settings("Capteurs");
  await expect(page.getByLabel("Canal Zigbee")).toBeVisible();
  await capture("sensors", [
    page.getByRole("heading", { name: "Coordinateur Zigbee", exact: true }),
    page.getByRole("button", { name: "Autoriser l’appairage", exact: true }),
    page.getByRole("heading", {
      name: "Capteurs de l’installation",
      exact: true,
    }),
  ]);
  await navigation
    .getByRole("button", { name: "Maisons", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Historique de Sonde séjour", exact: true })
    .click();
  await expect(page.locator(".history-chart")).toBeVisible();
  await page.getByLabel("Explorer les points de la courbe").focus();
  await page.keyboard.press("End");
  await capture("history", [
    page.locator(".history-filters"),
    page.locator(".chart-viewport"),
    page.getByRole("button", { name: "Exporter en CSV", exact: true }),
  ]);
  await settings("Capteurs");
  await page
    .getByRole("button", { name: "Ajouter une source de capteurs" })
    .click();
  await page.getByRole("radio", { name: /^Réseau existant/ }).check();
  await page.getByLabel("Méthode de connexion").selectOption("zigbee2mqtt");
  await capture("external", [
    page.getByLabel("Méthode de connexion"),
    page.getByLabel("Adresse du broker"),
    page.getByRole("button", { name: "Tester la connexion" }),
  ]);
  await settings("Accès local");
  await capture("account", [
    page.getByLabel("Identifiant", { exact: true }),
    page.getByLabel("Mot de passe", { exact: true }),
    page.getByRole("button", { name: "Activer le compte administrateur" }),
  ]);
  await page.route("**/api/v1/updates", (route) =>
    route.fulfill({
      json: {
        current_version: "0.3.0",
        channel: "stable",
        managed: true,
        enabled: true,
        can_install: true,
        available: false,
      },
    }),
  );
  await settings("Mises à jour");
  await capture("updates", [
    page.getByText("Version installée", { exact: true }),
    page.getByRole("button", { name: "Rechercher une mise à jour" }),
    page.getByRole("button", { name: "Installer et redémarrer" }),
  ]);
  await writeFile(
    "src/lib/documentation-captures.json",
    JSON.stringify(captures, null, 2) + "\n",
  );
});
