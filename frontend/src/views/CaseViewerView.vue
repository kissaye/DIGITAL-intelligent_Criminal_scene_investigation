<script setup lang="ts">
import PlaneAnalysisPanel from '@/components/PlaneAnalysisPanel.vue'
import VolumeEditor from '@/components/VolumeEditor.vue'
import VolumeRecord from '@/components/VolumeRecord.vue'
import {volumePayload,type VolumePayload,type VolumeMeasurement} from '@/types/volume'
import {getVolumes,createVolume,deleteVolume,volumeError} from '@/api/volumes'
import ProfileEditor from '@/components/ProfileEditor.vue'
import ProfileRecordView from '@/components/ProfileRecord.vue'
import type {ProfilePayload,ProfileRecord} from '@/types/profile'
import {getProfiles,createProfile,deleteProfile} from '@/api/profiles'
import AreaEditor from '@/components/AreaEditor.vue'
import AreaRecord from '@/components/AreaRecord.vue'
import type {AreaPayload,AreaMeasurement} from '@/types/area'
import {createArea,getAreas,deleteArea,areaError} from '@/api/areas'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeft, Refresh, Location, Aim, Fold, Expand } from '@element-plus/icons-vue'
import { useRoute, useRouter } from 'vue-router'
import MeasurementDetails from '@/components/MeasurementDetails.vue'
import MeasurementEditor from '@/components/MeasurementEditor.vue'
import type { MeasurementPayload } from '@/types/viewer'
import PotreeFrame from '@/components/PotreeFrame.vue'
import ScrollReveal from '@/components/ScrollReveal.vue'
import { createAnnotation, createMeasurement, deleteMeasurement, getAnnotations, getMeasurements, getViewerConfig } from '@/api/viewer'
import { getCase } from '@/api/cases'
import type { Annotation, Measurement, Point3D } from '@/types/viewer'
const route=useRoute(),router=useRouter(),frame=ref<InstanceType<typeof PotreeFrame>>(),loading=ref(true),error=ref(''),manifestUrl=ref(''),versionId=ref(''),annotations=ref<Annotation[]>([]),measurements=ref<Measurement[]>([]),point=ref<Point3D>({x:0,y:0,z:0}),title=ref(''),forcedMasks=shallowRef<Array<{id:string;type:'HIDE';title:string;range:{min:[number,number,number];max:[number,number,number]};enforced:true}>>([]),mock=import.meta.env.VITE_USE_MOCK!=='false'
const pendingMeasurement = ref<Pick<MeasurementPayload,'startPoint'|'endPoint'>>()
const measurementSaving = ref(false)
const showPlaneAnalysis=ref(typeof route.query.analysisId==='string')
const panelOpen=ref(true),saving=ref(false),forcedCount=computed(()=>forcedMasks.value.length)
async function reload(){[annotations.value,measurements.value]=await Promise.all([getAnnotations(versionId.value),getMeasurements(versionId.value)])}
async function init(){try{const record=await getCase(String(route.params.caseId)),status=record.latestVersion?.status;if(status==='ARCHIVED')throw new Error('该教学版本已归档，不能进入三维工作台。');if(status!=='READY'&&status!=='PUBLISHED')throw new Error('该案例版本尚未就绪或未发布。');versionId.value=record.latestVersion!.id;const config=await getViewerConfig(versionId.value);manifestUrl.value=config.manifestUrl;forcedMasks.value=config.forcedDesensitizationRules.filter(rule=>rule.mode==='HIDE').map(rule=>({id:rule.id,type:'HIDE',title:rule.title,range:{min:rule.geometry.min,max:rule.geometry.max},enforced:true}));await reload()}catch(e){error.value=e instanceof Error?e.message:'工作台初始化失败'}finally{loading.value=false}}
async function savePoint(){if(saving.value)return;if(!title.value.trim())return ElMessage.warning('请输入标记标题');saving.value=true;try{await createAnnotation(versionId.value,{type:'POINT_MARK',geometry:{position:point.value},title:title.value,description:'',viewerState:{camera:{}}});title.value='';await reload();ElMessage.success('标记已保存')}catch(e){ElMessage.error(e instanceof Error?e.message:'标记保存失败')}finally{saving.value=false}}
async function saveMeasure(v:MeasurementPayload){if(measurementSaving.value)return;if(![v.startPoint.x,v.startPoint.y,v.startPoint.z,v.endPoint.x,v.endPoint.y,v.endPoint.z].every(Number.isFinite)||Math.hypot(v.startPoint.x-v.endPoint.x,v.startPoint.y-v.endPoint.y,v.startPoint.z-v.endPoint.z)<=1e-6){ElMessage.warning('起点和终点不能重合');return}measurementSaving.value=true;try{await createMeasurement(versionId.value,v);pendingMeasurement.value=undefined;await reload();ElMessage.success('测距已保存')}catch(e){ElMessage.error((e as {response?:{status?:number}}).response?.status===422?'测量格式与接口契约不一致，请检查起终点与备注后重试':e instanceof Error?e.message:'测距保存失败')}finally{measurementSaving.value=false}}
function measurementLabel(item: Measurement) {
  const a = item.startPoint, b = item.endPoint
  const distance = Math.hypot(a.x-b.x, a.y-b.y, a.z-b.z)
  return Number.isFinite(distance) && distance > 1e-6 ? distance.toFixed(3) + ' m' : '无效测距'
}
const deletingMeasurement = ref('')
async function removeMeasurement(id: string) {
  if (deletingMeasurement.value) return
  deletingMeasurement.value = id
  try {
    await ElMessageBox.confirm('确认删除这条测距记录？', '删除测距', { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' })
    await deleteMeasurement(id)
    measurements.value = await getMeasurements(versionId.value)
    ElMessage.success('测距记录已删除')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      const response = (error as {response?:{data?:{message?:string;detail?:string}}}).response?.data
      ElMessage.error(response?.message || response?.detail || (error instanceof Error ? error.message : '删除失败'))
    }
  } finally { deletingMeasurement.value = '' }
}
const volumes=ref<VolumeMeasurement[]>([]),pendingVolume=ref<VolumePayload>(),volumeBusy=ref(false),volumeFailure=ref('')
async function saveVolume(value:VolumePayload){
 if(volumeBusy.value)return
 volumeBusy.value=true;volumeFailure.value='';frame.value?.volumeAction('saving')
 try{await createVolume(versionId.value,value);volumes.value=await getVolumes(versionId.value);pendingVolume.value=undefined;frame.value?.volumeAction('saved');ElMessage.success(mock?'模拟包围盒已记录':'包围盒已保存')}
 catch(error){volumeFailure.value=volumeError(error);frame.value?.volumeAction('failed')}finally{volumeBusy.value=false}
}
async function removeVolume(id:string){if(volumeBusy.value)return;volumeBusy.value=true;try{await ElMessageBox.confirm('确认删除包围盒记录？','删除包围盒',{type:'warning'});await deleteVolume(versionId.value,id);volumes.value=await getVolumes(versionId.value);ElMessage.success('包围盒已删除')}catch(error){if(error!=='cancel'&&error!=='close')ElMessage.error(volumeError(error))}finally{volumeBusy.value=false}}
const profiles=ref<ProfileRecord[]>([]),pendingProfile=ref<ProfilePayload>(),profileBusy=ref(false),profileFailure=ref('')
async function saveProfile(value:ProfilePayload){
 if(profileBusy.value)return
 profileBusy.value=true;profileFailure.value='';frame.value?.profileAction('saving')
 try{await createProfile(versionId.value,value);profiles.value=await getProfiles(versionId.value);pendingProfile.value=undefined;frame.value?.profileAction('saved');ElMessage.success(mock?'模拟剖面定义已记录':'剖面已保存')}
 catch(error){profileFailure.value=areaError(error);frame.value?.profileAction('failed')}
 finally{profileBusy.value=false}
}
async function removeProfile(id:string){
 if(profileBusy.value)return
 profileBusy.value=true
 try{await ElMessageBox.confirm('确认删除该剖面？','删除剖面',{type:'warning'});await deleteProfile(versionId.value,id);profiles.value=await getProfiles(versionId.value);ElMessage.success('剖面已删除')}
 catch(error){if(error!=='cancel'&&error!=='close')ElMessage.error(areaError(error))}
 finally{profileBusy.value=false}
}
const areas=ref<AreaMeasurement[]>([]),pendingArea=ref<AreaPayload>(),areaBusy=ref(false),areaFailure=ref('')
async function reloadAreas(){volumes.value=await getVolumes(versionId.value);[areas.value,profiles.value]=await Promise.all([getAreas(versionId.value),getProfiles(versionId.value)])}
async function saveArea(value:AreaPayload){
  if(areaBusy.value)return
  areaBusy.value=true;areaFailure.value='';frame.value?.polygonAction('saving')
  try{await createArea(versionId.value,value);await reloadAreas();pendingArea.value=undefined;frame.value?.polygonAction('saved');ElMessage.success(mock?'模拟区域已记录，未执行后端算法':'区域测量已保存')}
  catch(error){areaFailure.value=areaError(error);frame.value?.polygonAction('failed')}
  finally{areaBusy.value=false}
}
async function removeArea(id:string){
  if(areaBusy.value)return
  areaBusy.value=true
  try{await ElMessageBox.confirm('确认删除区域测量？','删除区域',{type:'warning'});await deleteArea(versionId.value,id);await reloadAreas();ElMessage.success('区域测量已删除')}
  catch(error){if(error!=='cancel'&&error!=='close')ElMessage.error(areaError(error))}
  finally{areaBusy.value=false}
}
onMounted(async()=>{await init();if(versionId.value)try{await reloadAreas()}catch(error){ElMessage.error(areaError(error))}})
</script>
<template><main class="viewer-workspace"><div class="viewer-stage"><PotreeFrame v-if="!loading&&!error" ref="frame" :manifest-url="manifestUrl" :mock="mock" :masks="forcedMasks" :hide-preview="true" @error="error=$event" @pick="point=$event" @measurement="pendingMeasurement=$event;panelOpen=true" @volume="pendingVolume=$event;volumeFailure='';panelOpen=true" @profile="pendingProfile={...$event,width:1};profileFailure='';panelOpen=true" @polygon="pendingArea=$event;areaFailure='';panelOpen=true"/></div><ScrollReveal immediate class="floating-top"><header class="viewer-toolbar"><el-button text :icon="ArrowLeft" @click="router.push(`/admin/cases/${route.params.caseId}`)">返回详情</el-button><div class="workspace-name"><strong>现场工作台</strong><span>点云浏览与标记</span></div><div class="tools"><el-button text @click="showPlaneAnalysis=!showPlaneAnalysis;panelOpen=true">平面分析</el-button><el-button text :disabled="volumeBusy" @click="pendingVolume=undefined;frame?.startVolume()">体积</el-button><el-button text :disabled="profileBusy" @click="pendingProfile=undefined;frame?.startProfile()">剖面</el-button><el-button text :disabled="areaBusy" @click="pendingArea=undefined;frame?.startPolygon()">面积</el-button><el-button text :disabled="loading||!!error" @click="router.push(`/admin/cases/${route.params.caseId}/objects?versionId=${versionId}`)">对象建档</el-button><el-button text :disabled="loading||!!error" :icon="Refresh" @click="frame?.resetView()">复位</el-button><el-button text :disabled="loading||!!error" :icon="Location" @click="panelOpen=true;frame?.startPointPick()">标记</el-button><el-button text :disabled="loading||!!error" :icon="Aim" @click="frame?.startMeasurement()">测距</el-button><el-button text :icon="panelOpen?Fold:Expand" :aria-expanded="panelOpen" @click="panelOpen=!panelOpen">{{panelOpen?'收起面板':'记录面板'}}</el-button></div></header></ScrollReveal><div v-if="loading" class="stage-message" role="status"><span class="status-dot"/>正在准备受控现场…</div><div v-else-if="error" class="stage-message error-message" role="alert"><h2>现场暂时无法打开</h2><p>{{error}}</p><el-button @click="router.go(0)">重新加载</el-button></div><div v-if="mock" class="mock-banner">模拟 Viewer 模式 · 未加载真实点云</div><div v-if="forcedCount" class="forced-banner" role="status"><strong>HIDE · 教学强制遮挡已生效</strong><span>{{forcedCount}} 个区域强制隐藏，不能关闭；遮挡不代表物理删除。</span></div><ScrollReveal v-if="panelOpen&&!loading&&!error" immediate class="floating-panel"><aside class="records-panel"><div class="panel-heading"><h2>现场记录</h2><el-tag size="small">{{annotations.length+measurements.length}} 条</el-tag></div><p class="panel-subtitle">选取点位，记录空间中的发现。</p><label for="mark-title">点位标记</label><el-input id="mark-title" v-model="title" placeholder="标记标题" @keyup.enter="savePoint"/><p class="coordinates">X {{point.x.toFixed(2)}} · Y {{point.y.toFixed(2)}} · Z {{point.z.toFixed(2)}}</p><el-button type="primary" :loading="saving" @click="savePoint">保存点标记</el-button><el-divider/><h3>标记列表</h3><p v-if="!annotations.length" class="empty">暂无标记。选择上方“标记”开始记录。</p><div v-for="item in annotations" :key="item.id" class="record"><span class="record-dot"/><div><strong>{{item.title}}</strong><p>{{item.description||'点位记录'}}</p></div></div><el-divider/><MeasurementEditor v-if="pendingMeasurement" :points="pendingMeasurement" :busy="measurementSaving" @save="saveMeasure" @cancel="pendingMeasurement=undefined"/><AreaEditor v-if="pendingArea" :points="pendingArea.points" :busy="areaBusy" :error="areaFailure" @save="saveArea" @cancel="pendingArea=undefined;frame?.polygonAction('cancel')"/><ProfileEditor v-if="pendingProfile" :points="pendingProfile.points" :busy="profileBusy" :error="profileFailure" @preview="value=>frame?.profileAction('preview',value as any)" @save="saveProfile" @cancel="pendingProfile=undefined;frame?.profileAction('cancel')"/><VolumeEditor v-if="pendingVolume" :value="pendingVolume" :busy="volumeBusy" :error="volumeFailure" @save="saveVolume" @cancel="pendingVolume=undefined;frame?.volumeAction('cancel')"/><h3>包围盒记录</h3><div v-for="item in volumes" :key="item.id"><VolumeRecord :value="item"/><el-button @click="frame?.volumeAction('open',item)">重新打开</el-button><el-button :disabled="volumeBusy" @click="removeVolume(item.id)">删除包围盒</el-button></div><PlaneAnalysisPanel v-if="showPlaneAnalysis" :version-id="versionId" :blocked="forcedCount>0" @overlay="value=>frame?.setPlaneOverlays(value)"/><h3>剖面记录</h3><div v-for="item in profiles" :key="item.id"><ProfileRecordView :value="item"/><el-button @click="frame?.profileAction('preview',item as any)">打开剖面</el-button><el-button :disabled="profileBusy" @click="removeProfile(item.id)">删除剖面</el-button></div><h3>区域测量</h3><div v-for="item in areas" :key="item.id"><AreaRecord :value="item"/><el-button :disabled="areaBusy" @click="removeArea(item.id)">删除区域</el-button></div><h3>测距列表</h3><p v-if="!measurements.length" class="empty">暂无测距。选择上方“测距”添加两点距离。</p><div v-for="item in measurements" :key="item.id" class="record"><span class="record-dot"/><MeasurementDetails :value="item"/><el-button text :disabled="!!deletingMeasurement" :loading="deletingMeasurement===item.id" @click="removeMeasurement(item.id)">删除</el-button></div></aside></ScrollReveal></main></template>
<style scoped>
.viewer-workspace{position:relative;height:100dvh;overflow:hidden;background:#0b0b0f;color:#f5f5f7}.viewer-stage{position:absolute;inset:0}.floating-top{position:absolute;top:18px;left:20px;right:20px;z-index:3}.viewer-toolbar{display:flex;align-items:center;gap:20px;padding:10px 14px;border:1px solid #ffffff1a;border-radius:18px;background:#151519ed;backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);box-shadow:0 10px 30px #00000020}.workspace-name{display:flex;flex-direction:column;gap:5px}.workspace-name strong{font-size:13px;font-weight:600}.workspace-name span{font-size:10px;color:#a0a0a8}.tools{display:flex;margin-left:auto;gap:6px}.viewer-toolbar :deep(.el-button){color:#e2e2e8;margin:0}.floating-panel{position:absolute;right:20px;top:110px;bottom:24px;width:300px;z-index:2}.records-panel{height:100%;padding:24px;overflow-y:auto;border:1px solid #ffffff1a;border-radius:20px;background:#18181de8;backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);color:#e8e8ed}.panel-heading{display:flex;align-items:center;justify-content:space-between}.panel-heading h2{font-size:18px;margin:0}.panel-subtitle,.coordinates,.empty{font-size:12px;color:#a0a0aa;line-height:1.7}.panel-subtitle{margin:12px 0 28px}.records-panel label{display:block;font-size:12px;margin-bottom:12px}.records-panel h3{font-size:13px;font-weight:500}.records-panel :deep(.el-input__wrapper){background:#29292f;box-shadow:0 0 0 1px #ffffff15 inset!important}.records-panel :deep(.el-input__inner){color:#f5f5f7}.records-panel :deep(.el-divider){border-color:#ffffff12}.record{display:flex;align-items:center;gap:10px;padding:14px 0;border-bottom:1px solid #ffffff0d;font-size:12px}.record p{color:#a0a0aa;font-size:11px}.record-dot{width:5px;height:5px;background:#b4c7b7;border-radius:50%}.stage-message{position:absolute;top:45%;left:50%;transform:translate(-50%,-50%);text-align:center;max-width:80%;color:#b2b2ba;font-size:14px}.error-message h2{font-size:22px;color:#f5f5f7}.error-message p{line-height:1.8}.mock-banner{position:absolute;left:28px;bottom:38px;color:#c3a573;font-size:12px}.forced-banner{position:absolute;top:110px;left:24px;max-width:calc(100% - 375px);padding:14px 18px;border:1px solid #df9a3280;border-radius:12px;background:#2e2317f0;color:#ffce86;font-size:12px}.forced-banner span{display:block;margin-top:7px;line-height:1.6}.status-dot{display:inline-block;width:6px;height:6px;border-radius:50%;margin-right:10px;background:#8bb7a5}@media(max-width:700px){.floating-top{top:10px;left:10px;right:10px}.viewer-toolbar{flex-wrap:wrap;gap:8px;padding:10px}.workspace-name{margin-left:auto}.tools{width:100%;justify-content:space-between}.floating-panel{top:140px;right:12px;bottom:80px;width:min(300px,calc(100vw - 24px))}.forced-banner{top:auto;bottom:22px;left:12px;max-width:calc(100% - 24px);z-index:4}.mock-banner{left:16px;bottom:10px}.viewer-toolbar :deep(.el-button){font-size:12px}}@supports not (backdrop-filter:blur(1px)){.viewer-toolbar,.records-panel{background:#18181d}}
</style>
