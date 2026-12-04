const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const ts = require('typescript')

function moduleFor(mock, http={}) {
  const source=fs.readFileSync('src/api/evidence.ts','utf8').replaceAll('import.meta.env.VITE_USE_MOCK',mock?'"true"':'"false"')
  const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText
  const exports={},storage=new Map()
  const axios={isAxiosError:value=>Boolean(value?.isAxiosError),isCancel:value=>value?.name==='CanceledError'}
  vm.runInNewContext(code,{exports,require:id=>id==='axios'?{__esModule:true,default:axios}:{__esModule:true,default:http,responseData:r=>r.data},FormData,Blob,File,AbortController,crypto,setTimeout,localStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value)}})
  return {exports,storage}
}

test('empty list filters are omitted while selected filters are retained',async()=>{
  const calls=[];const {exports}=moduleFor(false,{get:async(...args)=>{calls.push(args);return {data:{items:[],total:0}}}})
  await exports.listMaterials('case',{keyword:'',category:'',status:'',offset:0,limit:20})
  assert.equal(calls[0][1].params.category,undefined);assert.equal(calls[0][1].params.status,undefined)
  await exports.listMaterials('case',{keyword:'photo',category:'PHOTO',status:'ACTIVE',offset:0,limit:20})
  assert.equal(calls[1][1].params.category,'PHOTO');assert.equal(calls[1][1].params.status,'ACTIVE')
})

test('multipart upload sends exactly the backend fields and keeps atomic initial link',async()=>{
  const calls=[],http={post:async(...args)=>{calls.push(args);return {data:{material:{id:'m'},initialLink:{linkId:'l'}}}}}
  const {exports}=moduleFor(false,http),file=new File(['pdf'],'report.pdf',{type:'application/pdf'})
  await exports.uploadMaterial('case',{materialCode:'MAT-1',title:'报告',category:'REPORT',description:'说明',source:'现场',materialDate:'2026-11-29',initialObjectId:'object-id',relationNote:'对象关联'},file)
  assert.equal(calls.length,1);assert.equal(calls[0][0],'/api/v1/cases/case/materials')
  const form=calls[0][1]
  assert.deepEqual([...form.keys()],['upload','materialCode','title','category','description','source','materialDate','initialObjectId','relationNote'])
  assert.equal(form.get('upload'),file);assert.equal(form.get('initialObjectId'),'object-id');assert.equal(form.get('relationNote'),'对象关联')
})

test('optional multipart values are sent as contract-compatible blanks',async()=>{
  let form;const {exports}=moduleFor(false,{post:async(_url,value)=>{form=value;return {data:{material:{},initialLink:null}}}})
  await exports.uploadMaterial('case',{materialCode:'MAT-2',title:'照片',category:'PHOTO',description:'',source:'',materialDate:null,initialObjectId:null,relationNote:''},new File(['x'],'a.png',{type:'image/png'}))
  assert.equal(form.get('materialDate'),'');assert.equal(form.get('initialObjectId'),'');assert.equal(form.get('source'),'');assert.equal(form.get('relationNote'),'')
})

test('mock keeps one material linked to two objects and unlink preserves the other',async()=>{
  const {exports}=moduleFor(true),file=new File(['x'],'a.jpg',{type:'image/jpeg'})
  const uploaded=await exports.uploadMaterial('case',{materialCode:'M',title:'照片',category:'PHOTO',description:'',source:'',materialDate:null,initialObjectId:'object-a',relationNote:'A'},file)
  const second=await exports.createMaterialLink('object-b',uploaded.material.id,'B')
  assert.equal((await exports.listMaterialObjects(uploaded.material.id)).total,2)
  await exports.updateMaterialLink(second.linkId,'B 更新')
  assert.equal((await exports.listObjectMaterials('object-b')).items[0].relationNote,'B 更新')
  await exports.deleteMaterialLink(second.linkId)
  assert.equal((await exports.listMaterialObjects(uploaded.material.id)).total,1)
  assert.equal((await exports.listObjectMaterials('object-a')).total,1)
})

test('content filenames and blob JSON errors are handled safely',async()=>{
  const {exports}=moduleFor(false)
  assert.equal(exports.safeFilename("attachment; filename*=UTF-8''%E7%8E%B0%E5%9C%BA.pdf",'fallback'),'现场.pdf')
  assert.equal(exports.safeFilename('attachment; filename="bad/../name.pdf"','fallback'),'bad_.._name.pdf')
  const error={isAxiosError:true,response:{status:413,data:new Blob([JSON.stringify({detail:'文件超过服务器限制'})],{type:'application/json'})}}
  assert.equal((await exports.evidenceError(error)).message,'文件超过服务器限制')
})
