import {test as base, expect, type Page} from '@playwright/test'
import type {PoolConfig} from '../src/models/pools'

export function sampleData() {
  const now = new Date().toISOString()
  const miner = (id: string, name: string, power: number, hash: number) => ({
    id, name, online: true, model: 'Antminer S9', driver: 'braiins-bosminer', control_mode: 'manual',
    capabilities: {read_power: true, set_power_target: true, start_stop: true, min_power_watts: 200, max_power_watts: 1300, presets: false, authenticate: false},
    status: {power_watts: power, power_available: true, power_estimated: true, hashrate_ths: hash, hashrate_available: true, temperature: 65, temperature_available: true, target_power: power, performance_mode: 'tuner', can_start: true, fan_percent: 45},
  })
  return {
    installation: {
      houses: [{id: 'home', name: 'Maison principale'}],
      rooms: [{id: 'living', name: 'Séjour', house_id: 'home'}, {id: 'office', name: 'Bureau', house_id: 'home'}, {id: 'bed', name: 'Chambre', house_id: 'home'}],
      assignments: [{id: 'm1', kind: 'miner', room_id: 'living'}, {id: 'm2', kind: 'miner', room_id: 'office'}, {id: 's1', kind: 'sensor', room_id: 'living'}, {id: 's2', kind: 'sensor', room_id: 'office'}, {id: 's3', kind: 'sensor', room_id: 'bed'}],
    },
    cloud: {linked: false, installation_id: '', url: '', connected: false, error: ''},
    miners: [miner('m1', 'S9 · Séjour', 550, 5.8), miner('m2', 'S9 · Bureau', 350, 3.7)],
    sensors: [
      {id: 's1', name: 'Sonde séjour', temperature: 20.1, humidity: 46, battery: 91, linkquality: 165, state: 'online', last_seen: now, manufacturer: 'SONOFF', model: 'SNZB-02D'},
      {id: 's2', name: 'Sonde bureau', temperature: 19.6, humidity: 44, battery: 85, linkquality: 157, state: 'online', last_seen: now, manufacturer: 'SONOFF', model: 'SNZB-02D'},
      {id: 's3', name: 'Sonde chambre', temperature: 18.9, humidity: 48, battery: 88, linkquality: 151, state: 'online', last_seen: now, manufacturer: 'SONOFF', model: 'SNZB-02D'},
    ],
    pools: {common:null,overrides:{},logins:{}} as PoolConfig,
    poolApplications: [] as {id:string;reboot:boolean}[],
    heating: {
      preset_profiles: {} as Record<string,{id:string;watts:number}[]>, preset_hold_seconds:600,recovery_minutes:120,anticipation_minutes:15,
      enabled: true, mode: 'observe', target: 20, band: 0.3, max_temperature: 28, interval_seconds: 180,
      buildings: {home: {kind: 'house', insulation: 'average', location: 'Lyon, France', latitude: 45.75, longitude: 4.85, weather: true}},
      rooms: Object.fromEntries([['living', 28], ['office', 12], ['bed', 14]].map(([id, area]) => [id, {area, height: 2.5, other_heating: 'none', other_watts: 0, other_known: true, inertia: 12}])),
      zones: [
        {id: 'day', name: 'Pièces de vie', house_id: 'home', room_ids: ['living', 'office'], master_id: 's1', enabled: true, target: null as number | null},
        {id: 'night', name: 'Chambre', house_id: 'home', room_ids: ['bed'], master_id: 's3', enabled: false, target: 19 as number | null},
      ],
    },
    coordinator: {mode: 'manual', port: '/dev/serial/by-id/usb-SONOFF_ZBDongle-E_demo', adapter: 'ember', baud_rate: 115200, rtscts: false, transmit_power: 20, disable_led: false, channel: 20},
    masterFailed: false,
  }
}
export type Scenario = ReturnType<typeof sampleData>
export async function mockAPI(page: Page, data: Scenario) {
  // Every API request is fulfilled here. Unknown routes fail rather than reaching real equipment.
  await page.route('**/api/v1/**', async route => {
    const request = route.request(), url = new URL(request.url()), path = url.pathname
    const put = request.method() === 'PUT'
    let body: unknown
    if (path === '/api/v1/auth/status') body = {configured: true, enabled: false, authenticated: false, username: ''}
    else if (path === '/api/v1/sensor-sources') body = {dedicated: {enabled: true, connected: true, state: 'online', sensor_count: data.sensors.length, transport: 'usb', adapter: 'ember', permit_join: false}, sources: []}
    else if (path === '/api/v1/devices/discovery') body = {id: '', running: false, state: 'idle', target: '', total: 0, completed: 0, found: [], error: ''}
    else if (path === '/api/v1/installation') {
      if (put) data.installation = request.postDataJSON()
      body = data.installation
    } else if (path === '/api/v1/cloud' && request.method() === 'GET') body = data.cloud
    else if (path === '/api/v1/cloud/link' && request.method() === 'POST') {
      const input = request.postDataJSON()
      data.cloud = {linked: true, installation_id: 'installation-test', url: input.url, connected: true, error: ''}
      body = data.cloud
    } else if (path === '/api/v1/cloud/link' && request.method() === 'DELETE') {
      data.cloud = {linked: false, installation_id: '', url: '', connected: false, error: ''}
      body = data.cloud
    } else if (path === '/api/v1/devices') body = data.miners
    else if (/^\/api\/v1\/devices\/[^/]+\/presets$/.test(path)) body=[{id:'heat-234w',name:'heat-234w',applicable:true,tuner_enabled:false},{id:'heat-700w',name:'heat-700w',applicable:true,tuner_enabled:false}]
    else if (path === '/api/v1/sensors') body = data.sensors
    else if (path === '/api/v1/sensors/events') {
      await route.fulfill({contentType: 'text/event-stream', body: 'retry: 60000\n\n'}); return
    } else if (path === '/api/v1/zigbee/status') body = {connected: true, state: 'online', sensor_count: data.sensors.length, adapter: 'ember', firmware: 'EmberZNet 7.4.4', permit_join: false}
    else if (path === '/api/v1/zigbee/coordinator') {
      if (put) data.coordinator = request.postDataJSON()
      body = {config: data.coordinator, active: data.coordinator, network_initialized: true, candidates: [{port: data.coordinator.port, name: 'SONOFF ZBDongle-E', adapter: 'ember', baud_rate: 115200, rtscts: false}]}
    } else if (path === '/api/v1/heating') {
      if (put) {data.heating = request.postDataJSON(); body = data.heating}
      else body = {config: data.heating, zones: data.heating.zones.map(zone => {
        const failed = data.masterFailed && zone.id === 'day'
        return {id: zone.id, name: zone.name, master_id: zone.master_id, target: zone.target ?? data.heating.target,
          state: failed ? 'safe' : zone.enabled ? 'observe' : 'off', time: new Date().toISOString(),
          reason: failed ? 'Master absent ou mesure périmée : arrêt demandé' : 'Simulation : aucune commande envoyée',
          temperature: failed ? null : zone.id === 'day' ? 20.1 : 18.9, demand_watts: zone.enabled && !failed ? 820 : 0, power_watts: zone.id === 'day' ? 900 : 0, power_available: true,
          loss_wk: zone.id === 'day' ? 72 : 25.2, capacity_whk: 1200, learning_windows: 0,
          learning_reason: 'Calibration suspendue : puissance estimée, mesure réelle requise', weather: {temperature: 7.2, source: 'Open-Meteo', time: new Date().toISOString()},
          decisions: zone.id === 'day' ? [{id: 'm1', name: 'S9 · Séjour', watts: failed ? 0 : 550, status: failed ? 'stopped' : 'suggested'}, {id: 'm2', name: 'S9 · Bureau', watts: failed ? 0 : 270, status: failed ? 'stopped' : 'suggested'}] : [],
        }
      })}
    } else if (path === '/api/v1/heating/locations') body = [{name: 'Lyon', admin1: 'Auvergne-Rhône-Alpes', country: 'France', latitude: 45.75, longitude: 4.85}]
    else if (path === '/api/v1/pools') {
      if(put)data.pools=request.postDataJSON()
      body=data.pools
    } else if (path === '/api/v1/pools/apply') {
      const input=request.postDataJSON();data.poolApplications.push(input)
      body=data.miners.filter(m=>!input.id||m.id===input.id).map(m=>({id:m.id,name:m.name,status:'unchanged'}))
    } else if (path === '/api/v1/history') {
      const entries = [{id: 's1', kind: 'sensor', name: 'Sonde séjour', time: new Date().toISOString(), data: {temperature: 20.1, humidity: 46, state: 'online'}}]
      body = entries.filter(entry => (!url.searchParams.get('id') || entry.id === url.searchParams.get('id')) && (!url.searchParams.get('kind') || entry.kind === url.searchParams.get('kind')))
    } else {await route.abort(); throw new Error(`Unexpected API request: ${request.method()} ${path}`)}
    await route.fulfill({contentType: 'application/json', body: JSON.stringify(body)})
  })
}
export const test = base.extend<{scenario: Scenario}>({
  scenario: async ({page}, use) => {
    const data = sampleData()
    await mockAPI(page, data)
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    await use(data)
    expect(errors, 'No browser runtime errors').toEqual([])
  },
})
export {expect}
