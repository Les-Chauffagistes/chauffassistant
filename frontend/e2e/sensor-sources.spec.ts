import { test, expect } from "./fixtures";

async function openSensors(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Navigation principale", exact: true })
    .getByRole("button", { name: "Réglages", exact: true })
    .click();
  await page
    .getByRole("navigation", { name: "Catégories des réglages" })
    .getByRole("button", { name: "Capteurs", exact: true })
    .click();
}

test("source setup has two modes and each connector shows only its own fields", async ({
  page,
  scenario,
}) => {
  await openSensors(page);
  await page
    .getByRole("button", { name: "Ajouter une source de capteurs" })
    .click();
  const modes = page.getByRole("group", {
    name: "Comment souhaitez-vous connecter vos capteurs ?",
  });
  await expect(modes.getByRole("radio")).toHaveCount(2);
  await modes.getByRole("radio", { name: /^Réseau Zigbee dédié/ }).check();
  await expect(
    page.getByRole("button", { name: "Configurer le dongle dédié" }),
  ).toBeVisible();
  await modes.getByRole("radio", { name: /^Réseau existant/ }).check();
  await expect(page.getByLabel("Adresse du broker")).toBeVisible();
  await page.getByLabel("Méthode de connexion").selectOption("home-assistant");
  await expect(page.getByLabel("Adresse du broker")).toHaveCount(0);
  await expect(
    page.getByLabel("Adresse du serveur ou de la passerelle"),
  ).toBeVisible();
  await expect(page.getByLabel("Token d’accès", { exact: true })).toBeVisible();
  await page.getByLabel("Méthode de connexion").selectOption("deconz");
  await expect(page.getByLabel("Clé API deCONZ")).toBeVisible();
  await page.getByLabel("Méthode de connexion").selectOption("http");
  await expect(page.getByLabel("URL de l’API à lire")).toBeVisible();
  await expect(
    page.getByLabel("Chemin de température", { exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("Topic MQTT", { exact: true })).toHaveCount(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: `../sensor-source-${test.info().project.name}.png`,
    fullPage: true,
  });
});

test("MQTT preview can be saved, discovered and imported into an existing room", async ({
  page,
  scenario,
}) => {
  const id = "a".repeat(32);
  let source: Record<string, unknown> | null = null;
  let selection: unknown;
  const preview = [
    {
      external_id: "salon",
      id: "external-t",
      name: "Sonde externe",
      temperature: 20.5,
      humidity: 42,
      battery: 80,
      last_seen: new Date().toISOString(),
      available: true,
      imported: false,
      duplicate: false,
    },
  ];
  await page.route("**/api/v1/sensor-sources**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    let body: unknown;
    if (path.endsWith("/test")) body = { connected: true, sensors: preview };
    else if (path.endsWith("/discover") || path.endsWith("/candidates"))
      body = preview;
    else if (path.endsWith("/imports")) {
      selection = request.postDataJSON();
      body = { ids: ["external-t"] };
    } else if (request.method() === "POST") {
      const input = request.postDataJSON();
      source = {
        ...input,
        id,
        connected: true,
        sensor_count: 1,
        imports: [],
        password_set: false,
        token_set: false,
      };
      body = source;
    } else
      body = {
        dedicated: {
          enabled: true,
          connected: true,
          state: "online",
          transport: "usb",
          adapter: "ember",
          permit_join: false,
        },
        sources: source ? [source] : [],
      };
    await route.fulfill({ json: body });
  });
  await openSensors(page);
  await page
    .getByRole("button", { name: "Ajouter une source de capteurs" })
    .click();
  await page
    .getByLabel("Nom de la source", { exact: true })
    .fill("MQTT existant");
  await page.getByLabel("Adresse du broker").fill("192.168.1.10");
  await page.getByLabel("Topic MQTT", { exact: true }).fill("home/salon");
  await page
    .getByRole("button", { name: "Tester la connexion", exact: true })
    .click();
  await expect(page.getByText(/Connexion réussie/)).toBeVisible();
  await expect(page.getByText(/Sonde externe : 20,5/)).toBeVisible();
  await page
    .getByRole("button", { name: "Enregistrer la source", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "MQTT existant" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Tester et découvrir" }).click();
  await page.getByRole("checkbox", { name: /^Sonde externe/ }).check();
  await page
    .getByLabel("Associer la sélection à une pièce")
    .selectOption("living");
  await page
    .getByRole("button", { name: "Enregistrer les capteurs sélectionnés" })
    .click();
  await expect(page.getByText(/Sélection importée/)).toBeVisible();
  expect(selection).toEqual({ ids: ["salon"], room_id: "living" });
  expect(source?.["connector"]).toBe("mqtt");
  expect(scenario.coordinator.channel).toBe(20);
});
