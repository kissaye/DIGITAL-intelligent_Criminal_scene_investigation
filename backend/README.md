# Backend notes

## M11 scene objects and spatial bindings

M11 reuses `cases` as the scene container. Object records are stored in
`scene_objects`; version-specific POINT/BOX placements are stored separately in
`object_spatial_bindings`. Deleting a binding never deletes its object, and
archiving an object preserves all historical bindings.

Coordinates are the unchanged Potree Viewer world coordinates used by the
existing measurement APIs. The source data may not declare a unit, so the API
reports `coordinateUnit: "UNKNOWN"` and must not label values as metres unless
the case has separately established that unit. BOX rotations are radians.

`viewerState` is deliberately limited to a camera snapshot containing only
`position`, `target`, and `up`, each with finite numeric `x/y/z`. Paths, URLs,
tokens, and unknown properties are rejected.

### Case-level administrator access

The case creator is the implicit `OWNER`. An owner can grant another active
administrator `READ` or `EDIT` using `/api/v1/cases/{caseId}/admin-access`.
There is no implicit cross-administrator visibility. The same access service is
used by object APIs, bindings, administrator viewer configuration, viewer asset
requests, and new plane-analysis requests. Student teaching assets retain their
existing task/assignment/teaching-copy authorization path.

The object list always reports the requesting administrator's current access,
including for an empty or filtered-out page:

```json
{
  "items": [],
  "total": 0,
  "access": {
    "permission": "READ",
    "canEdit": false,
    "canManageAccess": false
  }
}
```

`OWNER` maps to `canEdit=true/canManageAccess=true`, `EDIT` maps to
`true/false`, and `READ` maps to `false/false`. This is informational UI state;
every write endpoint independently enforces current server-side access.

Administrator viewer configuration declares:

```json
{
  "objectOverlayPolicy": {
    "coordinateUnit": "UNKNOWN",
    "whenHidePreviewActive": "DISABLE_OVERLAY"
  }
}
```

This is the conservative M11 rule: an administrator client previewing forced
HIDE rules must disable object overlays. Object records and bindings are never
returned by student or teacher endpoints.

### Atomic creation

`POST /api/v1/cases/{caseId}/objects-with-binding` accepts an `object` and a
`binding` object. Both rows and their audit entries commit in one transaction;
invalid versions, cross-case versions, or uniqueness conflicts leave no object
record behind.
