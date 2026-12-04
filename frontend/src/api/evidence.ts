import axios from 'axios'
import http, { responseData } from './http'
import type { EvidenceMaterial, LinkPage, MaterialContent, MaterialListPage, MaterialObjectLink, MaterialSummary, MaterialUpdate, MaterialUploadFields, ObjectMaterialLink, UploadResult } from '@/types/evidence'

export const evidenceMock = import.meta.env.VITE_USE_MOCK !== 'false'
const storeKey = 'dici.m12.evidence'
type Store = { materials: EvidenceMaterial[]; links: Array<{ linkId:string; objectId:string; relationNote:string; linkedAt:string; materialId:string }> }
const emptyStore = (): Store => ({ materials: [], links: [] })
const read = (): Store => JSON.parse(localStorage.getItem(storeKey) || JSON.stringify(emptyStore()))
const write = (store: Store) => localStorage.setItem(storeKey, JSON.stringify(store))
const id = () => crypto.randomUUID()
const delay = () => new Promise(resolve => setTimeout(resolve, 120))

function mockSummary(item: EvidenceMaterial): MaterialSummary {
  const { id, materialCode, title, category, status, originalName, contentType, sizeBytes, materialDate } = item
  return { id, materialCode, title, category, status, originalName, contentType, sizeBytes, materialDate }
}
export async function listMaterials(caseId:string, params:{keyword:string;category:string;status:string;offset:number;limit:number}):Promise<MaterialListPage>{
  if(!evidenceMock)return responseData(await http.get(`/api/v1/cases/${caseId}/materials`,{params:{...params,category:params.category||undefined,status:params.status||undefined}}))
  await delay();const store=read(),term=params.keyword.trim();const all=store.materials.filter(m=>m.caseId===caseId&&(!term||`${m.materialCode} ${m.title} ${m.description}`.includes(term))&&(!params.category||m.category===params.category)&&(!params.status||m.status===params.status))
  return {items:all.slice(params.offset,params.offset+params.limit),total:all.length,access:{permission:'OWNER',canEdit:true,canManageAccess:true}}
}
export async function uploadMaterial(caseId:string, fields:MaterialUploadFields, file:File, onProgress?:(percent:number)=>void):Promise<UploadResult>{
  const form=new FormData();form.append('upload',file);form.append('materialCode',fields.materialCode.trim());form.append('title',fields.title.trim());form.append('category',fields.category);form.append('description',fields.description);form.append('source',fields.source);form.append('materialDate',fields.materialDate||'');form.append('initialObjectId',fields.initialObjectId||'');form.append('relationNote',fields.relationNote)
  if(!evidenceMock)return responseData(await http.post(`/api/v1/cases/${caseId}/materials`,form,{onUploadProgress:event=>onProgress?.(event.total?Math.round(event.loaded/event.total*100):Math.min(95,Math.round(event.loaded/file.size*100)))}))
  await delay();onProgress?.(100);const store=read();if(store.materials.some(m=>m.caseId===caseId&&m.materialCode===fields.materialCode.trim()))throw new Error('材料编号在当前案例中已存在')
  const now=new Date().toISOString(),material:EvidenceMaterial={id:id(),caseId,materialCode:fields.materialCode.trim(),title:fields.title.trim(),category:fields.category,status:'ACTIVE',description:fields.description,source:fields.source,materialDate:fields.materialDate,originalName:file.name,contentType:file.type||'application/octet-stream',sizeBytes:file.size,sha256:'模拟模式不生成正式摘要',objectCount:fields.initialObjectId?1:0,uploadedById:0,createdAt:now,updatedAt:now}
  store.materials.unshift(material);let initialLink:ObjectMaterialLink|null=null
  if(fields.initialObjectId){const link={linkId:id(),objectId:fields.initialObjectId,materialId:material.id,relationNote:fields.relationNote,linkedAt:now};store.links.push(link);initialLink={linkId:link.linkId,relationNote:link.relationNote,linkedAt:now,material:mockSummary(material)}}
  write(store);return {material,initialLink}
}
export async function getMaterial(materialId:string):Promise<EvidenceMaterial>{if(!evidenceMock)return responseData(await http.get(`/api/v1/materials/${materialId}`));await delay();const item=read().materials.find(m=>m.id===materialId);if(!item)throw new Error('材料不存在');return item}
export async function updateMaterial(materialId:string,payload:MaterialUpdate):Promise<EvidenceMaterial>{if(!evidenceMock)return responseData(await http.put(`/api/v1/materials/${materialId}`,payload));await delay();const store=read(),index=store.materials.findIndex(m=>m.id===materialId);if(index<0)throw new Error('材料不存在');store.materials[index]={...store.materials[index],...payload,updatedAt:new Date().toISOString()};write(store);return store.materials[index]}
export async function archiveMaterial(materialId:string):Promise<EvidenceMaterial>{if(!evidenceMock)return responseData(await http.post(`/api/v1/materials/${materialId}/archive`));await delay();const item=await getMaterial(materialId),value={...item,status:'ARCHIVED' as const,updatedAt:new Date().toISOString()},store=read();store.materials[store.materials.findIndex(m=>m.id===materialId)]=value;write(store);return value}
export async function listMaterialObjects(materialId:string,offset=0,limit=50):Promise<LinkPage<MaterialObjectLink>>{
  if(!evidenceMock)return responseData(await http.get(`/api/v1/materials/${materialId}/objects`,{params:{offset,limit}}));await delay();const store=read(),items=store.links.filter(l=>l.materialId===materialId).slice(offset,offset+limit).map(link=>({linkId:link.linkId,relationNote:link.relationNote,linkedAt:link.linkedAt,object:{id:link.objectId,objectCode:`OBJ-${link.objectId.slice(0,6)}`,name:'模拟关联对象',objectType:'ITEM' as const,status:'ACTIVE' as const}}));return {items,total:store.links.filter(l=>l.materialId===materialId).length}
}
export async function listObjectMaterials(objectId:string,offset=0,limit=50):Promise<LinkPage<ObjectMaterialLink>>{
  if(!evidenceMock)return responseData(await http.get(`/api/v1/scene-objects/${objectId}/materials`,{params:{offset,limit}}));await delay();const store=read(),all=store.links.filter(l=>l.objectId===objectId),items=all.slice(offset,offset+limit).flatMap(link=>{const material=store.materials.find(m=>m.id===link.materialId);return material?[{linkId:link.linkId,relationNote:link.relationNote,linkedAt:link.linkedAt,material:mockSummary(material)}]:[]});return {items,total:all.length}
}
export async function createMaterialLink(objectId:string,materialId:string,relationNote:string):Promise<ObjectMaterialLink>{
  if(!evidenceMock)return responseData(await http.post(`/api/v1/scene-objects/${objectId}/material-links`,{materialId,relationNote}));await delay();const store=read(),material=store.materials.find(m=>m.id===materialId);if(!material)throw new Error('材料不存在');if(store.links.some(l=>l.objectId===objectId&&l.materialId===materialId))throw new Error('该材料已关联到此对象');const linkedAt=new Date().toISOString(),link={linkId:id(),objectId,materialId,relationNote,linkedAt};store.links.push(link);material.objectCount++;write(store);return {linkId:link.linkId,relationNote,linkedAt,material:mockSummary(material)}
}
export async function updateMaterialLink(linkId:string,relationNote:string):Promise<ObjectMaterialLink>{
  if(!evidenceMock)return responseData(await http.put(`/api/v1/material-links/${linkId}`,{relationNote}));await delay();const store=read(),link=store.links.find(l=>l.linkId===linkId);if(!link)throw new Error('材料关联不存在');link.relationNote=relationNote;write(store);const material=store.materials.find(m=>m.id===link.materialId)!;return {linkId,relationNote,linkedAt:link.linkedAt,material:mockSummary(material)}
}
export async function deleteMaterialLink(linkId:string):Promise<void>{if(!evidenceMock){await http.delete(`/api/v1/material-links/${linkId}`);return}await delay();const store=read(),link=store.links.find(l=>l.linkId===linkId);store.links=store.links.filter(l=>l.linkId!==linkId);if(link){const material=store.materials.find(m=>m.id===link.materialId);if(material)material.objectCount=Math.max(0,material.objectCount-1)}write(store)}

export function safeFilename(disposition:string|undefined,fallback:string){
  if(!disposition)return fallback
  const encoded=/filename\*=UTF-8''([^;]+)/i.exec(disposition)?.[1];if(encoded){try{return decodeURIComponent(encoded)}catch{return fallback}}
  const plain=/filename="?([^";]+)"?/i.exec(disposition)?.[1];return plain?.replace(/[\\/:*?"<>|]/g,'_')||fallback
}
export async function getMaterialContent(materialId:string,fallbackName:string,signal?:AbortSignal):Promise<MaterialContent>{
  if(evidenceMock){await delay();const material=await getMaterial(materialId);const blob=new Blob([material.contentType==='application/pdf'?'%PDF-1.4\n% Mock preview only':'模拟材料内容'],{type:material.contentType});return {blob,filename:material.originalName,contentType:material.contentType}}
  try{const response=await http.get(`/api/v1/materials/${materialId}/content`,{responseType:'blob',signal});return {blob:response.data,filename:safeFilename(response.headers['content-disposition'],fallbackName),contentType:response.headers['content-type']||response.data.type||'application/octet-stream'}}catch(error){if(axios.isCancel(error))throw error;throw await evidenceError(error)}
}
export async function evidenceError(error:unknown):Promise<Error>{
  if(!axios.isAxiosError(error))return error instanceof Error?error:new Error('操作失败，请稍后重试')
  let body=error.response?.data
  if(body instanceof Blob){try{body=JSON.parse(await body.text())}catch{body={}}}
  const reason=body?.message||body?.detail||body?.details
  if(typeof reason==='string'&&/[\u4e00-\u9fff]/.test(reason))return new Error(reason)
  const messages:Record<number,string>={400:'文件内容或格式不符合要求',401:'登录状态已失效，请重新登录',403:'无权访问或修改此材料，权限可能已变化',404:'材料、对象或关联不存在',409:'材料编号或对象关联重复，或记录已归档',413:'文件超过服务器允许的大小',415:'不支持此文件格式',422:'材料字段、日期或关联对象不符合要求'}
  return new Error(messages[error.response?.status||0]||'网络请求失败，请检查连接后重试')
}
export const isEvidenceForbidden=(error:unknown)=>axios.isAxiosError(error)&&error.response?.status===403
