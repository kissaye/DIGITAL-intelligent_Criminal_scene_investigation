<script setup lang="ts">
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import axios from 'axios'
import {ElMessageBox} from 'element-plus'
import {getProfileTemplates,objectMock} from '@/api/sceneObjects'
import type {ObjectProfileTemplates,ObjectType} from '@/types/sceneObject'
const props=defineProps<{caseId:string;objectType:ObjectType;profile?:Record<string,string>;tags?:string[];disabled?:boolean}>()
const emit=defineEmits<{'update:profile':[value:Record<string,string>];'update:tags':[value:string[]];forbidden:[]}>()
const catalog=ref<ObjectProfileTemplates>(),loading=ref(false),failure=ref('');let generation=0
const tagDraft=ref(''),tagError=ref('')
const fields=computed(()=>catalog.value?.templates.find(t=>t.objectType===props.objectType)?.fields||[])
const unsupported=computed(()=>catalog.value&&!objectMock?Object.keys(props.profile||{}).filter(key=>!fields.value.some(f=>f.key===key)):[])
async function load(){const token=++generation;loading.value=true;failure.value='';catalog.value=undefined;try{const result=await getProfileTemplates(props.caseId);if(token===generation)catalog.value=result}catch(error){if(token===generation){failure.value='档案模板加载失败，已保留原有内容，请重试。';if(axios.isAxiosError(error)&&error.response?.status===403)emit('forbidden')}}finally{if(token===generation)loading.value=false}}
function field(key:string,value:string){if(!props.disabled)emit('update:profile',{...props.profile,[key]:value})}
function addTag(){if(props.disabled)return;const value=tagDraft.value.trim();tagError.value='';if(!value||value.length>32){tagError.value='请输入 1–32 字的标签';return}if((props.tags||[]).includes(value)){tagError.value='该标签已存在';return}if((props.tags||[]).length>=10){tagError.value='最多 10 个标签';return}emit('update:tags',[...(props.tags||[]),value]);tagDraft.value=''}
function removeTag(value:string){if(!props.disabled)emit('update:tags',(props.tags||[]).filter(tag=>tag!==value))}
async function clearUnsupported(){if(props.disabled)return;try{await ElMessageBox.confirm('只移除下方不适用于当前类型的档案字段。材料、关系和空间绑定不会改变。','清理不适用字段',{confirmButtonText:'确认清理',cancelButtonText:'取消',type:'warning'})}catch{return}if(!props.disabled)emit('update:profile',Object.fromEntries(Object.entries(props.profile||{}).filter(([key])=>!unsupported.value.includes(key))))}
watch(()=>props.caseId,load,{immediate:true});onBeforeUnmount(()=>generation++)
</script>
<template>
  <section class="object-profile-editor">
    <h3>分类档案</h3><p class="profile-hint">信息由使用者填写，可选填；原始材料请通过“相关材料”上传。</p>
    <p v-if="objectMock" class="profile-hint">模拟模式仅演示标签；分类模板在真实模式加载。</p>
    <p v-if="loading" class="profile-hint">正在加载模板…</p>
    <p v-if="failure" role="alert">{{failure}} <el-button text @click="load">重新加载</el-button></p>
    <el-form-item v-for="f in fields" :key="f.key" :label="f.label"><el-input :model-value="profile?.[f.key]||''" @update:model-value="(value:string)=>field(f.key,value)" type="textarea" :rows="2" :maxlength="f.maxLength" :placeholder="`填写${f.label}`" :disabled="disabled"/></el-form-item>
    <div v-if="unsupported.length" class="profile-conflict" role="alert"><p>当前类型不接受以下旧字段，内容已保留。请切回原类型，或确认清理后再保存。</p><p v-for="key in unsupported" :key="key"><strong>{{key}}</strong>：{{profile?.[key]}}</p><el-button v-if="!disabled" @click="clearUnsupported">清理不适用字段</el-button></div>
    <el-form-item label="整理标签"><div class="profile-tags"><el-tag v-for="tag in tags||[]" :key="tag" :closable="!disabled" @close="removeTag(tag)">{{tag}}</el-tag></div><div v-if="!disabled" class="tag-entry"><el-input v-model="tagDraft" maxlength="32" placeholder="输入整理标签，按回车添加" @keydown.enter.prevent.stop="addTag"/><el-button native-type="button" @click="addTag">添加标签</el-button></div><p v-if="tagError" role="alert">{{tagError}}</p></el-form-item>
    <p class="profile-hint">最多 10 个标签，每个 32 字；标签用于整理，不改变对象的材料关联。</p>
  </section>
</template>
<style scoped>
.object-profile-editor{margin:16px 0;padding-top:8px;border-top:1px solid #8883}.object-profile-editor h3{font-size:15px}.profile-hint{font-size:12px;color:#999;line-height:1.7}.profile-tags{display:flex;gap:6px;flex-wrap:wrap;width:100%;margin-bottom:8px}.profile-tags :deep(.el-tag){height:auto;white-space:normal;overflow-wrap:anywhere;max-width:100%}.tag-entry{display:flex;gap:6px;align-items:center;width:100%}.tag-entry :deep(.el-input){min-width:0;flex:1;margin-bottom:0}.profile-conflict{border:1px solid #d9a343;border-radius:12px;padding:10px;margin-bottom:12px;font-size:12px;overflow-wrap:anywhere;white-space:pre-wrap}
</style>
