import { test, expect } from './fixtures';

test('a routed network starts a background search and displays completed results', async ({ page, scenario }) => {
  const targets: unknown[] = [];
  let active = false;
  await page.route('**/api/v1/devices/discovery', async route => {
    if (route.request().method() === 'POST') {
      targets.push(route.request().postDataJSON());
      active = true;
    }
    await route.fulfill({ contentType: 'application/json', body: JSON.stringify({
      id: active ? 'scan-1' : '', running: false, state: active ? 'completed' : 'idle',
      target: '192.168.1.0/24', total: active ? 254 : 0, completed: active ? 254 : 0,
      found: active ? scenario.miners : [], error: '',
    }) });
  });
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Navigation principale', exact: true })
    .getByRole('button', { name: 'Réglages', exact: true }).click();
  await page.locator('.tabs').getByRole('button', { name: 'Mineurs', exact: true }).click();
  await page.getByText('Rechercher par adresse IP ou réseau', { exact: true }).click();
  await page.getByLabel('Adresse IPv4 ou réseau CIDR', { exact: true }).fill('192.168.1.0/24');
  await page.getByRole('button', { name: 'Rechercher', exact: true }).click();
  await expect(page.getByRole('status')).toContainText('2 mineur(s) détecté(s)');
  await expect(page.getByRole('progressbar')).toHaveAttribute('value', '254');
  expect(targets).toEqual([{ host: '192.168.1.0/24' }]);
});

test('startup search remains visible, updates progressively and cannot be duplicated', async ({ page, scenario }) => {
  let finished = false;
  let posts = 0;
  let polls = 0;
  await page.route('**/api/v1/devices/discovery', async route => {
    if (route.request().method() === 'POST') posts++;
    polls++;
    await route.fulfill({ contentType: 'application/json', body: JSON.stringify({
      id: 'startup-1', running: !finished, state: finished ? 'completed' : 'running',
      target: '192.168.1.0/24', total: 254, completed: finished ? 254 : 70,
      found: finished ? scenario.miners : scenario.miners.slice(0, 1), error: '',
    }) });
  });
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Navigation principale', exact: true })
    .getByRole('button', { name: 'Réglages', exact: true }).click();
  await page.locator('.tabs').getByRole('button', { name: 'Mineurs', exact: true }).click();
  await expect(page.getByRole('progressbar')).toHaveAttribute('value', '70');
  await expect(page.getByRole('button', { name: 'Recherche en cours…', exact: true })).toBeDisabled();
  await expect(page.getByRole('status')).toContainText('1 mineur(s) détecté(s)');
  await expect(page.getByText('Réseau analysé : 192.168.1.0/24')).toBeVisible();
  finished = true;
  await expect(page.getByRole('progressbar')).toHaveAttribute('value', '254');
  await expect(page.getByRole('button', { name: 'Rechercher les mineurs', exact: true })).toBeEnabled();
  await expect(page.getByRole('status')).toContainText('2 mineur(s) détecté(s)');
  expect(posts).toBe(0);
  expect(polls).toBeGreaterThan(1);
  await expect(page.locator('main').getByRole('alert')).toHaveCount(0);
});
