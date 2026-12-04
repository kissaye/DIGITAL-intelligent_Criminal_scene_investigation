const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const ts = require('typescript')

test('access contract fails closed and preserves the three permission levels', () => {
  const source=fs.readFileSync('src/utils/objectAccess.ts','utf8')
  const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText
  const exports={};vm.runInNewContext(code,{exports})
  assert.deepEqual(JSON.parse(JSON.stringify(exports.normalizeObjectAccess({permission:'OWNER',canEdit:true,canManageAccess:true}))),{permission:'OWNER',canEdit:true,canManageAccess:true})
  assert.equal(exports.normalizeObjectAccess({permission:'EDIT',canEdit:true,canManageAccess:false}).permission,'EDIT')
  assert.equal(exports.normalizeObjectAccess({permission:'READ',canEdit:false,canManageAccess:false}).canEdit,false)
  assert.equal(exports.normalizeObjectAccess(undefined),null)
  assert.equal(exports.normalizeObjectAccess({permission:'READ',canEdit:true,canManageAccess:false}),null)
  assert.equal(exports.normalizeObjectAccess({permission:'ADMIN',canEdit:true,canManageAccess:true}),null)
})

test('scene object requests use the final whitelist and atomic endpoint', async () => {
  const requests=[]
  const access={permission:'EDIT',canEdit:true,canManageAccess:false}
  const http={ get:async(...args)=>{requests.push(args);return {data:{items:[],total:0,access}}},post:async(...args)=>{requests.push(args);return {data:{object:{id:'object'},binding:{id:'binding'}}}},put:async(...args)=>{requests.push(args);return {data:{}}} }
  const source=fs.readFileSync('src/api/sceneObjects.ts','utf8').replaceAll('import.meta.env.VITE_USE_MOCK', '"false"')
  const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText
  const exports={}
  vm.runInNewContext(code,{exports,require:()=>({__esModule:true,default:http,responseData:r=>r.data}),crypto:{},localStorage:{}})
  const page=await exports.listObjects('case',{keyword:'',objectType:'',status:'ACTIVE',offset:0,limit:20})
  assert.deepEqual(JSON.parse(JSON.stringify(page)),{items:[],total:0,access})
  assert.equal(requests[0][0],'/api/v1/cases/case/objects')
  const geometry={type:'POINT',position:{x:1,y:2,z:3,source:'bad'},typeExtra:'bad'}
  await exports.createObject('case',{objectCode:'A',name:'物品',objectType:'ITEM',description:'',source:'bad'},geometry,'version')
  assert.equal(requests.length,2)
  assert.equal(requests[1][0],'/api/v1/cases/case/objects-with-binding')
  assert.deepEqual(JSON.parse(JSON.stringify(requests[1][1])),{object:{objectCode:'A',name:'物品',objectType:'ITEM',description:''},binding:{caseVersionId:'version',geometry:{type:'POINT',position:{x:1,y:2,z:3}},viewerState:null}})
  assert.throws(()=>exports.geometryPayload({type:'BOX',center:{x:0,y:0,z:0},size:{x:0,y:1,z:1},rotation:{x:0,y:0,z:0}}),/尺寸/)
  assert.throws(()=>exports.geometryPayload({type:'POINT',position:{x:Infinity,y:1,z:1}}),/坐标/)
  await exports.saveBinding('object','version',geometry,'binding')
  assert.equal(requests[2][0],'/api/v1/object-bindings/binding')
  assert.deepEqual(Object.keys(requests[2][1]),['geometry','viewerState'])
})

test('profile and tag writes preserve explicit clears and omit legacy missing values',async()=>{
  const requests=[],http={get:async(...args)=>{requests.push(args);return {data:{templates:[]}}},put:async(...args)=>{requests.push(args);return {data:{}}}}
  const source=fs.readFileSync('src/api/sceneObjects.ts','utf8').replaceAll('import.meta.env.VITE_USE_MOCK','"false"')
  const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText
  const exports={};vm.runInNewContext(code,{exports,require:()=>({__esModule:true,default:http,responseData:r=>r.data}),localStorage:{}})
  const base={id:'o',objectCode:'A',name:'物品',objectType:'ITEM',description:''}
  await exports.updateObject(base)
  assert.equal('profile' in requests[0][1],false)
  await exports.updateObject({...base,profile:{},tags:[],inferred:'bad'})
  assert.deepEqual(JSON.parse(JSON.stringify(requests[1][1])),{name:'物品',objectType:'ITEM',description:'',profile:{},tags:[]})
  await exports.getProfileTemplates('case');assert.equal(requests[2][0],'/api/v1/cases/case/object-profile-templates')
})

test('mock overlay bridge checks source, allowed IDs and clears old labels',()=>{
  const handlers={},messages=[],buttons=[]
  const context={viewer:null,mock:true,location:{origin:'http://localhost'},parent:{postMessage:m=>messages.push(m)},setInterval:()=>1,clearInterval:()=>{},addEventListener:(t,h)=>handlers[t]=h,document:{createElement:()=>{const b={style:{},listeners:{},addEventListener(t,h){this.listeners[t]=h},remove(){this.removed=true}};buttons.push(b);return b},body:{appendChild:()=>{}}}}
  vm.runInNewContext(fs.readFileSync('public/scene-objects.js','utf8'),context)
  const dispatch=(action,value,origin='http://localhost')=>handlers.message({source:context.parent,origin,data:{source:'dici-parent',type:'scene-object',action,value}})
  const binding={id:'b',objectId:'o',object:{name:'物品',objectCode:'A',status:'ACTIVE'},geometry:{type:'POINT',position:{x:1,y:2,z:3}}}
  dispatch('set',{bindings:[binding],blocked:false,selected:''},'https://untrusted.example')
  assert.equal(buttons.length,0)
  dispatch('set',{bindings:[binding],blocked:false,selected:''});assert.equal(buttons.length,1)
  buttons[0].listeners.click();assert.equal(messages[0].id,'b')
  dispatch('set',{bindings:[binding],blocked:false,selected:'b'});assert.equal(buttons[0].removed,true)
  dispatch('set',{bindings:[binding],blocked:true,selected:'b'});assert.equal(buttons[1].removed,true)
  const before=messages.length;dispatch('draw-point',{});assert.equal(messages.length,before)
  dispatch('set',{bindings:[],blocked:false,selected:''});dispatch('draw-point',{});assert.equal(messages.at(-1).type,'object-drawn')
  dispatch('clear',{});handlers.pagehide()
})
