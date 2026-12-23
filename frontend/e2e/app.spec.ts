import {test, expect} from './fixtures'

test('room readings link to the equipment history without exposing settings', async ({page, scenario}) => {
  await page.goto('/')
  await expect(page.getByRole('heading', {name: 'Maison principale', exact: true})).toBeVisible()
  await expect(page.locator('main input:not([type=range])')).toHaveCount(0)
  await expect(page.locator('.room').filter({has: page.getByRole('heading', {name: 'Séjour', exact: true})}).locator('.room-temperature')).toContainText('20.1')
  await page.getByRole('button', {name: 'Historique de Sonde séjour', exact: true}).click()
  await expect(page.getByRole('heading', {name: 'Historique', exact: true})).toBeVisible()
  await expect(page.locator('tbody')).toContainText('20.1 °C')
  expect(scenario.installation.houses).toHaveLength(1)
})

test('house creation survives a reload without crypto.randomUUID', async ({page, scenario}) => {
  await page.addInitScript(() => Object.defineProperty(crypto, 'randomUUID', {value: undefined}))
  await page.goto('/')
  await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button', {name: 'Réglages', exact: true}).click()
  await page.getByPlaceholder('Maison principale').fill('Atelier')
  await page.getByRole('button', {name: 'Ajouter la maison', exact: true}).click()
  await page.getByRole('button', {name: 'Enregistrer l’organisation', exact: true}).click()
  await expect(page.getByRole('status')).toContainText('Organisation enregistrée')
  expect(scenario.installation.houses).toHaveLength(2)
  await page.reload()
  await expect(page.getByRole('heading', {name: 'Atelier', exact: true})).toBeVisible()
  await page.getByLabel('Vue').selectOption('home')
  await expect(page.getByRole('heading', {name: 'Atelier', exact: true})).toHaveCount(0)
})

test('zone master, local target and advanced limits are persisted', async ({page, scenario}) => {
  await page.goto('/')
  await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button', {name: 'Réglages', exact: true}).click()
  await page.locator('.tabs').getByRole('button', {name: 'Thermostats', exact: true}).click()
  await page.getByLabel('Capteur master').first().selectOption('s2')
  await page.getByLabel('Consigne locale (°C)').first().fill('21')
  await page.getByText('Limites et temporisation', {exact: true}).click()
  await page.getByLabel('Hystérésis (°C)', {exact: true}).fill('0.4')
  await page.getByText('Limites et temporisation', {exact: true}).click()
  await page.getByRole('button', {name: 'Enregistrer la régulation', exact: true}).first().click()
  await expect(page.getByRole('status')).toContainText('Régulation enregistrée')
  expect(scenario.heating.zones[0].master_id).toBe('s2')
  expect(scenario.heating.zones[0].target).toBe(21)
  expect(scenario.heating.band).toBe(0.4)
  expect(scenario.heating.mode).toBe('observe')
  await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button', {name: 'Thermostats', exact: true}).click()
  await expect(page.getByText('21.0 °C', {exact: true})).toBeVisible()
})

test('a missing reference remains visible while calculation details are collapsed', async ({page, scenario}) => {
  scenario.masterFailed = true
  await page.goto('/')
  await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button', {name: 'Thermostats', exact: true}).click()
  await expect(page.getByRole('status')).toContainText('Master absent ou mesure périmée')
  await expect(page.getByText('Arrêt confirmé').first()).toBeVisible()
  await expect(page.locator('.thermal-zone details[open]')).toHaveCount(0)
  await page.getByText('Mesures et calcul', {exact: true}).first().click()
  await expect(page.getByText('72.0 W/°C', {exact: true})).toBeVisible()
})

test('coordinator channel stays locked and serial settings can be saved', async ({page, scenario}) => {
  await page.goto('/')
  await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button', {name: 'Réglages', exact: true}).click()
  await page.locator('.tabs').getByRole('button', {name: 'Capteurs', exact: true}).click()
  await expect(page.getByLabel('Canal Zigbee')).toBeDisabled()
  await page.getByText('Connexion série', {exact: true}).click()
  await page.getByLabel('Débit série').selectOption('230400')
  await page.getByRole('button', {name: 'Enregistrer et reconnecter', exact: true}).click()
  await expect(page.getByRole('status').first()).toContainText('Réglages enregistrés')
  expect(scenario.coordinator.baud_rate).toBe(230400)
  expect(scenario.coordinator.channel).toBe(20)
})

test('main screens fit the viewport and navigation works by keyboard', async ({page, scenario}) => {
  await page.goto('/')
  await expect(page.getByRole('heading', {name: 'Maison principale', exact: true})).toBeVisible()
  for (const name of ['Thermostats', 'Historique', 'Réglages', 'Maisons']) {
    const link = page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button', {name, exact: true})
    await link.focus()
    await page.keyboard.press('Enter')
    await expect(page.getByRole('heading', {level: 1, name, exact: true})).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
  expect(scenario.miners).toHaveLength(2)
})


test('pool settings support common and per-miner rules with an explicit push', async ({page, scenario}) => {
 await page.goto('/')
 await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button',{name:'Réglages',exact:true}).click()
 await page.locator('.tabs').getByRole('button',{name:'Pools',exact:true}).click()
 await expect(page.getByRole('heading',{name:'Pools de minage',exact:true})).toBeVisible()
 await page.getByLabel('Utiliser une pool commune',{exact:true}).check()
 await page.getByLabel('Pool commune · URL',{exact:true}).fill('stratum+tcp://common.test:3333')
 await page.getByLabel('Pool commune · Worker',{exact:true}).fill('account.shared')
 await page.getByRole('combobox',{name:'Configuration de S9 · Bureau',exact:true}).selectOption('custom')
 await page.getByLabel('S9 · Bureau · URL',{exact:true}).fill('stratum+ssl://custom.test:443')
 await page.getByLabel('S9 · Bureau · Worker',{exact:true}).fill('account.office')
 await page.getByRole('button',{name:'Enregistrer les réglages',exact:true}).click()
 await expect(page.getByRole('status')).toContainText('Réglages enregistrés')
 expect(scenario.poolApplications).toHaveLength(0)
 expect(scenario.pools.common?.user).toBe('account.shared')
 expect(scenario.pools.overrides.m2.pool?.user).toBe('account.office')
 await page.getByRole('button',{name:'Enregistrer et appliquer à tous',exact:true}).click()
 await expect(page.getByRole('list',{name:'Résultats de configuration des pools'})).toContainText('Déjà conforme · aucune modification')
 expect(scenario.poolApplications).toEqual([{id:'',reboot:false}])
})


test('thermostat preset calibration and anti-chatter settings persist',async({page,scenario})=>{
 await page.goto('/')
 await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button',{name:'Réglages',exact:true}).click()
 await page.locator('.tabs').getByRole('button',{name:'Thermostats',exact:true}).click()
 await page.getByRole('button',{name:'Charger les presets de S9 · Séjour',exact:true}).click()
 await page.getByRole('button',{name:'Ajouter un palier pour S9 · Séjour',exact:true}).click()
 await page.getByLabel('Puissance mesurée de S9 · Séjour 1 (W)',{exact:true}).fill('234')
 await page.getByText('Limites et temporisation',{exact:true}).click()
 await page.getByLabel('Temps minimum entre presets (secondes)',{exact:true}).fill('900')
 await page.getByRole('button',{name:'Enregistrer la régulation',exact:true}).first().click()
 await expect(page.getByRole('status')).toContainText('Régulation enregistrée')
 expect(scenario.heating.preset_profiles.m1).toEqual([{id:'heat-234w',watts:234}])
 expect(scenario.heating.preset_hold_seconds).toBe(900)
 expect(scenario.heating.mode).toBe('observe')
 await page.reload()
 await page.getByRole('navigation', {name: 'Navigation principale', exact: true}).getByRole('button',{name:'Réglages',exact:true}).click()
 await page.locator('.tabs').getByRole('button',{name:'Thermostats',exact:true}).click()
 await expect(page.getByLabel('Puissance mesurée de S9 · Séjour 1 (W)',{exact:true})).toHaveValue('234')
})

test('smart plug watts and confirmed ON OFF controls appear in house view',async({page,scenario})=>{
 const plug=Object.assign({},scenario.sensors[0],{id:'plug',name:'Prise séjour',type:'power_sensor',temperature:null,power:287.8,energy:1.2,switchable:true,relay_state:'ON'});
 scenario.sensors.push(plug as typeof scenario.sensors[number]);
 scenario.installation.assignments.push({id:'plug',kind:'sensor',room_id:'living'});
 const commands:string[]=[];
 await page.route('**/api/v1/sensors/plug/switch',async route=>{
  const state=route.request().postDataJSON().state;commands.push(state);plug.relay_state=state;
  await route.fulfill({json:{state}});
 });
 await page.goto('/');
 const room=page.locator('.room').filter({has:page.getByRole('heading',{name:'Séjour',exact:true})});
 await expect(room).toContainText('Prises · 287.8 W');
 await expect(room.getByRole('button',{name:'Historique de Prise séjour',exact:true})).toContainText('287.8 W');
 await expect(page.getByRole('button',{name:'Allumer Prise séjour',exact:true})).toBeDisabled();
 await page.getByRole('button',{name:'Éteindre Prise séjour',exact:true}).click();
 await expect(room).toContainText('Éteinte');
 await page.getByRole('button',{name:'Allumer Prise séjour',exact:true}).click();
 await expect(room).toContainText('Allumée');
 expect(commands).toEqual(['OFF','ON']);
});

test('smart plug history charts saved watts including zero and gaps for stale readings',async({page,scenario})=>{
 const plug=Object.assign({},scenario.sensors[0],{id:'plug',name:'Prise historique',type:'power_sensor',temperature:null,power:288});
 scenario.sensors.push(plug as typeof scenario.sensors[number]);
 await page.route('**/api/v1/history?*',async route=>{
  const now=Date.now();
  const records=[{power:288,state:'online'},{power:0,state:'online'},{power:99,state:'stale'}].map((data,i)=>({time:new Date(now-i*60000).toISOString(),id:'plug',name:plug.name,kind:'sensor',data:{...data,type:'power_sensor',energy:1.5,voltage:230,current:1.2}}));
  await route.fulfill({json:records});
 });
 await page.goto('/');
 await page.getByRole('button',{name:'Historique de Prise historique',exact:true}).click();
 await expect(page.getByLabel('Mesure',{exact:true})).toHaveValue('power_watts');
 await expect(page.locator('tbody')).toContainText('288.0 W');
 await expect(page.locator('tbody')).toContainText('0.0 W');
 await expect(page.getByRole('img',{name:'Évolution de power_watts'})).toBeVisible();
 await expect(page.getByText('Échelle : 0.0 à 288.0 W')).toBeVisible();
 await page.getByLabel('Mesure',{exact:true}).selectOption('energy');
 await expect(page.getByRole('img',{name:'Évolution de energy'})).toBeVisible();
});

test('shared target requires confirmation and preserves the other zone',async({page,scenario})=>{
 await page.goto('/')
 await page.getByRole('button',{name:'Augmenter la consigne de Pièces de vie'}).first().click()
 const dialog=page.getByRole('dialog')
 await expect(dialog).toContainText('Bureau')
 await dialog.getByText('Ajouter une plage horaire').click()
 await expect(dialog.getByLabel('Début')).toBeVisible()
 await dialog.getByText('Annuler').click()
 expect(scenario.heating.zones[0].target).toBeNull()
 await page.getByRole('button',{name:'Augmenter la consigne de Pièces de vie'}).first().click()
 await dialog.getByText('Enregistrer').click()
 await expect(dialog).toHaveCount(0)
 expect(scenario.heating.zones.map(z=>z.target)).toEqual([20.5,19])
})

test('thermostat shortcut and settings search',async({page,scenario})=>{
 await page.goto('/')
 const nav=page.getByRole('navigation',{name:'Navigation principale'})
 await nav.getByRole('button',{name:'Thermostats'}).click()
 await page.locator('.zone-actions').first().getByText('Programmation').click()
 await page.getByRole('dialog').getByText('Annuler').click()
 expect(scenario.heating.zones[0].target).toBeNull()
 await nav.getByRole('button',{name:'Réglages'}).click()
 await page.getByLabel('Trouver un réglage').fill('zigbee')
 await expect(page.locator('.settings-nav button')).toHaveCount(1)
 await page.locator('.settings-nav button').click()
 await expect(page.getByRole('heading',{name:'Réglages / Capteurs'})).toBeVisible()
})

test('stale room reading keeps mining distinct from thermostat commands',async({page,scenario})=>{
 const instant=Date.now()
 await page.clock.setFixedTime(new Date(instant))
 await page.route('**/api/v1/heating',route=>route.fulfill({json:{config:{...scenario.heating,mode:'control'},zones:[{
 id:'day',name:'Pièces de vie',master_id:'s1',state:'waiting_sensor',target:20,temperature:15.7,demand_watts:null,power_watts:550,
 sensor_last_seen:new Date(instant-47*60000).toISOString(),sensor_timeout_seconds:3600,
 decisions:[{id:'m1',name:'S9 · Séjour',status:'waiting',watts:550}],weather:{temperature:null},loss_wk:12
 }]}}))
 await page.goto('/')
 await expect(page.locator('.target-box').first()).toContainText('En attente du capteur')
 await page.locator('.main-nav').getByRole('button',{name:'Thermostats'}).click()
 await expect(page.locator('.zone-status')).toHaveText('En attente du capteur')
 await expect(page.locator('.zone-reading')).toContainText('47 min')
 await expect(page.locator('.zone-reading')).toContainText('demande d’arrêt de sécurité dans 13 min')
 await expect(page.locator('.zone-demand')).toContainText('Calcul suspendu')
 await expect(page.locator('.thermal-summary')).toContainText('Calcul suspendu')
 await expect(page.locator('.miner-live')).toContainText('En minage · 5,8 TH/s')
 await expect(page.locator('.miner-reading')).toContainText('Aucune nouvelle commande')
 await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
})
