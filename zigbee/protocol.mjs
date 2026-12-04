import {randomBytes, randomInt} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
export function networkConfig(directory,channel=20){
 if(!Number.isInteger(channel)||channel<11||channel>26)throw new Error('Canal Zigbee invalide (11–26).');
 fs.mkdirSync(directory,{recursive:true,mode:0o700});const file=path.join(directory,'network.json');
 if(fs.existsSync(file))return JSON.parse(fs.readFileSync(file,'utf8'));
 const config={panID:randomInt(1,65534),extendedPanID:[...randomBytes(8)],channelList:[channel],networkKey:[...randomBytes(16)],networkKeyDistribute:false};
 fs.writeFileSync(file,JSON.stringify(config),{mode:0o600,flag:'wx'});return config;
}
export function matchConverter(converter,message){return converter.cluster===message.cluster&&(Array.isArray(converter.type)?converter.type.includes(message.type):converter.type===message.type)}
export function sensorPayload(payload,linkquality,now=new Date()){
 const out={};for(const key of ['temperature','humidity','battery','power','energy','voltage','current']){if(typeof payload[key]==='number'&&Number.isFinite(payload[key]))out[key]=payload[key]}
 if(payload.state==='ON'||payload.state==='OFF')out.state=payload.state;
 if(typeof linkquality==='number'&&Number.isFinite(linkquality))out.linkquality=linkquality;
 if(Object.hasOwn(out,'temperature')||Object.hasOwn(out,'power')||Object.hasOwn(out,'energy'))out.last_seen=now.toISOString();return out;
}
export function checkCommand(command){if(command.command==='remove'){if(!/^0x[0-9a-f]{16}$/i.test(command.ieee))throw new Error('Adresse Zigbee invalide.');return}
if(command.command==='switch'){if(!/^0x[0-9a-f]{16}$/i.test(command.ieee)||!['ON','OFF'].includes(command.state))throw new Error('Commande de prise invalide.');return}
if(command.command==='permit_join'){if(!Number.isInteger(command.seconds)||command.seconds<0||command.seconds>254)throw new Error('Appairage limité à 0–254 secondes.');return}
 if(command.command==='rename'){if(!/^0x[0-9a-f]{16}$/i.test(command.ieee)||typeof command.name!=='string'||!command.name.trim()||command.name.length>80||/[\x00-\x1f/\\+#]/.test(command.name))throw new Error('Nom ou adresse du capteur invalide.');return}
 throw new Error('Commande Zigbee non autorisée.');}
// A closed pairing window must never evict an already paired device on rejoin.
export function acceptDevice(ieee,joiningOpen,known){return joiningOpen||known.has(ieee)}
export function restoredSensorPayload(saved,device){
 if(saved){const out=sensorPayload(saved,saved.linkquality);delete out.last_seen;if(typeof saved.last_seen==='string')out.last_seen=saved.last_seen;return out}
 // Herdsman's attribute cache has no per-temperature timestamp: restore as stale.
 const out={};for(const endpoint of device.endpoints || []){
  const temp=endpoint.clusters?.msTemperatureMeasurement?.attributes?.measuredValue;
  const humidity=endpoint.clusters?.msRelativeHumidity?.attributes?.measuredValue;
  const battery=endpoint.clusters?.genPowerCfg?.attributes?.batteryPercentageRemaining;
  if(typeof temp==='number'&&Number.isFinite(temp)&&temp!==-32768)out.temperature=temp/100;
  if(typeof humidity==='number'&&humidity>=0&&humidity<=10000)out.humidity=humidity/100;
  if(typeof battery==='number'&&battery>=0&&battery<=200)out.battery=battery/2;
 }return out;
}

// A successful write or herdsman's local cache is not proof that the sensor
// retained the settings. Read them back over Zigbee before marking configured.
export async function configureSonoffReporting(endpoint){
 for(const [cluster,change] of [['msTemperatureMeasurement',20],['msRelativeHumidity',100]]){
  await endpoint.configureReporting(cluster,[{attribute:'measuredValue',minimumReportInterval:10,maximumReportInterval:300,reportableChange:change}]);
  const records=await endpoint.readReportingConfig(cluster,[{attribute:'measuredValue'}]);
  const report=records.find(r=>r.attrId===0&&r.direction===0);
  if(!report||report.status!==0)throw new Error(`${cluster} : lecture du reporting refusée`);
  if(report.minRepIntval!==10||report.maxRepIntval!==300||report.repChange!==change){
   throw new Error(`${cluster} : réglage relu min=${report.minRepIntval}, max=${report.maxRepIntval}, seuil=${report.repChange}`);
  }
 }
}

// Custom clusters must be registered before the first incoming report is decoded.
export async function initializeDefinition(mapped,device){
 if(mapped?.onEvent)await mapped.onEvent({type:'start',data:{device,options:{}}});
 return mapped;
}

export async function switchPlug(device,state){
 if(!['ON','OFF'].includes(state))throw new Error('État de prise invalide.');
 if(device.modelID!=='S60ZBTPF')throw new Error('Commande non prise en charge par cet appareil.');
 const endpoint=device.getEndpoint(1);
 await endpoint.command('genOnOff',state==='ON'?'on':'off',{},{});
 const actual=await endpoint.read('genOnOff',['onOff']);
 if(actual.onOff!==(state==='ON'?1:0))throw new Error('État de la prise non confirmé.');
 return {state};
}
