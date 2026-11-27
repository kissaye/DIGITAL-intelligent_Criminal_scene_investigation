# M11 对象工作台

工作目录为 `声纹-m11-frontend`，分支 `feature/m11-scene-objects-frontend`，基于 `dff7eed`。仅修改 frontend。

## 文件清单

新增：
- src/views/SceneObjectsView.vue
- src/types/sceneObject.ts
- src/api/sceneObjects.ts
- public/scene-objects.js
- tests/scene-objects.test.cjs
- tests/scene-objects.browser.cjs
- M11-NOTES.md

修改：
- src/router/index.ts
- src/components/PotreeFrame.vue
- src/views/CaseDetailView.vue
- src/views/CaseViewerView.vue
- public/potree-viewer.html

## 入口与流程

管理员案例详情 / Viewer → 对象建档 → `/admin/cases/:caseId/objects?versionId=...`。
版本通过案例版本谱系核对归属，仅 READY / PUBLISHED 可打开。

左侧按关键词、类型、活动 / 归档状态筛选并分页。列表与点云标注双向选中，右侧查看档案和当前版本绑定。移动端通过顶部“对象列表”“档案”按钮切换面板；再次点击收起面板。

点位与包围框建档使用原子接口；单独建档不发送 binding。编号创建后不可修改。解除绑定保留档案，归档后只读。材料、关联关系与导出仅显示后续模块说明。

## 已核对的实际后端契约

读取来源：独立 `声纹-m11-backend` 的 scene_objects.py、scene_object.py、case_access.py、viewer.py。

- 对象查询使用 keyword / objectType / status / offset / limit，data 为 `{items,total}`。
- 当前版本绑定查询 data 直接为数组。
- 原子创建 POST 返回 `{object,binding}`；单独创建、更新和归档返回完整档案。
- 创建仅发送 objectCode / name / objectType / description；更新不发送 objectCode。
- 绑定创建仅发送 caseVersionId / geometry / viewerState；更新不发送 caseVersionId。
- viewerState 允许 null；本轮统一发送 null，避免上传未验证的 Potree 相机结构。
- POINT 和 BOX 坐标通过白名单转为普通 JSON；BOX 尺寸大于 1e-6、不超过 1000000，旋转为弧度。
- 解除绑定 DELETE 返回空 data，不解析为档案。
- 坐标单位 UNKNOWN，不显示米。

### 对象权限

对象列表响应完整保留 `{items,total,access}`。前端只采用服务端返回的 `access.permission / canEdit / canManageAccess`，不依据 ADMIN 角色、用户名、创建者或本地缓存推断权限。

- OWNER、EDIT 且 `canEdit=true`：可建档、编辑、绑定、解除绑定和归档；归档档案仍保持只读。
- READ：可查询、选择、查看档案和定位；不显示写入口。
- 权限未知、字段缺失或字段内部矛盾：默认只读。
- 搜索、分页、刷新和空结果响应都会更新权限，空结果不会清除有效权限。
- 写请求收到 403 后立即锁定编辑，不重试写入；表单和完成的几何保持，随后重新查询列表权限。

`canManageAccess` 已保留在类型和状态中。本轮按范围未扩展成员授权管理界面。

## Viewer 与遮挡

新增独立 scene-objects.js，使用本地 Potree / Three.js，不引入 CDN。点位使用官方点云拾取并转换到原始坐标；BOX 使用 volumeTool.startInsertion。叠加坐标结合 pointcloud.matrixWorld 与 pcoGeometry.offset，保存坐标不包含渲染偏移。

对象图形不加入点云拾取集合；通过独立射线检测与可点击编号标签选中。更新列表替换旧图形、标签和选择监听器，并释放几何与材质。版本切换重新加载。定位只接受当前可见绑定 ID。

桥接双向校验 origin、source window、source/type、几何结构和当前绑定集合。检测到 Viewer 配置中的遮挡规则时，保守禁用全部对象图形、名称、框与定位；不提供关闭遮挡入口。该保护不依赖写接口返回 403。

## 验证

```powershell
npm ci
$env:VITE_USE_MOCK='true'
npm run dev
node --test tests/two-point-measurement.test.cjs tests/polygon-measurement.test.cjs tests/profile-measurement.test.cjs tests/volume-measurement.test.cjs tests/scene-objects.test.cjs
$env:VITE_USE_MOCK='true'; npm run build
$env:VITE_USE_MOCK='false'; npm run build
git diff --check
```

浏览器脚本 `tests/scene-objects.browser.cjs` 需要临时安装 Playwright（无须修改 package.json），Mock 开发服务 5199、真实构建预览 5201、Edge CDP 9225。脚本创建独立浏览器上下文，使用模拟数据和 HTTP 夹具；默认截图与断言输出到 `frontend/tmp/m11-evidence/`（已被仓库 tmp 规则忽略）。测试不是实际点云证据。

本次权限浏览器验收使用 HTTP 夹具，已覆盖 OWNER、EDIT、READ、空结果、权限字段缺失、写入时 403 撤权、HIDE 禁用叠加和版本不匹配。程序异常为零。

本机后端 8000 未参与本次联调；独立工作目录缺少未跟踪的离线 Potree vendor 资源，浏览器控制台仍有对应的静态资源 404。因此真实空间坐标、BOX 旋转、实际定位和点击命中、后端持久化、真实授权撤销及真实 HIDE 空间联调尚未通过验收。程序异常与缺失静态资源错误分别记录，不能将前者为空描述为控制台完全无错误。

总控需配置现有离线 Potree 资源、启动后端、补齐权限契约，再用合成 LAS/LAZ 验证真实创建、绑定、刷新、选择和定位。
