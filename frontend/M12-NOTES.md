# M12 前端联调说明

## 真实模式

```powershell
$env:VITE_API_BASE_URL=''
$env:VITE_USE_MOCK='false'
npm run dev
```

开发环境继续通过 Vite 的同源 `/api` 代理访问后端。材料内容由现有 Axios 客户端以 Bearer Token 请求 Blob；Token 不写入预览或下载 URL。

## 已对齐契约

- 材料列表保留服务端 `access`，权限缺失或异常时默认只读。
- 上传使用 `upload`、`materialCode`、`title`、`category`、`description`、`source`、`materialDate`、`initialObjectId`、`relationNote` 九个 multipart 字段。
- 从对象档案上传时使用 `initialObjectId` 原子上传并关联，不拆分成两次写请求。
- 材料说明与对象关联说明分别使用材料更新和关联更新接口。
- PDF、JPEG、PNG 使用受控 Blob URL 预览；DOCX、XLSX 只下载。关闭、切换和卸载时撤销临时 URL。
- 归档材料保持可查看、预览、下载和查询历史关联，但不允许编辑或改变关联。

## Mock 与验收边界

Mock 模式标注为“模拟材料库”，数据只用于演示页面闭环，不代表真实文件持久化或服务端签名校验已通过。`tests/evidence.browser.cjs` 使用 Mock 与 HTTP 夹具验证 UI 行为，不能替代真实后端的上传、下载、权限与对象关联验收。

真实联调仍需使用后端允许的 PDF/JPEG/PNG/DOCX/XLSX 文件，分别验证存储、签名识别、Content-Disposition 文件名、跨对象关联持久化及权限撤销后的内容请求。

## 2026-12-04 集成验收

- 修复全部类别/全部状态筛选发送空字符串导致真实接口 422 的问题；未选择的枚举筛选不传递。
- 对象切换、材料详情切换增加请求代次校验，避免旧请求覆盖当前对象内容。
- Linux 后端全量回归 132 passed；前端自动化 12 passed；真实模式 Docker 前端构建通过。
- 真实 PostgreSQL/API/浏览器完成 PNG 上传 201、SHA-256 核对、图片解码预览、下载字节一致性及中文 Content-Disposition。
- 未登录读取内容 401，教师读取材料列表/内容 403，伪装 PNG 上传 400。
- 同材料关联两个对象、单处解除不影响另一处、刷新恢复、反向对象深链、390px 无横向溢出通过。浏览器 pageerror 为零。
- 原子上传并关联 201，重新查询对象材料确认持久化。
- 使用合成演示材料，未使用真实现场隐私材料。PDF/JPEG/DOCX/XLSX 逐格式真实浏览器操作、真实撤权中的预览操作仍待补充，不能以夹具测试替代。
- 本轮未实现材料导出或司法存证。
