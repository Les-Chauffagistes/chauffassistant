import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {networkConfig,matchConverter,sensorPayload,checkCommand,configureSonoffReporting} from './protocol.mjs';
test('network identity persists and uses private permissions',()=>{const dir=fs.mkdtempSync(path.join(os.tmpdir(),'chauff-zigbee-'));try{const first=networkConfig(dir);assert.deepEqual(networkConfig(dir,25),first);assert.equal(first.networkKey.length,16);assert.equal(fs.statSync(path.join(dir,'network.json')).mode&0o777,0o600)}finally{fs.rmSync(dir,{recursive:true})}});
test('join window bounded and arbitrary commands refused',()=>{checkCommand({command:'permit_join',seconds:60});assert.throws(()=>checkCommand({command:'permit_join',seconds:255}));assert.throws(()=>checkCommand({command:'reset'}));assert.throws(()=>checkCommand({command:'rename',ieee:'bad',name:'room'}))});
test('converter selection and temperature zero',()=>{assert.ok(matchConverter({cluster:'msTemperatureMeasurement',type:['attributeReport']},{cluster:'msTemperatureMeasurement',type:'attributeReport'}));assert.equal(sensorPayload({temperature:0,password:'secret'},100).temperature,0);assert.equal(sensorPayload({battery:50},100).last_seen,undefined);assert.equal(sensorPayload({temperature:NaN},100).temperature,undefined);assert.equal(sensorPayload({password:'secret'},100).password,undefined)});

test('known sensors can rejoin with pairing closed; strangers cannot',async()=>{
 const {acceptDevice}=await import('./protocol.mjs');const known=new Set(['0x123']);
 assert.equal(acceptDevice('0x123',false,known),true);
 assert.equal(acceptDevice('0x999',false,known),false);
 assert.equal(acceptDevice('0x999',true,known),true);
});
test('restored measurements preserve their original age',async()=>{
 const {restoredSensorPayload}=await import('./protocol.mjs');
 const saved={temperature:20,last_seen:'2026-10-12T10:00:00Z',battery:90};
 assert.equal(restoredSensorPayload(saved,{}).last_seen,saved.last_seen);
 const cache={endpoints:[{clusters:{msTemperatureMeasurement:{attributes:{measuredValue:2550}},msRelativeHumidity:{attributes:{measuredValue:4400}}}}]};
 assert.deepEqual(restoredSensorPayload(undefined,cache),{temperature:25.5,humidity:44});
 assert.equal(restoredSensorPayload({battery:90},{}).last_seen,undefined);
});

test('reporting is confirmed by the sensor, not the local write cache',async()=>{
 const writes=[];
 const endpoint={async configureReporting(cluster,items){writes.push([cluster,items[0]])},async readReportingConfig(cluster){return [{attrId:0,direction:0,status:0,minRepIntval:10,maxRepIntval:300,repChange:cluster==='msTemperatureMeasurement'?20:100}]}};
 await configureSonoffReporting(endpoint);
 assert.equal(writes.length,2);
 endpoint.readReportingConfig=async()=>[{attrId:0,direction:0,status:0,minRepIntval:10,maxRepIntval:3600,repChange:20}];
 await assert.rejects(configureSonoffReporting(endpoint),/max=3600/);
 endpoint.readReportingConfig=async()=>[{attrId:0,direction:0,status:134}];
 await assert.rejects(configureSonoffReporting(endpoint),/lecture du reporting refusée/);
 endpoint.readReportingConfig=async()=>{throw new Error('sleeping')};
 await assert.rejects(configureSonoffReporting(endpoint),/sleeping/);
});

test('smart plug measurements retain zero and their original timestamp',async()=>{
 const now=new Date('2026-10-25T12:00:00Z');
 const value=sensorPayload({power:0,energy:1.25,voltage:230,current:0,password:'secret'},180,now);
 assert.equal(value.power,0);assert.equal(value.energy,1.25);assert.equal(value.current,0);assert.equal(value.password,undefined);assert.equal(value.last_seen,now.toISOString());
 const {restoredSensorPayload}=await import('./protocol.mjs');
 assert.deepEqual(restoredSensorPayload(value,{}),value);
});

test('custom clusters initialize before decoding and relay state survives restoration',async()=>{
 const {initializeDefinition,restoredSensorPayload}=await import('./protocol.mjs');
 const device={};let registered=false;
 const mapped={onEvent:async(event)=>{assert.equal(event.type,'start');assert.equal(event.data.device,device);registered=true}};
 assert.equal(await initializeDefinition(mapped,device),mapped);
 assert.equal(registered,true);
 const state=sensorPayload({state:'ON'});
 assert.equal(state.state,'ON');assert.equal(state.last_seen,undefined);
 assert.equal(restoredSensorPayload(state,{}).state,'ON');
 assert.equal(sensorPayload({state:'OFF'}).state,'OFF');
 assert.equal(sensorPayload({state:'invalid'}).state,undefined);
});

test('plug control validates the target and confirms the actual relay state',async()=>{
 const {switchPlug}=await import('./protocol.mjs');
 const calls=[];let actual=1;
 const endpoint={command:async(...args)=>calls.push(args),read:async()=>({onOff:actual})};
 const device={modelID:'S60ZBTPF',getEndpoint:(id)=>{assert.equal(id,1);return endpoint}};
 checkCommand({command:'switch',ieee:'0xa4c1381a4606ffff',state:'ON'});
 assert.throws(()=>checkCommand({command:'switch',ieee:'bad',state:'ON'}));
 assert.throws(()=>checkCommand({command:'switch',ieee:'0xa4c1381a4606ffff',state:'TOGGLE'}));
 assert.deepEqual(await switchPlug(device,'ON'),{state:'ON'});
 assert.equal(calls[0][1],'on');
 await assert.rejects(switchPlug(device,'OFF'),/non confirmé/);
 actual=0;assert.deepEqual(await switchPlug(device,'OFF'),{state:'OFF'});
 await assert.rejects(switchPlug({...device,modelID:'SNZB-02D'},'ON'),/non prise en charge/);
});

test('device removal accepts only a concrete IEEE address', () => {
 checkCommand({command:'remove',ieee:'0x00124b0000000001'});
 assert.throws(()=>checkCommand({command:'remove',ieee:'all'}));
 assert.throws(()=>checkCommand({command:'remove',ieee:'../../network.json'}));
});
