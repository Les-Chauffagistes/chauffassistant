import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import {createRequire} from 'node:module';
import {networkConfig,matchConverter,sensorPayload,checkCommand,acceptDevice,restoredSensorPayload,configureSonoffReporting,initializeDefinition,switchPlug} from './protocol.mjs';
const require=createRequire(import.meta.url);
const {Controller,setLogger}=require('zigbee-herdsman');
const converters=require('zigbee-herdsman-converters');
const emit=(message)=>process.stdout.write(JSON.stringify(message)+'\n');
const safeError=(error)=>/network.?key/i.test(String(error?.message))?'Configuration du réseau Zigbee incompatible.':String(error?.message || error).slice(0,500);
// stdout is reserved for the parent protocol. Do not emit stack/network secrets.
const logger={debug(){},info(){},warning(){},error(){}};setLogger(logger);converters.setLogger(logger);
const directory=process.env.ZIGBEE_DATA_DIR;
const settings=JSON.parse(process.env.ZIGBEE_CONFIG || '{}');
const serial=settings.port || process.env.ZIGBEE_SERIAL_PORT;
const adapter=settings.adapter || process.env.ZIGBEE_ADAPTER || 'ember';
const power=settings.transmit_power===undefined?20:settings.transmit_power;
let controller,online=false,stopping=false,lastError='';const abort=new AbortController();
let names={},states={};const knownDevices=new Set();const definitions=new Map(),configuring=new Set();
function persistNames(){const file=path.join(directory,'names.json');const tmp=file+'.tmp';fs.writeFileSync(tmp,JSON.stringify(names),{mode:0o600});fs.renameSync(tmp,file)}
function persistState(){const file=path.join(directory,'sensor-state.json');const tmp=file+'.tmp';fs.writeFileSync(tmp,JSON.stringify({known:[...knownDevices],states}),{mode:0o600});fs.renameSync(tmp,file)}
async function definition(device){if(!definitions.has(device.ieeeAddr)){const found=await converters.findByDevice(device);if(found){await initializeDefinition(found,device);definitions.set(device.ieeeAddr,found)}}return definitions.get(device.ieeeAddr)}
function compactExposes(exposes){return exposes.map(e=>({property:e.property,features:e.features ? compactExposes(e.features) : undefined}))}
async function inventory(){if(!controller)return;const devices=[];for(const device of controller.getDevicesIterator()){if(device.type==='Coordinator')continue;const mapped=await definition(device);if(!mapped)continue;knownDevices.add(device.ieeeAddr);const exposes=typeof mapped.exposes==='function'?mapped.exposes(device,{}):mapped.exposes;devices.push({ieee_address:device.ieeeAddr,friendly_name:names[device.ieeeAddr] || device.ieeeAddr,type:device.type,definition:{vendor:mapped.vendor,model:mapped.model,exposes:compactExposes(exposes)}})}persistState();emit({type:'inventory',devices})}
function publish(device,payload,linkquality){const filtered=sensorPayload(payload,linkquality);if(!Object.keys(filtered).length)return;states[device.ieeeAddr]={...states[device.ieeeAddr],...filtered};persistState();emit({type:'state',name:names[device.ieeeAddr] || device.ieeeAddr,payload:filtered})}
async function configure(device){
 const mapped=await definition(device);
 const sonoff=mapped?.model==='SNZB-02D';
 const revision=sonoff?`${mapped.version ?? 1}:reports-5min-verified`:(mapped?.version ?? 1);
 if(!mapped?.configure||device.meta.chauffassistantConfigured===revision||configuring.has(device.ieeeAddr))return;
 configuring.add(device.ieeeAddr);
 const name=names[device.ieeeAddr] || device.ieeeAddr;
 try{
  const coordinator=controller.getDevicesByType('Coordinator')[0];
  await mapped.configure(device,coordinator.endpoints[0],mapped);
  if(sonoff)await configureSonoffReporting(device.getEndpoint(1));
  device.meta.chauffassistantConfigured=revision;device.save();
  if(sonoff)emit({type:'notice',message:`${name} : reporting température/humidité à 5 minutes confirmé par lecture du capteur.`});
 }catch(error){
  emit({type:'notice',message:sonoff?`${name} : reporting non confirmé (${safeError(error)}). Réveillez le capteur pour réessayer.`:`${name} : configuration incomplète (${safeError(error)}).`});
 }finally{configuring.delete(device.ieeeAddr)}
}
async function convert(message){const mapped=await definition(message.device);if(!mapped)return;const meta={device:message.device,state:states[message.device.ieeeAddr] || {},deviceExposesChanged:()=>void inventory()};
 for(const converter of mapped.fromZigbee){if(matchConverter(converter,message)){try{const result=await converter.convert(mapped,message,(payload)=>publish(message.device,payload,message.linkquality),{},meta);if(result)publish(message.device,result,message.linkquality)}catch{emit({type:'notice',message:'Rapport de capteur non décodé.'})}}}
 if(mapped.onEvent){try{await mapped.onEvent({type:'message',data:{...meta,options:{},...message}})}catch{}}
 void configure(message.device);
}
const lines=readline.createInterface({input:process.stdin,crlfDelay:Infinity});let commandQueue=Promise.resolve();
lines.on('line',(line)=>{if(line.length>4096)return;commandQueue=commandQueue.then(async()=>{let command;try{command=JSON.parse(line);checkCommand(command);if(!online||!controller)throw new Error('Coordinateur Zigbee non connecté.');if(command.command==='permit_join'){await controller.permitJoin(command.seconds)}else if(command.command==='remove'){const device=controller.getDeviceByIeeeAddr(command.ieee);if(!device)throw new Error('Capteur inconnu.');await device.removeFromNetwork();knownDevices.delete(command.ieee);delete names[command.ieee];delete states[command.ieee];persistNames();persistState();await inventory()}else if(command.command==='switch'){const device=controller.getDeviceByIeeeAddr(command.ieee);if(!device)throw new Error('Prise inconnue.');publish(device,await switchPlug(device,command.state))}else{const device=controller.getDeviceByIeeeAddr(command.ieee);if(!device)throw new Error('Capteur inconnu.');const name=command.name.trim();for(const other of controller.getDevicesIterator()){if(other.ieeeAddr!==command.ieee&&(names[other.ieeeAddr] || other.ieeeAddr)===name)throw new Error('Nom déjà utilisé par un autre capteur.')}names[command.ieee]=name;persistNames();await inventory()}emit({type:'reply',id:command.id,ok:true})}catch(error){emit({type:'reply',id:command?.id,ok:false,error:safeError(error)})}})});
async function stop(){if(stopping)return;stopping=true;online=false;abort.abort();emit({type:'status',state:'offline',error:lastError});const force=setTimeout(()=>process.exit(1),5000);force.unref();try{if(controller)await controller.stop()}catch{}clearTimeout(force);process.exit(lastError?1:0)}
process.on('SIGTERM',stop);process.on('SIGINT',stop);lines.on('close',stop);
try{
 if(!directory||!serial)throw new Error('ZIGBEE_DATA_DIR et ZIGBEE_SERIAL_PORT requis.');
 try{fs.accessSync(serial,fs.constants.R_OK|fs.constants.W_OK)}catch(error){if(error.code==='EACCES')throw new Error('Accès USB refusé : donnez au compte du backend les droits sur '+serial);throw new Error('Dongle USB absent : '+serial)}
 const network=networkConfig(directory,settings.channel ?? Number(process.env.ZIGBEE_CHANNEL || 20));
 const namesFile=path.join(directory,'names.json');if(fs.existsSync(namesFile))names=JSON.parse(fs.readFileSync(namesFile,'utf8'));
 const stateFile=path.join(directory,'sensor-state.json');if(fs.existsSync(stateFile)){try{const saved=JSON.parse(fs.readFileSync(stateFile,'utf8'));states=saved.states || {};for(const ieee of saved.known || [])knownDevices.add(ieee)}catch{emit({type:'notice',message:'Dernières mesures sauvegardées illisibles ; attente de nouveaux rapports.'})}}
 for(const ieee of Object.keys(names))knownDevices.add(ieee);
 controller=new Controller({network,transport:{path:serial,adapter,baudRate:settings.baud_rate ?? Number(process.env.ZIGBEE_BAUDRATE || 115200),rtscts:settings.rtscts ?? false},adapter:{...(power===null?{}:{transmitPower:power}),disableLED:settings.disable_led ?? false,forceStartWithInconsistentAdapterConfiguration:false},databasePath:path.join(directory,'database.db'),databaseBackupPath:path.join(directory,'database.db.backup'),backupPath:path.join(directory,'coordinator-backup.json'),acceptJoiningDeviceHandler:async(ieee)=>acceptDevice(ieee,controller.getPermitJoin(),knownDevices)||Boolean(controller.getDeviceByIeeeAddr(ieee))});
 controller.on('permitJoinChanged',({permitted})=>emit({type:'join',permitted}));
 controller.on('adapterDisconnected',()=>{online=false;lastError='Dongle USB déconnecté.';emit({type:'status',state:'offline',error:lastError});void stop()});
 controller.on('deviceJoined',()=>void inventory());controller.on('deviceLeave',()=>void inventory());
 controller.on('deviceInterview',({device,status})=>{void (async()=>{if(status==='successful'){await inventory();void configure(device)}else if(status==='failed'){emit({type:'notice',message:'Appairage incomplet : réveillez le capteur et réessayez.'})}})()});
 controller.on('deviceAnnounce',({device})=>void configure(device));controller.on('message',(message)=>void convert(message));
 emit({type:'status',state:'starting'});await controller.start(abort.signal);await controller.permitJoin(0);const firmware=await controller.getCoordinatorVersion();online=true;emit({type:'status',state:'online',firmware:JSON.stringify(firmware)});
 // Configuration accepted by the module does not imply hardware confirmation.
 if(power!==null&&adapter==='ember'){
  try{const [status,,parameters]=await controller.adapter.ezsp.ezspGetNetworkParameters();emit({type:'notice',message:status===0?`Puissance radio effective : ${parameters.radioTxPower} dBm (demandée : ${power} dBm).`:`Puissance demandée : ${power} dBm ; confirmation indisponible.`})}catch{emit({type:'notice',message:`Puissance demandée : ${power} dBm ; confirmation indisponible.`})}
 }else if(power!==null){emit({type:'notice',message:`Puissance demandée : ${power} dBm ; pas de lecture de confirmation avec ce pilote.`})}
 else{emit({type:'notice',message:'Puissance radio : réglage du firmware.'})}

 await inventory();for(const device of controller.getDevicesIterator()){if(device.type!=='Coordinator'){const payload=restoredSensorPayload(states[device.ieeeAddr],device);if(Object.keys(payload).length)emit({type:'state',name:names[device.ieeeAddr] || device.ieeeAddr,payload,retained:true});void configure(device)}}
}catch(error){lastError=safeError(error);emit({type:'status',state:'offline',error:lastError});try{if(controller)await controller.stop()}catch{}process.exitCode=1;lines.close()}
