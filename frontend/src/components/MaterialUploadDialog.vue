<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { evidenceError, isEvidenceForbidden, uploadMaterial } from '@/api/evidence'
import { materialCategories, type MaterialCategory, type MaterialUploadFields, type UploadResult } from '@/types/evidence'

const props=defineProps<{caseId:string;initialObjectId?:string;objectArchived?:boolean}>()
const emit=defineEmits<{saved:[value:UploadResult];forbidden:[]}>()
const open=defineModel<boolean>({default:false})
const input=ref<HTMLInputElement>(),first=ref<HTMLInputElement>(),file=ref<File>(),busy=ref(false),progress=ref(0)
const form=ref<MaterialUploadFields>({materialCode:'',title:'',category:'PHOTO',description:'',source:'',materialDate:null,initialObjectId:null,relationNote:''})
const extensions=['pdf','jpg','jpeg','png','docx','xlsx'],mimeTypes=['application/pdf','image/jpeg','image/png','application/vnd.openxmlformats-officedocument.wordprocessingml.document','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'],maxSize=50*1024*1024
function choose(event:Event){const element=event.target as HTMLInputElement,value=element.files?.[0];if(!value)return;const extension=value.name.split('.').pop()?.toLowerCase()||'';if(!extensions.includes(extension)||Boolean(value.type&&!mimeTypes.includes(value.type))){ElMessage.error('仅支持 PDF、JPEG、PNG、DOCX、XLSX，文件类型与扩展名需匹配');element.value='';return}if(value.size>maxSize){ElMessage.error('文件超过前端默认限制 50 MiB，未开始上传');element.value='';return}file.value=value}
function reset(){form.value={materialCode:'',title:'',category:'PHOTO',description:'',source:'',materialDate:null,initialObjectId:props.initialObjectId||null,relationNote:''};file.value=undefined;progress.value=0;if(input.value)input.value.value=''}
async function submit(){
  if(busy.value)return
  if(props.objectArchived){ElMessage.error('归档对象不能新增材料关联');return}
  if(!file.value||!form.value.materialCode.trim()||!form.value.title.trim()){ElMessage.warning('请填写材料编号、名称并选择文件');return}
  busy.value=true;progress.value=0;form.value.initialObjectId=props.initialObjectId||null
  try{const result=await uploadMaterial(props.caseId,form.value,file.value,value=>progress.value=value);emit('saved',result);ElMessage.success(props.initialObjectId?'材料已上传并关联':'材料已上传');open.value=false;reset()}
  catch(error){if(isEvidenceForbidden(error))emit('forbidden');ElMessage.error((await evidenceError(error)).message)}finally{busy.value=false}
}
watch(open,value=>{if(value){form.value.initialObjectId=props.initialObjectId||null;nextTick(()=>first.value?.focus())}})
</script>
<template><el-dialog v-model="open" title="上传场景材料" width="min(620px,94vw)" :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy"><el-form label-position="top" @submit.prevent="submit"><div class="form-grid"><el-form-item label="材料编号"><el-input ref="first" v-model="form.materialCode" maxlength="64"/></el-form-item><el-form-item label="材料名称"><el-input v-model="form.title" maxlength="200"/></el-form-item><el-form-item label="类别"><el-select v-model="form.category"><el-option v-for="(label,key) in materialCategories" :key="key" :label="label" :value="key as MaterialCategory"/></el-select></el-form-item><el-form-item label="材料日期"><el-date-picker v-model="form.materialDate" value-format="YYYY-MM-DD" type="date" placeholder="可选"/></el-form-item></div><el-form-item label="来源"><el-input v-model="form.source" maxlength="4000"/></el-form-item><el-form-item label="说明"><el-input v-model="form.description" type="textarea" maxlength="4000" show-word-limit/></el-form-item><el-form-item v-if="initialObjectId" label="对象关联说明"><el-input v-model="form.relationNote" type="textarea" maxlength="2000" show-word-limit/></el-form-item><section class="drop-zone"><input ref="input" type="file" accept=".pdf,.jpg,.jpeg,.png,.docx,.xlsx" :disabled="busy" @change="choose"/><strong>{{file?.name||'选择 PDF、JPEG、PNG、DOCX 或 XLSX'}}</strong><span>{{file?`${(file.size/1024/1024).toFixed(2)} MiB`:'默认最大 50 MiB，服务端最终校验文件内容与大小'}}</span></section><el-progress v-if="busy" :percentage="progress" :indeterminate="progress===0"/><footer><el-button :disabled="busy" @click="open=false">取消</el-button><el-button type="primary" native-type="submit" :loading="busy">上传{{initialObjectId?'并关联':''}}</el-button></footer></el-form></el-dialog></template>
<style scoped>.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:0 18px}.form-grid :deep(.el-select),.form-grid :deep(.el-date-editor){width:100%}.drop-zone{position:relative;min-height:130px;border:1px dashed #9ba8b7;border-radius:18px;display:grid;place-content:center;text-align:center;gap:8px;background:#f7f8fa;overflow:hidden}.drop-zone input{position:absolute;inset:0;opacity:0;cursor:pointer}.drop-zone span{color:#6e6e73;font-size:13px}footer{display:flex;justify-content:flex-end;gap:8px;margin-top:20px}@media(max-width:520px){.form-grid{grid-template-columns:1fr}.drop-zone{min-height:110px}}</style>
