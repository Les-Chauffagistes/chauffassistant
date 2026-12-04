const {test}=require('node:test')
const assert=require('node:assert/strict')
const {readFileSync}=require('node:fs')
const {webcrypto}=require('node:crypto')
const vm=require('node:vm')
const ts=require('typescript')

test('house and room IDs work on HTTP LAN origins without randomUUID',()=>{
  const context={exports:{},crypto:{getRandomValues:bytes=>webcrypto.getRandomValues(bytes)}}
  assert.equal(context.crypto.randomUUID,undefined)
  const source=readFileSync(require.resolve('../src/lib/id.ts'),'utf8')
  const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText
  vm.runInNewContext(compiled,context)
  const ids=new Set()
  for(let i=0;i<100;i++){
    const id=context.exports.createID()
    assert.match(id,/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
    ids.add(id)
  }
  assert.equal(ids.size,100)
})
