import type { ObjectAccess, ObjectType } from './sceneObject'

export const materialCategories = { PHOTO: '照片', REPORT: '报告', IDENTIFICATION: '鉴定材料', STATEMENT: '陈述与文书', OTHER: '其他' } as const
export type MaterialCategory = keyof typeof materialCategories
export type MaterialStatus = 'ACTIVE' | 'ARCHIVED'

export interface MaterialSummary {
  id: string
  materialCode: string
  title: string
  category: MaterialCategory
  status: MaterialStatus
  originalName: string
  contentType: string
  sizeBytes: number
  materialDate: string | null
}
export interface EvidenceMaterial extends MaterialSummary {
  caseId: string
  description: string
  source: string
  sha256: string
  objectCount: number
  uploadedById: number
  createdAt: string
  updatedAt: string
}
export interface MaterialListPage { items: EvidenceMaterial[]; total: number; access: ObjectAccess | null }
export interface ObjectMaterialLink { linkId: string; relationNote: string; linkedAt: string; material: MaterialSummary }
export interface MaterialObjectLink { linkId: string; relationNote: string; linkedAt: string; object: { id: string; objectCode: string; name: string; objectType: ObjectType; status: 'ACTIVE'|'ARCHIVED' } }
export interface LinkPage<T> { items: T[]; total: number }
export interface UploadResult { material: EvidenceMaterial; initialLink: ObjectMaterialLink | null }
export interface MaterialUpdate { title: string; category: MaterialCategory; description: string; source: string; materialDate: string | null }
export interface MaterialUploadFields extends MaterialUpdate { materialCode: string; initialObjectId: string | null; relationNote: string }
export interface MaterialContent { blob: Blob; filename: string; contentType: string }
