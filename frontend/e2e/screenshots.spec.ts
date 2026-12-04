import {mkdir} from 'node:fs/promises'
import path from 'node:path'
import {test, expect} from './fixtures'

test('README screenshots use only the isolated demonstration scenario', async ({page, scenario}, testInfo) => {
  test.skip(process.env.UPDATE_README_SCREENSHOTS !== '1' || testInfo.project.name !== 'desktop', 'Explicit documentation update only')
  const directory = path.resolve(process.cwd(), '../docs/images')
  await mkdir(directory, {recursive: true})
  await page.goto('/')
  await expect(page.getByRole('heading', {name: 'Maison principale', exact: true})).toBeVisible()
  await expect(page.getByRole('button', {name: 'Historique de Sonde séjour', exact: true})).toBeVisible()
  await page.screenshot({path: path.join(directory, 'maisons.png'), fullPage: true})
  await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button', {name: 'Thermostats', exact: true}).click()
  await expect(page.getByRole('heading', {name: 'Pièces de vie', exact: true})).toBeVisible()
  await page.screenshot({path: path.join(directory, 'thermostats.png'), fullPage: true})
  expect(scenario.heating.mode).toBe('observe')
})
