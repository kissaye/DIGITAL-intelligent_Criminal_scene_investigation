const {test}=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript')
function moduleFor(mock,http){
  const source=fs.readFileSync('src/api/objectRelations.ts','utf8').replaceAll('import.meta.env.VITE_USE_MOCK',mock?'"true"':'"false"')
  const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText
  const exports={};vm.runInNewContext(code,{exports,require:()=>({__esModule:true,default:http,responseData:r=>r.data})});return exports
}
test('relation API sends only manual fields and omits empty enum filters',async()=>{
  const calls=[],http={get:async(...args)=>{calls.push(args);return {data:{items:[],total:0,access:{permission:'READ'}}}},post:async(...args)=>{calls.push(args);return {data:{id:'relation'}}},put:async(...args)=>{calls.push(args);return {data:{id:'relation'}}},delete:async(...args)=>{calls.push(args)}}
  const api=moduleFor(false,http)
  await api.listRelations('case','object','','',10)
  assert.equal(calls[0][1].params.relationType,undefined)
  assert.equal(calls[0][1].params.offset,10)
  await api.createRelation('case',{sourceObjectId:'a',targetObjectId:'b',relationType:'CONTAINS',description:'Observed',materialIds:['m'],inferred:true})
  assert.deepEqual(Object.keys(calls[1][1]).sort(),['sourceObjectId','targetObjectId','relationType','description','materialIds'].sort())
  await api.updateRelation('r',{sourceObjectId:'hijack',relationType:'CONTACT',description:'Updated',materialIds:[]})
  assert.equal(calls[2][1].sourceObjectId,undefined)
  await api.deleteRelation('r');assert.equal(calls[3][0],'/api/v1/object-relations/r')
})
test('mock does not pretend to create or persist real relationships',async()=>{
  const api=moduleFor(true,{})
  assert.equal((await api.listRelations('case','object')).total,0)
  await assert.rejects(()=>api.createRelation('case',{}),/模拟/)
  await assert.rejects(()=>api.updateRelation('r',{}),/模拟/)
  await assert.rejects(()=>api.deleteRelation('r'),/模拟/)
})
