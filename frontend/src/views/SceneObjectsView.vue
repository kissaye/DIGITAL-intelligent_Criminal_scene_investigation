<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import axios from 'axios'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import PotreeFrame from '@/components/PotreeFrame.vue'
import ObjectMaterialsPanel from '@/components/ObjectMaterialsPanel.vue'
import ObjectRelationsPanel from '@/components/ObjectRelationsPanel.vue'
import ObjectProfileEditor from '@/components/ObjectProfileEditor.vue'
import { getCase } from '@/api/cases'
import { getVersionLineage } from '@/api/publication'
import http, { responseData } from '@/api/http'
import * as api from '@/api/sceneObjects'
import { normalizeObjectAccess } from '@/utils/objectAccess'
import type { ObjectAccess } from '@/types/sceneObject'
import { objectTypes, type ObjectBinding, type ObjectFields, type ObjectGeometry, type SceneObject } from '@/types/sceneObject'

const route = useRoute(), router = useRouter()
const caseId = computed(() => String(route.params.caseId))
const versionId = computed(() => typeof route.query.versionId === 'string' ? route.query.versionId : '')
const frame = ref<InstanceType<typeof PotreeFrame>>()
const title = ref('对象工作台'), manifest = ref(''), ready = ref(false), failure = ref(''), busy = ref(false)
const keyword = ref(''), type = ref(''), status = ref('ACTIVE'), page = ref(1), total = ref(0)
const tagFilter=ref(''), sortOrder=ref('created_desc')
const objects = ref<SceneObject[]>([]), bindings = ref<ObjectBinding[]>([]), selected = ref<SceneObject>()
const pane = ref<'list' | 'record' | ''>(''), hideBlocked = ref(false)
const masks = ref<Array<{ id:string; type:'HIDE'; title:string; range:{min:[number,number,number];max:[number,number,number]}; enforced:boolean }>>([])
const access = ref<ObjectAccess | null>(null)
const accessNote = ref('正在确认权限，编辑暂不可用。')
const accessDenied = ref(false)
const editable = computed(() => access.value?.canEdit === true && !accessDenied.value)
const writable = computed(() => editable.value && selected.value?.status === 'ACTIVE')
const geometry = ref<ObjectGeometry>(), dialog = ref(false), bindingOnly = ref(false)
const drawing = ref<'point'|'box'>()
const dialogElement = computed(() => document.querySelector('.el-dialog'))
const fields = ref<ObjectFields>({ objectCode: '', name: '', objectType: 'ITEM', description: '' })
const currentBinding = computed(() => bindings.value.find(b => b.objectId === selected.value?.id))
const overlayBlocked = computed(() => hideBlocked.value || accessDenied.value)
const visibleBindings = computed(() => overlayBlocked.value ? [] : bindings.value.filter(b => b.object.status === 'ACTIVE' && objects.value.some(o => o.id === b.objectId)))
let generation = 0, searchTimer: ReturnType<typeof setTimeout> | undefined
let listRequest = 0, selectionRequest = 0
function errorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    const body = error.response?.data
    const reason = body?.message || body?.detail || body?.details
    if (typeof reason === 'string' && /[\u4e00-\u9fff]/.test(reason)) return reason
    if (error.response?.status === 409) return '对象编号或当前版本绑定重复，或档案已归档。请检查后重试；输入已保留。'
    if (error.response?.status === 422) return '字段或空间坐标不符合接口要求，请检查编号、名称与尺寸；输入已保留。'
    if (error.response?.status === 403) return '无权访问或修改此案例对象，请联系案例所有者。'
    if (error.response?.status === 404) return '对象、绑定或版本不存在，请重新加载。'
    return '网络请求失败，请检查服务连接；输入已保留。'
  }
  return error instanceof Error ? error.message : '操作失败，请检查网络后重试'
}
async function loadList() {
  const token = generation
  const request = ++listRequest
  access.value = null
  accessNote.value = '正在确认权限，编辑暂不可用。'
  try {
    const result = await api.listObjects(caseId.value, { keyword: keyword.value, objectType: type.value, status: status.value, tag:tagFilter.value.trim()||undefined, sort:sortOrder.value, offset: (page.value - 1) * 20, limit: 20 })
    if (token !== generation || request !== listRequest) return
    access.value = normalizeObjectAccess(result.access)
    accessDenied.value = false
    accessNote.value = !access.value ? '未收到有效权限信息，当前只读。' : access.value.canEdit ? '' : '只读权限：可查看档案和定位，不可修改。'
    objects.value = result.items; total.value = result.total
  } catch (error) {
    if (token !== generation || request !== listRequest) return
    access.value = null
    accessDenied.value = axios.isAxiosError(error) && error.response?.status === 403
    accessNote.value = accessDenied.value ? '无权访问此案例，授权可能已撤销。未保存内容仍保留。' : '权限查询失败，当前只读；未保存内容仍保留。'
    if (accessDenied.value) { objects.value = []; total.value = 0 }
    throw error
  }
}
async function writeError(error: unknown) {
  if (!axios.isAxiosError(error) || error.response?.status !== 403) { ElMessage.error(errorMessage(error)); return }
  // Invalidate any list response started before revocation. Never retry the write.
  listRequest++; access.value = null; accessDenied.value = true
  // Keep the completed geometry and form contents so the user can recover work.
  drawing.value = undefined
  accessNote.value = '编辑权限可能已变化，已锁定编辑。未保存内容仍保留，请确认权限后再操作。'
  ElMessage.error(accessNote.value)
  try {
    await loadList()
    if (!editable.value) accessNote.value = '编辑权限可能已变化，已锁定编辑。未保存内容仍保留，请确认权限后再操作。'
  } catch { /* Remain locked; the original form is untouched. */ }
}
async function refresh() { const token=generation; await Promise.all([loadList(), api.listBindings(versionId.value).then(value => { if(token===generation)bindings.value = value })]) }
async function initialize() {
  const token = ++generation
  access.value = null; accessDenied.value = false; accessNote.value = '正在确认权限，编辑暂不可用。'
  ready.value = false; failure.value = ''; objects.value = []; bindings.value = []; selected.value = undefined; cancel()
  try {
    const record = await getCase(caseId.value)
    if (!versionId.value) throw new Error('请从案例详情选择一个版本后进入')
    const versions = api.objectMock ? [record.latestVersion] : await getVersionLineage(caseId.value)
    const version = versions.find(v => v?.id === versionId.value)
    if (!version) throw new Error('当前版本不属于此案例，已停止加载')
    if (!['READY', 'PUBLISHED'].includes(version.status)) throw new Error('仅就绪或已发布版本可打开对象工作台')
    const config = api.objectMock ? { manifestUrl: '', forcedDesensitizationRules: [], objectOverlayPolicy: { whenHidePreviewActive: 'DISABLE_OVERLAY' } } : responseData<{ manifestUrl: string; forcedDesensitizationRules: Array<{id:string;mode:string;title:string;geometry:{type:string;min:[number,number,number];max:[number,number,number]};enforced?:boolean}>; objectOverlayPolicy: { whenHidePreviewActive: string } }>(await http.get(`/api/v1/case-versions/${versionId.value}/viewer-config`))
    if (token !== generation) return
    title.value = record.teachingTitle
    manifest.value = config.manifestUrl
    // Fail closed: never reveal names or geometry while an applied HIDE preview may be active.
    hideBlocked.value = config.forcedDesensitizationRules.length > 0
    masks.value = config.forcedDesensitizationRules.filter(r=>r.mode==='HIDE'&&r.geometry?.type==='BOX').map(r=>({id:r.id,type:'HIDE',title:r.title,range:{min:r.geometry.min,max:r.geometry.max},enforced:r.enforced===true}))
    await refresh()
    const deepObjectId=typeof route.query.objectId==='string'?route.query.objectId:''
    if(deepObjectId&&token===generation){
      try{const item=await api.getObject(deepObjectId);if(item.caseId!==caseId.value)throw new Error('对象不属于当前案例，已拒绝深链接选择');selected.value=item;pane.value='record'}
      catch(error){ElMessage.error(error instanceof Error?error.message:'对象深链接无效');const query={...route.query};delete query.objectId;router.replace({query})}
    }
    if (token === generation) ready.value = true
  } catch (error) { if (token === generation) failure.value = errorMessage(error) }
}
async function select(id: string) {
  if (busy.value) return
  const token=generation,request=++selectionRequest
  try { const item=await api.getObject(id);if(token===generation&&request===selectionRequest){selected.value=item;pane.value='record'} } catch (error) { ElMessage.error(errorMessage(error)) }
}
function cancel() { if (busy.value) return; drawing.value=undefined; frame.value?.sceneObjectAction('cancel'); geometry.value = undefined; dialog.value = false }
function start(mode: 'point' | 'box' | 'record', existing = false) {
  if (!editable.value || (existing && !writable.value) || busy.value || (overlayBlocked.value && mode!=='record')) return
  cancel(); bindingOnly.value = existing
  fields.value = existing && selected.value ? { ...selected.value } : { objectCode: '', name: '', objectType: 'ITEM', description: '' }
  if (mode === 'record') dialog.value = true
  else { drawing.value=mode; frame.value?.sceneObjectAction(`draw-${mode}`) }
}
function drawn(value: ObjectGeometry) {
  if (!drawing.value || busy.value || !editable.value || hideBlocked.value) return
  if ((drawing.value==='point') !== (value.type==='POINT')) return
  drawing.value=undefined; geometry.value = value; dialog.value = true
  frame.value?.sceneObjectAction('preview',{geometry:value})
}
function success(message:string) { ElMessage.closeAll(); ElMessage.success(message) }
async function save() {
  if (busy.value || !editable.value || (bindingOnly.value && !writable.value)) return
  if (!bindingOnly.value && (!fields.value.objectCode.trim() || !fields.value.name.trim())) { ElMessage.warning('请填写对象编号和名称'); return }
  busy.value = true
  try {
    let item = selected.value
    if (bindingOnly.value && item && geometry.value) await api.saveBinding(item.id, versionId.value, geometry.value, currentBinding.value?.id)
    else item = await api.createObject(caseId.value, fields.value, geometry.value, versionId.value)
    await refresh(); if (item) selected.value = await api.getObject(item.id)
    frame.value?.sceneObjectAction('cancel'); dialog.value = false; geometry.value = undefined; pane.value = 'record'
    success('对象档案已保存')
  } catch (error) { await writeError(error) } finally { busy.value = false }
}
async function change(action: 'edit' | 'archive' | 'unlink') {
  if (!selected.value || busy.value || !writable.value) return
  if (action !== 'edit') {
    try { await ElMessageBox.confirm(action === 'archive' ? '归档后档案只读，并从活动叠加层移除。是否继续？' : '解除当前版本的空间绑定，档案仍保留。是否继续？', '确认操作', { confirmButtonText: '确认', cancelButtonText: '取消', type: 'warning' }) } catch { return }
  }
  if (busy.value || !writable.value) return
  busy.value = true
  try {
    if (action === 'unlink' && currentBinding.value) await api.unlinkBinding(currentBinding.value.id)
    else selected.value = await api.updateObject(selected.value, action === 'archive')
    await refresh(); success('操作已完成')
  } catch (error) { await writeError(error) } finally { busy.value = false }
}
function locate() { if (!overlayBlocked.value && currentBinding.value) frame.value?.sceneObjectAction('locate', { id: currentBinding.value.id }) }
async function materialForbidden(){listRequest++;access.value=null;accessDenied.value=true;accessNote.value='编辑权限可能已变化，材料写操作已锁定。';try{await loadList()}catch{/* 保持只读 */}}
watch([visibleBindings, () => selected.value?.id], () => frame.value?.sceneObjectAction('set', { bindings: visibleBindings.value, selected: currentBinding.value?.id || '', blocked: overlayBlocked.value }), { deep: true })
function sync() { frame.value?.sceneObjectAction('set', { bindings: visibleBindings.value, selected: currentBinding.value?.id || '', blocked: overlayBlocked.value }) }
watch(editable, canEdit => { if (!canEdit && drawing.value) { drawing.value=undefined; frame.value?.sceneObjectAction('cancel') } })
watch([caseId, versionId], initialize, { immediate: true })
watch([keyword, type, status,tagFilter,sortOrder], () => { page.value = 1; clearTimeout(searchTimer); searchTimer = setTimeout(() => loadList().catch(e => ElMessage.error(errorMessage(e))), 300) })
watch(page, () => loadList().catch(e => ElMessage.error(errorMessage(e))))
watch(geometry, value => { if (value) frame.value?.sceneObjectAction('preview', { geometry: value }) }, { deep: true })
onBeforeUnmount(() => { generation++; clearTimeout(searchTimer); frame.value?.sceneObjectAction('clear') })
</script>

<template>
  <main class="objects-workspace">
    <PotreeFrame v-if="ready" ref="frame" :manifest-url="manifest" :mock="api.objectMock" :masks="masks" :hide-preview="true" @loaded="sync" @error="failure=$event" @object-drawn="drawn" @object-selected="id=>{const b=bindings.find(v=>v.id===id);if(b)select(b.objectId)}" />
    <header class="objects-top"><el-button @click="router.push(`/admin/cases/${caseId}?versionId=${versionId}`)">返回案例</el-button><div><strong>{{ title }}</strong><small>当前版本 {{ versionId }}</small></div><el-tag v-if="access" effect="dark" :type="access.permission==='READ'?'info':'success'">{{access.permission}} · {{access.canEdit?'可编辑':'只读'}}</el-tag><el-button @click="router.push(`/admin/cases/${caseId}/materials?versionId=${versionId}`)">材料库</el-button><el-button v-if="editable" :disabled="busy||overlayBlocked||!ready" @click="start('point')">点位建档</el-button><el-button v-if="editable" :disabled="busy||overlayBlocked||!ready" @click="start('box')">框选建档</el-button><el-button @click="frame?.resetView()">复位</el-button><el-button class="mobile-toggle" @click="pane=pane==='list'?'':'list'">对象列表</el-button><el-button class="mobile-toggle" @click="pane=pane==='record'?'':'record'">档案</el-button></header>
    <div class="objects-notices"><p v-if="api.objectMock">模拟对象工作台 · 示例坐标不是实际点云拾取结果</p><p v-if="accessNote" role="status">{{accessNote}}</p><p v-if="hideBlocked" role="alert">遮挡预览启用：对象标记、名称、框和定位已禁用，避免暴露隐藏内容。</p><p v-if="failure" role="alert">{{ failure }} <el-button @click="initialize">重新加载</el-button></p></div>
<aside class="objects-panel objects-list" :class="{ 'mobile-open':pane==='list' }"><h2>场景对象</h2><el-button v-if="editable" :disabled="busy||!ready" @click="start('record')">单独建立档案</el-button><el-input v-model="keyword" placeholder="搜索编号、名称、档案字段或标签" clearable aria-label="搜索对象"/><el-select v-model="type" placeholder="全部类型" clearable><el-option v-for="(label,key) in objectTypes" :key="key" :label="label" :value="key"/></el-select><el-select v-model="status" aria-label="档案状态"><el-option label="活动档案" value="ACTIVE"/><el-option label="已归档" value="ARCHIVED"/></el-select><el-input v-model="tagFilter" placeholder="按完整标签筛选" clearable aria-label="按标签筛选"/><el-select v-model="sortOrder" aria-label="档案排序"><el-option value="created_desc" label="最近创建"/><el-option value="updated_desc" label="最近更新"/><el-option value="code_asc" label="按编号排序"/><el-option value="name_asc" label="按名称排序"/></el-select><p v-if="!objects.length">暂无符合条件的对象</p><button v-for="item in objects" :key="item.id" class="object-row" :class="{selected:selected?.id===item.id}" @click="select(item.id)"><small>{{item.objectCode}} · {{objectTypes[item.objectType]}}</small><strong>{{item.name}}</strong><span v-if="item.tags?.length">{{item.tags.join(' · ')}}</span><span>{{bindings.some(b=>b.objectId===item.id)?'当前版本已定位':'当前版本待定位'}}</span></button><el-pagination small layout="prev, pager, next" :total="total" :page-size="20" v-model:current-page="page"/></aside>
<aside class="objects-panel objects-record" :class="{ 'mobile-open':pane==='record' }"><template v-if="selected"><h2>{{selected.objectCode}}</h2><p>{{ selected.status==='ARCHIVED'?'已归档 · 只读':'对象档案' }}</p><el-form label-position="top"><el-form-item label="名称"><el-input v-model="selected.name" :disabled="!writable||busy" maxlength="200"/></el-form-item><el-form-item label="类型"><el-select v-model="selected.objectType" :disabled="!writable||busy"><el-option v-for="(label,key) in objectTypes" :key="key" :label="label" :value="key"/></el-select></el-form-item><el-form-item label="描述"><el-input v-model="selected.description" type="textarea" :disabled="!writable||busy" maxlength="4000"/></el-form-item><ObjectProfileEditor :key="selected.id" :case-id="caseId" :object-type="selected.objectType" v-model:profile="selected.profile" v-model:tags="selected.tags" :disabled="!writable||busy" @forbidden="materialForbidden"/></el-form><el-button v-if="writable" :loading="busy" @click="change('edit')">保存档案</el-button><h3>当前版本空间绑定</h3><pre v-if="currentBinding">{{currentBinding.geometry}}</pre><p v-else>当前版本待定位</p><el-button :disabled="!currentBinding||overlayBlocked" @click="locate">定位</el-button><template v-if="writable"><el-button :disabled="busy||overlayBlocked" @click="start('point',true)">点位绑定</el-button><el-button :disabled="busy||overlayBlocked" @click="start('box',true)">包围框绑定</el-button><el-button v-if="currentBinding" :disabled="busy" @click="change('unlink')">解除绑定</el-button><el-button type="danger" :disabled="busy" @click="change('archive')">归档</el-button></template><ObjectMaterialsPanel :case-id="caseId" :version-id="versionId" :object="selected" :access="access" @forbidden="materialForbidden"/><ObjectRelationsPanel :case-id="caseId" :version-id="versionId" :object="selected" :access="access" @forbidden="materialForbidden" @select="select"/><p class="future">证据合集导出 · 后续模块</p></template><p v-else>从列表或点云标注选择对象，查看档案。</p></aside>
    <el-dialog class="object-record-dialog" top="4vh" v-model="dialog" title="对象建档与空间绑定" @opened="dialogElement?.querySelector('input')?.focus()" width="min(540px,94vw)" :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" @closed="cancel"><el-form label-position="top" @submit.prevent="save"><template v-if="!bindingOnly"><el-form-item label="对象编号"><el-input v-model="fields.objectCode" maxlength="64"/></el-form-item><el-form-item label="名称"><el-input v-model="fields.name" maxlength="200"/></el-form-item><el-form-item label="类型"><el-select v-model="fields.objectType"><el-option v-for="(label,key) in objectTypes" :key="key" :label="label" :value="key"/></el-select></el-form-item><el-form-item label="描述"><el-input v-model="fields.description" type="textarea" maxlength="4000"/></el-form-item><ObjectProfileEditor v-if="dialog" :case-id="caseId" :object-type="fields.objectType" v-model:profile="fields.profile" v-model:tags="fields.tags" :disabled="busy" @forbidden="materialForbidden"/></template><template v-if="geometry"><h3>空间坐标 · 坐标单位未知</h3><template v-for="(value,key) in geometry" :key="key"><div v-if="typeof value==='object'" class="geometry-row"><span>{{key}}</span><label v-for="axis in (['x','y','z'] as const)" :key="axis">{{axis}}<el-input-number v-model="value[axis]" :controls="false" :disabled="busy"/></label></div></template><p v-if="geometry.type==='BOX'">旋转单位为弧度。</p></template><p v-else>当前版本待定位</p><el-button :disabled="busy" @click="cancel">取消</el-button><el-button type="primary" native-type="submit" :loading="busy">保存</el-button></el-form></el-dialog>
  </main>
</template>

<style>
.object-record-dialog .el-dialog__body{max-height:calc(100dvh - 170px);overflow-y:auto}
</style>
<style scoped>
.objects-workspace{height:100dvh;background:#0b0b0f;color:#eee;position:relative;overflow:hidden;--el-fill-color-blank:#202027;--el-bg-color:#202027;--el-text-color-primary:#eee;--el-text-color-regular:#d6d6df;--el-border-color:#41414a;--el-disabled-bg-color:#24242c;--el-disabled-text-color:#b6b6c1;--el-disabled-border-color:#41414a}
.objects-top{position:absolute;top:12px;left:12px;right:12px;display:flex;gap:8px;align-items:center;padding:12px;background:#18181eea;border:1px solid #ffffff15;border-radius:18px;z-index:2;flex-wrap:wrap}.objects-top div{flex:1;min-width:100px}.objects-top small{display:block;font-size:11px;overflow-wrap:anywhere;color:#aaa}.objects-notices{position:absolute;top:105px;left:305px;right:395px;pointer-events:none;font-size:12px;color:#ffcf80}.objects-notices p{background:#18181eea;border-radius:12px;padding:9px;pointer-events:auto}.objects-panel{position:absolute;top:180px;bottom:40px;width:265px;background:#18181ef5;border:1px solid #ffffff18;border-radius:20px;padding:16px;overflow:auto;box-sizing:border-box}.objects-list{left:12px}.objects-record{right:12px;width:355px}.objects-panel h2{font-size:21px}.objects-panel .el-input,.objects-panel .el-select{margin-bottom:12px;width:100%}.object-row{display:flex;flex-direction:column;width:100%;gap:7px;border:1px solid transparent;border-radius:12px;padding:12px;background:transparent;color:#eee;text-align:left;cursor:pointer}.object-row.selected{background:#0071e328;border-color:#408bcb}.object-row span,.object-row small,.future{font-size:12px;color:#a8a8b2}.objects-record pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}.objects-record .el-button{margin:4px}.geometry-row{display:flex;gap:6px;align-items:center;margin-bottom:12px}.geometry-row label{min-width:0;flex:1}.geometry-row .el-input-number{width:100%}.mobile-toggle{display:none}button:focus-visible{outline:2px solid #75b9ff;outline-offset:2px}
@media(max-width:800px){.mobile-toggle{display:inline-flex}.objects-top{gap:4px;padding:8px}.objects-top div{flex-basis:65%}.objects-top .el-button{margin:0;padding:8px}.objects-panel{display:none;top:260px;bottom:35px;width:calc(100% - 24px);left:12px;right:12px}.objects-panel.mobile-open{display:block}.objects-notices{top:150px;left:12px;right:12px}.objects-notices p{margin:5px 0}.geometry-row{flex-wrap:wrap}}
</style>
