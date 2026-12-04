<script setup lang="ts">
import {computed, onBeforeUnmount, ref, watch} from 'vue'
import axios from 'axios'
import {ElMessage,ElMessageBox} from 'element-plus'
import {createRelation,deleteRelation,listRelations,relationMock,relationTypes,updateRelation,type ObjectRelation,type RelationType} from '@/api/objectRelations'
import {listObjects} from '@/api/sceneObjects'
import {evidenceError,listMaterials} from '@/api/evidence'
import {normalizeObjectAccess} from '@/utils/objectAccess'
import type {ObjectAccess,SceneObject} from '@/types/sceneObject'
import type {MaterialSummary} from '@/types/evidence'
import MaterialDetailDrawer from './MaterialDetailDrawer.vue'

const props=defineProps<{caseId:string;versionId:string;object:SceneObject;access:ObjectAccess|null}>()
const emit=defineEmits<{forbidden:[];select:[id:string]}>()
const rows=ref<ObjectRelation[]>([]),total=ref(0),page=ref(1),keyword=ref(''),filter=ref(''),loading=ref(false),failure=ref('')
const responseAccess=ref<ObjectAccess|null>(null),locked=ref(false),busy=ref(false),dialog=ref(false),editing=ref<ObjectRelation>()
const target=ref(''),type=ref<RelationType>('ASSOCIATED'),description=ref(''),materialIds=ref<string[]>([])
const objectChoices=ref<SceneObject[]>([]),materialChoices=ref<MaterialSummary[]>([]),choiceLoading=ref(false),formError=ref('')
const detailOpen=ref(false),detailId=ref('')
let generation=0,choicesGeneration=0,searchTimer:ReturnType<typeof setTimeout>|undefined
const writable=computed(()=>!relationMock&&!locked.value&&props.access?.canEdit===true&&responseAccess.value?.canEdit===true&&props.object.status==='ACTIVE')
const rowWritable=(row:ObjectRelation)=>writable.value&&row.source.status==='ACTIVE'&&row.target.status==='ACTIVE'
async function errorMessage(error:unknown){
  if(axios.isAxiosError(error)&&error.response?.status===403){locked.value=true;responseAccess.value=null;emit('forbidden')}
  if(axios.isAxiosError(error)&&error.response?.status===409)return '同方向、同类型的关系已存在，或对象／支撑材料已归档。请刷新后确认。'
  if(axios.isAxiosError(error)&&error.response?.status===422)return '对象、关系类型或支撑材料不符合要求；请选择当前场景的其他对象和有效材料。'
  return (await evidenceError(error)).message
}
async function load(){
  const token=++generation;loading.value=true;failure.value=''
  try{const result=await listRelations(props.caseId,props.object.id,keyword.value,filter.value,(page.value-1)*10);if(token!==generation)return;rows.value=result.items;total.value=result.total;responseAccess.value=normalizeObjectAccess(result.access)}
  catch(error){if(token===generation){failure.value=await errorMessage(error);rows.value=[];responseAccess.value=null}}
  finally{if(token===generation)loading.value=false}
}
async function choices(term='',kind:'objects'|'materials'='objects'){
  const token=++choicesGeneration;choiceLoading.value=true
  try{
    if(kind==='objects'){const result=await listObjects(props.caseId,{keyword:term,objectType:'',status:'ACTIVE',offset:0,limit:50});if(token===choicesGeneration)objectChoices.value=result.items.filter(x=>x.id!==props.object.id)}
    else{const result=await listMaterials(props.caseId,{keyword:term,category:'',status:'ACTIVE',offset:0,limit:50});if(token===choicesGeneration){const retained=editing.value?.materials||[];materialChoices.value=[...retained,...result.items.filter(x=>!retained.some(m=>m.id===x.id))]}}
  }catch(error){if(token===choicesGeneration)formError.value=await errorMessage(error)}finally{if(token===choicesGeneration)choiceLoading.value=false}
}
async function open(row?:ObjectRelation){
  if(!writable.value||busy.value)return
  editing.value=row;target.value=row?.target.id||'';type.value=row?.relationType||'ASSOCIATED';description.value=row?.description||'';materialIds.value=row?.materials.map(x=>x.id)||[];formError.value='';dialog.value=true
  await choices();if(dialog.value)await choices('','materials')
}
const searchObjects=(term:string)=>choices(term)
const searchMaterials=(term:string)=>choices(term,'materials')
async function save(){
  if(busy.value||!writable.value)return
  if(!editing.value&&!target.value){formError.value='请选择另一个场景对象';return}
  const objectId=props.object.id;busy.value=true;formError.value=''
  try{const fields={relationType:type.value,description:description.value,materialIds:materialIds.value};if(editing.value)await updateRelation(editing.value.id,fields);else await createRelation(props.caseId,{sourceObjectId:objectId,targetObjectId:target.value,...fields});if(props.object.id===objectId){dialog.value=false;ElMessage.success('关系已保存');await load()}}
  catch(error){formError.value=await errorMessage(error)}finally{busy.value=false}
}
async function remove(row:ObjectRelation){
  if(busy.value||!rowWritable(row))return
  busy.value=true
  try{await ElMessageBox.confirm('仅解除这条对象关系，不删除对象或支撑材料。','解除关系',{confirmButtonText:'解除',cancelButtonText:'取消',type:'warning'})}catch{busy.value=false;return}
  if(!rowWritable(row)){busy.value=false;return}
  const objectId=props.object.id
  try{await deleteRelation(row.id);if(props.object.id===objectId){ElMessage.success('关系已解除');await load()}}catch(error){ElMessage.error(await errorMessage(error))}finally{busy.value=false}
}
watch(()=>props.object.id,()=>{dialog.value=false;detailOpen.value=false;choicesGeneration++;rows.value=[];responseAccess.value=null;locked.value=false;page.value=1;keyword.value='';filter.value='';void load()},{immediate:true})
watch([keyword,filter],()=>{page.value=1;clearTimeout(searchTimer);searchTimer=setTimeout(load,300)})
watch(page,load)
onBeforeUnmount(()=>{generation++;choicesGeneration++;clearTimeout(searchTimer)})
</script>
<template>
  <section class="object-relations">
    <div class="relation-heading"><h3>对象关系</h3><el-button v-if="writable" :disabled="busy" @click="open()">建立关系</el-button></div>
    <p class="relation-hint">方向为“起始对象 → 目标对象”，由使用者手动整理，不代表平台认定的事实或责任。</p>
    <p v-if="relationMock" class="relation-hint">模拟模式暂不写入关系，请在真实模式操作。</p>
    <div class="relation-filters"><el-input v-model="keyword" clearable placeholder="搜索对象编号、名称或关系说明" aria-label="搜索对象关系"/><el-select v-model="filter" clearable placeholder="全部关系类型"><el-option v-for="(label,key) in relationTypes" :key="key" :value="key" :label="label"/></el-select></div>
    <p v-if="failure" role="alert">{{failure}} <el-button text @click="load">重试</el-button></p>
    <p v-else-if="loading" class="relation-hint">正在读取关系…</p>
    <p v-else-if="!rows.length" class="relation-hint">暂无符合条件的对象关系。</p>
    <article v-for="row in rows" :key="row.id" class="relation-card">
      <div class="relation-direction"><button @click="emit('select',row.source.id)">{{row.source.objectCode}} · {{row.source.name}}</button><span>→ {{relationTypes[row.relationType]}} →</span><button @click="emit('select',row.target.id)">{{row.target.objectCode}} · {{row.target.name}}</button></div>
      <p class="relation-description">{{row.description||'未填写关系说明'}}</p>
      <p v-if="row.source.status==='ARCHIVED'||row.target.status==='ARCHIVED'" class="relation-hint">包含归档对象 · 关系只读</p>
      <div class="supporting-materials"><span class="relation-hint">支撑材料 {{row.materials.length}}</span><el-button v-for="m in row.materials" :key="m.id" text @click="detailId=m.id;detailOpen=true">{{m.materialCode}} · {{m.title}}{{m.status==='ARCHIVED'?'（已归档）':''}}</el-button></div>
      <div v-if="rowWritable(row)" class="relation-actions"><el-button text :disabled="busy" @click="open(row)">编辑关系</el-button><el-button text type="danger" :disabled="busy" @click="remove(row)">解除关系</el-button></div>
    </article>
    <el-pagination v-if="total>10" small layout="prev,pager,next" :total="total" :page-size="10" v-model:current-page="page"/>
    <el-dialog v-model="dialog" :title="editing?'编辑对象关系':'建立对象关系'" width="min(560px,94vw)" :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" append-to-body>
      <el-form label-position="top" @submit.prevent="save" novalidate>
        <p>{{editing?editing.source.name:object.name}} → {{editing?editing.target.name:'请选择目标对象'}}</p>
<el-form-item v-if="!editing" label="目标对象"><el-select v-model="target" filterable remote :remote-method="searchObjects" :loading="choiceLoading" placeholder="搜索同场景活动对象" :disabled="busy||!writable"><el-option v-for="item in objectChoices" :key="item.id" :value="item.id" :label="`${item.objectCode} · ${item.name}`"/></el-select></el-form-item>
        <el-form-item label="关系类型"><el-select v-model="type" :disabled="busy||!writable"><el-option v-for="(label,key) in relationTypes" :key="key" :value="key" :label="label"/></el-select></el-form-item>
        <el-form-item label="关系说明"><el-input v-model="description" type="textarea" :rows="3" maxlength="2000" show-word-limit :disabled="busy||!writable"/></el-form-item>
        <el-form-item label="支撑材料（可选，最多 50 项）"><el-select v-model="materialIds" multiple filterable remote :remote-method="searchMaterials" :loading="choiceLoading" :multiple-limit="50" placeholder="搜索本场景材料" :disabled="busy||!writable"><el-option v-for="item in materialChoices" :key="item.id" :value="item.id" :label="`${item.materialCode} · ${item.title}`" :disabled="item.status==='ARCHIVED'"/></el-select></el-form-item>
        <p v-if="formError" role="alert">{{formError}}</p><p v-if="!writable" role="alert">编辑权限已失效，已保留输入内容。</p>
        <div class="relation-actions"><el-button :disabled="busy" @click="dialog=false">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="!writable">保存关系</el-button></div>
      </el-form>
    </el-dialog>
    <MaterialDetailDrawer v-if="detailId" v-model="detailOpen" :material-id="detailId" :case-id="caseId" :version-id="versionId" :access="access" @refresh="load" @forbidden="locked=true;emit('forbidden')"/>
  </section>
</template>
<style scoped>
.object-relations{margin-top:22px;padding-top:18px;border-top:1px solid #ffffff18}.relation-heading,.relation-actions{display:flex;align-items:center;justify-content:space-between;gap:8px}.relation-heading h3{margin:0}.relation-hint{font-size:12px;color:#b4b4bf;line-height:1.7}.relation-filters{display:grid;gap:8px}.relation-card{background:#24242c;border:1px solid #ffffff0d;border-radius:16px;padding:12px;margin-top:12px}.relation-direction{display:flex;flex-direction:column;gap:8px;align-items:flex-start}.relation-direction button{border:0;background:transparent;color:#a9caff;text-align:left;cursor:pointer;padding:0;overflow-wrap:anywhere}.relation-direction span{font-size:12px;color:#b4b4bf}.relation-description{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}.supporting-materials{display:flex;flex-direction:column;align-items:flex-start}.supporting-materials :deep(.el-button){white-space:normal;text-align:left;height:auto;margin:4px 0}.relation-actions{justify-content:flex-end;flex-wrap:wrap;margin-top:12px}.object-relations :deep(.el-select){width:100%}.relation-direction button:focus-visible{outline:2px solid #0071e3}
</style>
