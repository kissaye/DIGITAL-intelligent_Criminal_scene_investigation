import type { ObjectAccess } from '@/types/sceneObject'

/** Missing or inconsistent permissions must never grant editing. */
export function normalizeObjectAccess(value: unknown): ObjectAccess | null {
  if (!value || typeof value !== 'object') return null
  const access = value as Record<string, unknown>
  if (!['OWNER', 'EDIT', 'READ'].includes(String(access.permission))) return null
  if (typeof access.canEdit !== 'boolean' || typeof access.canManageAccess !== 'boolean') return null
  if (access.canEdit !== (access.permission !== 'READ') || access.canManageAccess !== (access.permission === 'OWNER')) return null
  return { permission: access.permission as ObjectAccess['permission'], canEdit: access.canEdit, canManageAccess: access.canManageAccess }
}
