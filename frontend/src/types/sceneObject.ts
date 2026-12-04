import type { Point3D } from './viewer'

export const objectTypes = { PERSON: '人员', VEHICLE: '车辆', ITEM: '物品', EQUIPMENT: '设备', STRUCTURE: '构件', REGION: '区域', OTHER: '其他' } as const
export type ObjectType = keyof typeof objectTypes
export type ObjectGeometry = { type: 'POINT'; position: Point3D } | { type: 'BOX'; center: Point3D; size: Point3D; rotation: Point3D }
export interface ObjectFields { objectCode: string; name: string; objectType: ObjectType; description: string; profile?:Record<string,string>; tags?:string[] }
export interface ObjectProfileTemplate { objectType:ObjectType;fields:Array<{key:string;label:string;maxLength:number}> }
export interface ObjectProfileTemplates { schemaVersion:number;maxTags:number;maxTagLength:number;templates:ObjectProfileTemplate[] }
export interface SceneObject extends ObjectFields { id: string; caseId: string; status: 'ACTIVE' | 'ARCHIVED'; bindingCount: number }
export interface ObjectViewerState { camera: { position: Point3D; target: Point3D; up: Point3D } }
export interface ObjectBinding { id: string; objectId: string; caseVersionId: string; geometry: ObjectGeometry; viewerState: ObjectViewerState | null; object: Pick<SceneObject, 'id' | 'objectCode' | 'name' | 'objectType' | 'status'> }
export interface ObjectAccess { permission: 'OWNER' | 'EDIT' | 'READ'; canEdit: boolean; canManageAccess: boolean }
export interface ObjectPage { items: SceneObject[]; total: number; access: ObjectAccess | null }
