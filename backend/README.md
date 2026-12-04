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

## M13.2 分类档案与整理标签

- `GET /api/v1/cases/{caseId}/object-profile-templates` 返回 `schemaVersion / maxTags / maxTagLength / templates`。模板按 `objectType` 列出 `fields: [{ key, label, maxLength }]`，复用场景 READ 权限。
- PERSON、VEHICLE、ITEM、EQUIPMENT、STRUCTURE、REGION、OTHER 七类预置字段，均选填。档案创建、更新、原子建档绑定和详情返回增加 `profile`（文本字典）、`tags`（字符串列表）及只读 `profileSchemaVersion: 1`。
- 字段只接受本类型预置键，每值最多 500 字；不接受嵌套对象、数字或布尔。标签最多 10 个，每个 1–32 字，去首尾空白并去重；不写入审计明文。
- 列表 `keyword` 搜索编号、名称、描述、档案值和标签；`tag` 按完整标签筛选。`sort` 可为 `created_desc / updated_desc / code_asc / name_asc`，支持既有类型、状态、分页筛选；排序用固定白名单。
- 更新省略 profile/tags 时保留原值，明确传 `{}` / `[]` 才清空；显式 null 返回 422。切换对象类型时若旧字段不适用，返回 422，不能静默丢弃；前端列出保留字段，并提供确认清理操作。
- OWNER/EDIT 可编辑，READ 与归档档案只读；撤权实时生效。使用既有 SCENE_OBJECT_CREATED/UPDATED 审计，不记录字段值、标签或坐标。材料、对象关系、版本空间绑定保持独立。
- 迁移 `202612040018` 基于 `202612040017`，增加 scene_objects.profile 和 scene_object_tags；旧档案获得空 profile 和空标签，不改变原有名称、描述和绑定。
- 模板为第一版预置结构，不是自定义表单设计器；不提供自动身份识别或自动事实推断。Mock 仅演示标签，分类字段使用真实服务端模板。

验证：后端全量 143 passed，M13.2 定向 5 passed（含旧档案升级/降级/再升级保留）；前端 15 passed，Mock/真实模式构建通过。真实 PostgreSQL revision 为 202612040018。浏览器验证建档与字段保存、回车添加标签不提交、刷新恢复、字段编辑、中文字段与完整标签联合查询、编号排序、切换类型保留与 422、390px 无横向溢出，pageerror 为零；使用合成点云和演示档案。
