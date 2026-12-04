import http, { responseData } from './http'
import type { ObjectAccess, SceneObject } from '@/types/sceneObject'
import type { MaterialSummary } from '@/types/evidence'

export const relationTypes = { ASSOCIATED:'相关', OWNERSHIP:'持有／所属', CONTAINS:'包含', CONTACT:'接触', OTHER:'其他' } as const
export type RelationType = keyof typeof relationTypes
type Summary = Pick<SceneObject, 'id'|'objectCode'|'name'|'objectType'|'status'>
export interface ObjectRelation {
  id:string;caseId:string;source:Summary;target:Summary;relationType:RelationType;description:string;
  materials:MaterialSummary[];createdAt:string;updatedAt:string
}
export interface RelationFields { relationType:RelationType;description:string;materialIds:string[] }
export interface RelationCreate extends RelationFields { sourceObjectId:string;targetObjectId:string }
export const relationMock = import.meta.env.VITE_USE_MOCK !== 'false'
export async function listRelations(caseId:string, objectId:string, keyword='', relationType='', offset=0) {
  if(relationMock)return {items:[] as ObjectRelation[],total:0,access:null as ObjectAccess|null}
  return responseData<{items:ObjectRelation[];total:number;access:ObjectAccess}>(await http.get(`/api/v1/cases/${caseId}/object-relations`, {params:{objectId,keyword,relationType:relationType||undefined,offset,limit:10}}))
}
export const relationFields = (fields:RelationFields):RelationFields => ({relationType:fields.relationType,description:fields.description,materialIds:[...fields.materialIds]})
export async function createRelation(caseId:string, fields:RelationCreate) {
  if(relationMock)throw new Error('模拟模式不写入对象关系')
  return responseData<ObjectRelation>(await http.post(`/api/v1/cases/${caseId}/object-relations`,{sourceObjectId:fields.sourceObjectId,targetObjectId:fields.targetObjectId,...relationFields(fields)}))
}
export async function updateRelation(id:string,fields:RelationFields) {
  if(relationMock)throw new Error('模拟模式不写入对象关系')
  return responseData<ObjectRelation>(await http.put(`/api/v1/object-relations/${id}`,relationFields(fields)))
}
export async function deleteRelation(id:string) {
  if(relationMock)throw new Error('模拟模式不写入对象关系')
  await http.delete(`/api/v1/object-relations/${id}`)
}
