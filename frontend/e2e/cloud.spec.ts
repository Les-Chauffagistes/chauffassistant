import {test, expect} from './fixtures'

test('cloud association persists and can be disabled from settings', async ({page, scenario}) => {
  const openSettings = async () => {
    await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button', {name: 'Réglages', exact: true}).click()
    await page.getByRole('navigation', {name: 'Catégories des réglages'}).getByRole('button', {name: 'Accès cloud'}).click()
  }
  await page.goto('/')
  await openSettings()
  const panel = page.locator('section').filter({has: page.getByRole('heading', {name: 'Accès cloud', exact: true})})
  await expect(panel.getByLabel('Adresse du cloud')).toHaveValue('')
  await panel.getByLabel('Adresse du cloud').fill('https://relay.example.test')
  await panel.getByLabel('Nom de l’installation').fill('Maison test')
  await panel.getByLabel('Code d’association').fill('a'.repeat(64))
  await panel.getByRole('button', {name: 'Associer cette installation', exact: true}).click()
  await expect(panel.getByRole('heading', {name: 'Reliée au cloud', exact: true})).toBeVisible()
  expect(scenario.cloud.linked).toBe(true)

  await page.reload()
  await openSettings()
  await expect(panel.getByRole('heading', {name: 'Reliée au cloud', exact: true})).toBeVisible()
  page.once('dialog', dialog => dialog.accept())
  await panel.getByRole('button', {name: 'Désactiver l’accès cloud de cette installation', exact: true}).click()
  await expect(panel.getByLabel('Code d’association')).toBeVisible()
  expect(scenario.cloud.linked).toBe(false)
})
