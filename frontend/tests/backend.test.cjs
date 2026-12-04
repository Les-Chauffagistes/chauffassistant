const {test}=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const vm=require('node:vm');
const http=require('node:http');
const ts=require('typescript');

function transport(){
 const context={exports:{},require,process,Buffer,URL,Headers,Request,Response,fetch,Uint8Array};
 const source=readFileSync(require.resolve('../src/server/backend.ts'),'utf8');
 const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,esModuleInterop:true}}).outputText;
 vm.runInNewContext(compiled,context);
 return context.exports.forwardAPI;
}
async function server(t,handler){
 const service=http.createServer(handler);
 await new Promise(resolve=>service.listen(0,'127.0.0.1',resolve));
 t.after(()=>new Promise(resolve=>{service.closeAllConnections();service.close(resolve)}));
 return `http://127.0.0.1:${service.address().port}`;
}

test('proxy preserves LAN Host, Origin, query and mutation body',async t=>{
 const backend=await server(t,async(req,res)=>{
  assert.equal(req.url,'/api/v1/cloud/link?q=test');
  assert.equal(req.headers.host,'192.168.1.5:5173');
  assert.equal(req.headers.origin,'http://192.168.1.5:5173');
  assert.equal(req.method,'POST');
  let body='';for await(const chunk of req)body+=chunk;
  assert.equal(body,'{"pairing_code":"test"}');
  res.writeHead(409,{'Content-Type':'application/json'});res.end('{"error":"already linked"}');
 });
 const response=await transport()(new Request('http://192.168.1.5:5173/api/v1/cloud/link?q=test',{method:'POST',headers:{host:'192.168.1.5:5173',origin:'http://192.168.1.5:5173','x-forwarded-host':'evil.example','content-type':'application/json'},body:'{"pairing_code":"test"}'}),backend);
 assert.equal(response.status,409);
 assert.equal(response.headers.get('cache-control'),'no-store');
 assert.deepEqual(await response.json(),{error:'already linked'});
});

test('proxy streams sensor events before the backend closes its response',async t=>{
 const backend=await server(t,(req,res)=>{res.writeHead(200,{'Content-Type':'text/event-stream','X-Accel-Buffering':'no'});res.write('event: update\ndata: {"sensors":[]}\n\n')});
 const controller=new AbortController();
 const response=await transport()(new Request('http://localhost/api/v1/sensors/events',{signal:controller.signal}),backend);
 assert.equal(response.headers.get('content-type'),'text/event-stream');
 const reader=response.body.getReader();
 const result=await reader.read();
 assert.match(Buffer.from(result.value).toString(),/event: update/);
 controller.abort();
 await reader.cancel().catch(()=>{});
});

test('oversized mutations are refused before reaching the backend',async t=>{
 let calls=0;const backend=await server(t,(req,res)=>{calls++;res.end('{}')});
 const response=await transport()(new Request('http://localhost/api/v1/heating',{method:'PUT',body:'x'.repeat(1024*1024+1)}),backend);
 assert.equal(response.status,413);assert.equal(calls,0);
});

test('proxy does not follow backend redirects or repeat writes',async t=>{
 let calls=0;const backend=await server(t,(req,res)=>{calls++;res.writeHead(307,{Location:'/api/v1/devices/reboot'});res.end()});
 const response=await transport()(new Request('http://localhost/api/v1/installation',{method:'PUT',body:'{}'}),backend);
 assert.equal(response.status,307);assert.equal(calls,1);
});

test('proxy forwards session cookies in both directions',async t=>{
 const backend=await server(t,(req,res)=>{
  assert.equal(req.headers.cookie,'chauffassistant_session=old-session');
  res.writeHead(200,{'Content-Type':'application/json','Set-Cookie':'chauffassistant_session=new-session; Path=/; HttpOnly; SameSite=Strict'});
  res.end('{"authenticated":true}');
 });
 const response=await transport()(new Request('http://localhost/api/v1/auth/login',{method:'POST',headers:{'content-type':'application/json',cookie:'chauffassistant_session=old-session'},body:'{}'}),backend);
 assert.equal(response.status,200);
 assert.equal(response.headers.get('set-cookie'),'chauffassistant_session=new-session; Path=/; HttpOnly; SameSite=Strict');
});
