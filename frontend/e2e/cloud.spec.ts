import {test, expect} from './fixtures'

test('remote access is shown as unavailable in settings', async ({page, scenario}) => {
  await page.goto('/')
  await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button', {name: 'Réglages', exact: true}).click()
  const access = page.getByRole('navigation', {name: 'Catégories des réglages'}).getByRole('button', {name: /Accès à distance/})
  await expect(access).toBeDisabled()
  await expect(access).toContainText('En développement')
  expect(scenario.cloud.linked).toBe(false)
})
