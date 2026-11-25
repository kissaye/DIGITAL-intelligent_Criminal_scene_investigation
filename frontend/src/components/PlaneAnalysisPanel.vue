<script setup lang="ts">
import {onBeforeUnmount,onMounted,ref,watch} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {createPlaneAnalysis,getPlaneAnalysis,getPlaneResults,type PlaneJob,type PlaneResult} from '@/api/planes'
import {areaError} from '@/api/areas'
const props=defineProps<{versionId:string;blocked:boolean}>()
const emit=defineEmits<{overlay:[value:{planes:PlaneResult[];hidden:string[];selected:string}]}>()
const route=useRoute(),router=useRouter()
const parameters=ref({distanceThreshold:.03,numIterations:1000,minInliers:500,maxPlanes:3,voxelSize:.03})
const job=ref<PlaneJob>(),planes=ref<PlaneResult[]>([]),hidden=ref<string[]>([]),selected=ref(''),busy=ref(false),error=ref('')
const mock=import.meta.env.VITE_USE_MOCK!=='false'
const labels={PENDING:'等待处理',RUNNING:'分析中',SUCCEEDED:'已完成',FAILED:'失败'}
let timer:ReturnType<typeof setTimeout>|undefined,disposed=false,generation=0
function overlay(){emit('overlay',{planes:props.blocked?[]:planes.value,hidden:hidden.value,selected:selected.value})}
function clear(){clearTimeout(timer);planes.value=[];hidden.value=[];selected.value='';overlay()}
async function query(id:string,token:number){
 try{
  const value=await getPlaneAnalysis(id)
  if(disposed||token!==generation)return
  if(value.caseVersionId!==props.versionId)throw new Error('任务不属于当前案例版本，已停止查询')
  job.value=value
  parameters.value={...value.parameters}
  if(value.status==='SUCCEEDED'){
   const results=await getPlaneResults(id)
   if(disposed||token!==generation)return
   if(results.analysisId!==id)throw new Error('结果任务标识不一致')
   planes.value=results.planes;overlay()
  }else if(value.status==='PENDING'||value.status==='RUNNING')timer=setTimeout(()=>query(id,token),2000)
 }catch(e){if(!disposed&&token===generation){error.value=areaError(e);clear()}}
}
async function start(){
 if(busy.value)return
 if(!Number.isFinite(parameters.value.distanceThreshold)||parameters.value.distanceThreshold<=0||parameters.value.distanceThreshold>10||!Number.isFinite(parameters.value.voxelSize)||parameters.value.voxelSize<=0||parameters.value.voxelSize>10||!Number.isInteger(parameters.value.numIterations)||parameters.value.numIterations<100||parameters.value.numIterations>10000||!Number.isInteger(parameters.value.minInliers)||parameters.value.minInliers<3||parameters.value.minInliers>250000||!Number.isInteger(parameters.value.maxPlanes)||parameters.value.maxPlanes<1||parameters.value.maxPlanes>20){error.value='请检查参数范围与整数要求';return}
 busy.value=true;error.value='';clear();const token=++generation
 try{const value=await createPlaneAnalysis(props.versionId,parameters.value);if(disposed)return;job.value=value;await router.replace({query:{...route.query,analysisId:value.id}});await query(value.id,token)}
 catch(e){error.value=areaError(e)}finally{busy.value=false}
}
function toggle(id:string){hidden.value=hidden.value.includes(id)?hidden.value.filter(value=>value!==id):[...hidden.value,id];overlay()}
function equation(p:PlaneResult){const {a,b,c,d}=p.equation;const n=Math.hypot(a,b,c);return n>0?[a,b,c,d].map(v=>(Math.abs(v/n)<.0000005?0:v/n).toFixed(6)).join(' · ')+'（a,b,c,d）':'无效方程'}
watch(()=>props.blocked,overlay)
watch(()=>[route.query.analysisId,props.versionId],()=>{const id=route.query.analysisId;if(typeof id!=='string'){generation++;clear();job.value=undefined;error.value='';return}if(id!==job.value?.id||job.value?.caseVersionId!==props.versionId){clear();job.value=undefined;error.value='';query(id,++generation)}})
onMounted(()=>{const id=route.query.analysisId;if(typeof id==='string')query(id,++generation)})
onBeforeUnmount(()=>{disposed=true;generation++;clear()})
</script>
<template><section class="plane-panel"><h3>平面分析</h3><p v-if="mock">模拟流程 · 未执行真实 Open3D 分析</p><p>坐标单位未知。距离参数使用坐标单位。</p><el-alert v-if="blocked" title="强制 HIDE 存在，已禁用平面叠加以保护隐藏区域" type="warning" :closable="false"/><el-alert v-if="error" :title="error" type="error" :closable="false"/>
<el-form label-position="top" novalidate :disabled="busy||job?.status==='PENDING'||job?.status==='RUNNING'" @submit.prevent="start">
<el-form-item label="距离阈值（坐标单位）"><el-input-number v-model="parameters.distanceThreshold" :min=".000001" :max="10"/></el-form-item>
<el-form-item label="迭代次数（100–10000）"><el-input-number v-model="parameters.numIterations" :min="100" :max="10000" :precision="0"/></el-form-item>
<el-form-item label="最少内点（3–250000）"><el-input-number v-model="parameters.minInliers" :min="3" :max="250000" :precision="0"/></el-form-item>
<el-form-item label="最多平面（1–20）"><el-input-number v-model="parameters.maxPlanes" :min="1" :max="20" :precision="0"/></el-form-item>
<el-form-item label="降采样体素（坐标单位）"><el-input-number v-model="parameters.voxelSize" :min=".000001" :max="10"/></el-form-item><el-button type="primary" native-type="submit" :loading="busy">启动分析</el-button></el-form>
<template v-if="job"><p>{{labels[job.status]}} · {{job.algorithmVersion}}</p><p>原始点数 {{job.inputPointCount??'—'}} · 分析点数 {{job.analysisPointCount??'—'}}</p><el-alert v-if="job.errorMessage" :title="job.errorMessage" type="error" :closable="false"/><p>内点占比基于降采样后的分析点。</p><p v-if="job.status==='SUCCEEDED'&&!planes.length">未检出符合条件的平面</p></template>
<div v-if="planes.length"><el-button :disabled="blocked" @click="hidden=[];overlay()">全部显示</el-button><el-button @click="hidden=planes.map(p=>p.id);overlay()">全部隐藏</el-button><article v-for="(plane,index) in planes" :key="plane.id" :style="{borderLeft:'3px solid '+['#61b9ff','#ffc66d','#b9d98b','#d4a5ff'][index%4]}" :class="{selected:selected===plane.id}"><button :disabled="blocked" @click="selected=plane.id;overlay()">平面 {{plane.sequence}}</button><el-checkbox :model-value="!hidden.includes(plane.id)&&!blocked" :disabled="blocked" @change="toggle(plane.id)">显示</el-checkbox><p>{{equation(plane)}}</p><p>内点 {{plane.inlierCount}} · {{(plane.inlierRatio*100).toFixed(2)}}%</p></article></div>
</section></template>
<style scoped>.plane-panel{font-size:12px;overflow-wrap:anywhere}.plane-panel article{margin:14px 0;padding:10px}.selected{background:#ffffff10}.plane-panel article>button{border:0;background:transparent;color:inherit;cursor:pointer}.el-input-number{max-width:100%}</style>
