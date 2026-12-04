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

## M12 controlled evidence materials

M12 stores ordinary scene materials separately from the point-cloud conversion
`files` table. The default evidence limit is 50 MiB and can be changed with
`EVIDENCE_MAX_UPLOAD_SIZE_BYTES`.

`POST /api/v1/cases/{caseId}/materials` uses multipart fields `upload`,
`materialCode`, `title`, `category`, `description`, `source`, `materialDate`,
`initialObjectId`, and `relationNote`. The last five are optional; an empty
`materialDate` or `initialObjectId` is treated as null. Non-empty dates use
`YYYY-MM-DD`. Uploading with `initialObjectId` creates the material and object
link in one database transaction. Validation or database failure removes only
the newly written controlled file.

Supported formats are PDF, JPEG, PNG, DOCX, and XLSX. The server streams the
upload while hashing, ignores the claimed client MIME, and validates both the
extension and file structure. OOXML validation inspects the ZIP directory and
main package content type without extracting files, with limits on entry count,
expanded size, entry size, and compression ratio.

Content is never exposed as a static URL. An authorized administrator requests
`GET /api/v1/materials/{materialId}/content` with the normal Bearer token on
every access. PDF/images use `inline`; DOCX/XLSX use `attachment`. Responses set
`nosniff` and `private, no-store`. Archived materials remain readable and
downloadable for audit history, while all metadata and link mutations return
409. Material/object link lists are paginated and never expose `storage_key`.
# M13.1 对象关系

场景对象档案新增人工、有方向的关系，类型为 `ASSOCIATED / OWNERSHIP / CONTAINS / CONTACT / OTHER`。这是使用者的整理记录，不由算法推断责任或事实。关系属于案例，不随点云转换复制；对象的版本空间绑定沿用 M11。

- `GET /api/v1/cases/{caseId}/object-relations`：`objectId` 查入向和出向关系；支持 `keyword / relationType / offset / limit`。返回 `{ items, total, access }`。
- `POST /api/v1/cases/{caseId}/object-relations`：`sourceObjectId / targetObjectId / relationType / description / materialIds`，成功 201。
- `PUT /api/v1/object-relations/{id}`：只更新类型、说明和支撑材料，不能重定向端点。
- `DELETE /api/v1/object-relations/{id}`：解除关系，不删除对象、材料或对象材料关联。

同案例两个不同活动对象才可创建关系；同方向同类型唯一，反向关系独立。跨案例对象/材料、自关联、重复材料 ID 返回 422；重复关系、归档对象写入、新增归档支撑材料返回 409。关系更新允许保留已归档支撑材料作为历史。OWNER/EDIT 可写，READ 只读，非授权管理员、教师和学生 403。每次请求重新鉴权，审计事件为 `OBJECT_RELATION_CREATED / UPDATED / DELETED`（完整前缀均为 `OBJECT_RELATION_`）。

迁移 `202612040017` 基于 `202611270016`，新增 `object_relations / object_relation_materials`；支持升级、降级。支撑材料通过 M12 的 Bearer 内容接口读取，不返回服务器路径。

前端入口：对象工作台选择档案后，在“对象关系”区域创建、筛选、编辑、解除关系，并查看支撑材料。模拟模式明确禁用关系写入。档案模板、自定义字段、全场景关系图及证据包导出不在 M13.1 范围。

验证：Linux 后端全量 137 项通过，新增 M13.1 专项 5 项通过；前端回归 14 项通过。真实 PostgreSQL 已升级至 0017，浏览器完成单次创建、支撑材料、刷新恢复、编辑、解除持久化及 390px 检查，pageerror 为零。验收使用合成点云对象及演示材料。
