import { readFileSync } from "node:fs";
const applicationVersion = JSON.parse(
  readFileSync(new URL("../package.json", import.meta.url), "utf8"),
).version;
import { test, expect } from "./fixtures";

test("history axes and pointer, touch and keyboard point readings show real values", async ({
  page,
  scenario,
  isMobile,
}) => {
  const now = Date.now();
  await page.route("**/api/v1/history?*", (route) =>
    route.fulfill({
      json: [
        {
          time: new Date(now).toISOString(),
          id: "s1",
          kind: "sensor",
          name: "Sonde séjour",
          data: { temperature: 21.5, state: "online" },
        },
        {
          time: new Date(now - 60000).toISOString(),
          id: "s1",
          kind: "sensor",
          name: "Sonde séjour",
          data: { temperature: 0, state: "online" },
        },
        {
          time: new Date(now - 120000).toISOString(),
          id: "s1",
          kind: "sensor",
          name: "Sonde séjour",
          data: { temperature: 99, state: "stale" },
        },
        {
          time: new Date(now - 180000).toISOString(),
          id: "s1",
          kind: "sensor",
          name: "Sonde séjour",
          data: { temperature: -2, state: "online" },
        },
      ],
    }),
  );
  await page.goto("/");
  await page
    .getByRole("button", { name: "Historique de Sonde séjour", exact: true })
    .click();
  const chart = page.getByRole("img", { name: "Évolution de temperature" });
  await expect(chart).toContainText("Température (°C)");
  await expect(chart).toContainText("Date et heure (heure locale)");
  await expect(page.locator(".chart-caption")).toContainText("3 points");
  const slider = page.getByLabel("Explorer les points de la courbe");
  await slider.focus();
  await page.keyboard.press("Home");
  await expect(page.locator(".chart-readout")).toContainText("-2 °C");
  await page.keyboard.press("ArrowRight");
  await expect(page.locator(".chart-readout")).toContainText("0 °C");
  await page.keyboard.press("End");
  await expect(page.locator(".chart-readout")).toContainText("21,5 °C");
  await expect(slider).toHaveAttribute("aria-valuetext", /21,5 °C/);
  const lastPoint = chart.locator("circle").nth(2);
  await lastPoint.scrollIntoViewIfNeeded();
  if (isMobile) await lastPoint.tap();
  else await lastPoint.hover();
  await expect(page.locator(".chart-readout")).toContainText("21,5 °C");
  await expect(chart.locator('path[stroke="var(--accent)"]')).toHaveAttribute(
    "d",
    /^M[^M]+M/,
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("documentation chapters have real screenshots and the application shows its version", async ({
  page,
  scenario,
}) => {
  await page.goto("/");
  const logo = page
    .locator(".brand")
    .getByRole("img", { name: "ChauffAssistant" });
  await expect(logo).toBeVisible();
  await expect
    .poll(() => logo.evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBeGreaterThan(0);
  await expect(page.locator(".brand small")).toHaveText("by Les Chauffagistes");
  await expect(page.locator("footer")).toContainText(
    `Version ${applicationVersion}`,
  );
  await page
    .getByRole("navigation", { name: "Navigation principale", exact: true })
    .getByRole("button", { name: "Documentation", exact: true })
    .click();
  const chapters = page
    .getByRole("navigation", { name: "Chapitres de documentation" })
    .getByRole("button");
  await expect(chapters).toHaveCount(11);
  for (let i = 0; i < 11; i++) {
    await chapters.nth(i).click();
    const image = page.locator(".guide-figure img");
    await expect(image).toBeVisible();
    await expect(image).toHaveJSProperty("complete", true);
    expect(
      await image.evaluate((img: HTMLImageElement) => img.naturalWidth),
    ).toBeGreaterThan(0);
    await expect(page.locator(".guide-steps li")).toHaveCount(3);
    await expect(page.locator(".annotated-capture svg > g")).toHaveCount(3);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  }
  await page.screenshot({
    path: `../artifacts/ui-proposal/documentation-${test.info().project.name}.png`,
    fullPage: true,
  });
});

test("guide search and annotated zoom work on small screens", async ({
  page,
  scenario,
}) => {
  await page.goto("/");
  await page
    .locator(".main-nav")
    .getByRole("button", { name: "Documentation" })
    .click();
  await page.getByLabel("Rechercher dans le guide").fill("mesure perimee");
  await page
    .getByRole("button", { name: "Comprendre les thermostats" })
    .click();
  await expect(page.locator(".guide-article")).toContainText("Master absent");
  await page.getByRole("button", { name: "Agrandir la capture" }).click();
  await expect(page.locator(".enlarged svg > g")).toHaveCount(3);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.getByText("Retour au sommaire").click();
  await expect(page.locator(".guide-nav button")).toHaveCount(11);
});
