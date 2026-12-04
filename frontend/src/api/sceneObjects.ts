import http, { responseData } from './http'
import type { ObjectBinding, ObjectFields, ObjectGeometry, ObjectPage, SceneObject, ObjectProfileTemplates } from '@/types/sceneObject'

export const objectMock = import.meta.env.VITE_USE_MOCK !== 'false'
const key = 'dici.m11.objects'
type Store = { objects: SceneObject[]; bindings: ObjectBinding[] }
const read = (): Store => JSON.parse(localStorage.getItem(key) || '{"objects":[],"bindings":[]}')
const write = (value: Store) => localStorage.setItem(key, JSON.stringify(value))
const point = (p: { x: number; y: number; z: number }) => {
  if (!p || ![p.x, p.y, p.z].every(n => typeof n === 'number' && Number.isFinite(n))) throw new Error('坐标必须是有限数值')
  return { x: p.x, y: p.y, z: p.z }
}
export function geometryPayload(g: ObjectGeometry): ObjectGeometry {
  if (g.type === 'POINT') return { type: 'POINT', position: point(g.position) }
  const size = point(g.size)
  if (!Object.values(size).every(n => n > 1e-6 && n <= 1000000)) throw new Error('尺寸必须大于 0.000001 且不超过 1000000')
  return { type: 'BOX', center: point(g.center), size, rotation: point(g.rotation) }
}
export const objectPayload = (o: ObjectFields) => ({ objectCode: o.objectCode.trim(), name: o.name.trim(), objectType: o.objectType, description: o.description, ...(o.profile!==undefined?{profile:{...o.profile}}:{}), ...(o.tags!==undefined?{tags:[...o.tags]}:{}) })
export async function getProfileTemplates(caseId:string):Promise<ObjectProfileTemplates>{
  if(objectMock)return {schemaVersion:1,maxTags:10,maxTagLength:32,templates:[]}
  return responseData(await http.get(`/api/v1/cases/${caseId}/object-profile-templates`))
}
export const bindingPayload = (versionId: string, geometry: ObjectGeometry) => ({ caseVersionId: versionId, geometry: geometryPayload(geometry), viewerState: null })
export async function listObjects(caseId: string, params: { keyword: string; objectType: string; status: string; offset: number; limit: number; tag?:string;sort?:string }): Promise<ObjectPage> {
  if (!objectMock) return responseData(await http.get(`/api/v1/cases/${caseId}/objects`, { params }))
  const items = read().objects.filter(o => o.caseId === caseId && (!params.status || o.status === params.status) && (!params.objectType || o.objectType === params.objectType) && (!params.tag||o.tags?.includes(params.tag)) && `${o.objectCode} ${o.name} ${o.description} ${Object.values(o.profile||{}).join(' ')} ${(o.tags||[]).join(' ')}`.includes(params.keyword))
  if(params.sort==='code_asc')items.sort((a,b)=>a.objectCode.localeCompare(b.objectCode))
  if(params.sort==='name_asc')items.sort((a,b)=>a.name.localeCompare(b.name))
  return { items: items.slice(params.offset, params.offset + params.limit), total: items.length, access: { permission: 'OWNER', canEdit: true, canManageAccess: true } }
}
export async function getObject(id: string): Promise<SceneObject> {
  if (!objectMock) return responseData(await http.get(`/api/v1/scene-objects/${id}`))
  const value = read().objects.find(o => o.id === id); if (!value) throw new Error('档案不存在'); return value
}
export async function listBindings(versionId: string): Promise<ObjectBinding[]> {
  if (!objectMock) return responseData(await http.get(`/api/v1/case-versions/${versionId}/object-bindings`))
  const s = read(); return s.bindings.filter(b => b.caseVersionId === versionId).map(b => ({ ...b, object: s.objects.find(o => o.id === b.objectId)! }))
}
export async function createObject(caseId: string, fields: ObjectFields, geometry?: ObjectGeometry, versionId = ''): Promise<SceneObject> {
  const object = objectPayload(fields)
  if (!objectMock) {
    if (geometry) return responseData<{ object: SceneObject }>(await http.post(`/api/v1/cases/${caseId}/objects-with-binding`, { object, binding: bindingPayload(versionId, geometry) })).object
    return responseData(await http.post(`/api/v1/cases/${caseId}/objects`, object))
  }
  const s = read(); if (s.objects.some(o => o.caseId === caseId && o.objectCode === object.objectCode)) throw new Error('案例内对象编号重复，请修改编号')
  const item: SceneObject = { ...object, id: crypto.randomUUID(), caseId, status: 'ACTIVE', bindingCount: geometry ? 1 : 0 }; s.objects.unshift(item)
  if (geometry) s.bindings.push({ id: crypto.randomUUID(), objectId: item.id, caseVersionId: versionId, geometry: geometryPayload(geometry), viewerState: null, object: item })
  write(s); return item
}
export async function updateObject(item: SceneObject, archive = false): Promise<SceneObject> {
  const {objectCode: _code,...payload}=objectPayload(item)
  if (!objectMock) return responseData(archive ? await http.post(`/api/v1/scene-objects/${item.id}/archive`) : await http.put(`/api/v1/scene-objects/${item.id}`, payload))
  const s = read(); const index = s.objects.findIndex(o => o.id === item.id); s.objects[index] = { ...item, status: archive ? 'ARCHIVED' : item.status }; write(s); return s.objects[index]
}
export async function saveBinding(objectId: string, versionId: string, geometry: ObjectGeometry, existing?: string): Promise<void> {
  const payload = bindingPayload(versionId, geometry)
  if (!objectMock) { if (existing) await http.put(`/api/v1/object-bindings/${existing}`, { geometry: payload.geometry, viewerState: null }); else await http.post(`/api/v1/scene-objects/${objectId}/bindings`, payload); return }
  const s = read(); s.bindings = s.bindings.filter(b => b.id !== existing); s.bindings.push({ ...payload, id: existing || crypto.randomUUID(), objectId, object: s.objects.find(o => o.id === objectId)! }); write(s)
}
export async function unlinkBinding(id: string) {
  if (!objectMock) { await http.delete(`/api/v1/object-bindings/${id}`); return }
  const s = read(); s.bindings = s.bindings.filter(b => b.id !== id); write(s)
}
