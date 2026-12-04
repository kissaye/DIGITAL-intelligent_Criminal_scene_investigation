<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { getMaterialContent } from '@/api/evidence'
import type { MaterialSummary } from '@/types/evidence'

const props=defineProps<{material:MaterialSummary}>()
const previewOpen=ref(false),loading=ref(false),url=ref(''),contentType=ref('')
let controller:AbortController|undefined,request=0
const previewable=computed(()=>['application/pdf','image/jpeg','image/png'].includes(props.material.contentType))
const image=computed(()=>contentType.value.startsWith('image/'))
function cleanup(){controller?.abort();controller=undefined;request++;if(url.value)URL.revokeObjectURL(url.value);url.value='';contentType.value=''}
async function content(mode:'preview'|'download'){
  cleanup();const token=++request;controller=new AbortController();loading.value=true
  try{const result=await getMaterialContent(props.material.id,props.material.originalName,controller.signal);if(token!==request)return;const objectUrl=URL.createObjectURL(result.blob)
    if(mode==='preview'){url.value=objectUrl;contentType.value=result.contentType;previewOpen.value=true}
    else{const anchor=document.createElement('a');anchor.href=objectUrl;anchor.download=result.filename;anchor.rel='noopener';anchor.click();setTimeout(()=>URL.revokeObjectURL(objectUrl),1000)}
  }catch(error){if((error as Error).name!=='CanceledError')ElMessage.error(error instanceof Error?error.message:'材料内容读取失败')}finally{if(token===request)loading.value=false}
}
watch(()=>props.material.id,()=>{previewOpen.value=false;cleanup()})
watch(previewOpen,value=>{if(!value)cleanup()})
onBeforeUnmount(cleanup)
</script>
<template><span class="actions"><el-button v-if="previewable" text :loading="loading" @click="content('preview')">预览</el-button><el-tooltip v-else content="DOCX、XLSX 本轮仅支持下载"><span><el-button text disabled>在线预览</el-button></span></el-tooltip><el-button text :loading="loading" @click="content('download')">下载</el-button></span><el-dialog v-model="previewOpen" title="受控材料预览" width="min(960px,96vw)" destroy-on-close><div class="preview"><img v-if="image&&url" :src="url" alt="材料图片预览"/><iframe v-else-if="url" :src="url" title="PDF 材料预览" sandbox="" referrerpolicy="no-referrer"/></div><p class="notice">预览内容来自当前登录会话取得的临时浏览器地址；关闭后立即释放。</p></el-dialog></template>
<style scoped>.actions{display:inline-flex;gap:2px}.preview{height:min(72vh,760px);display:grid;place-items:center;background:#202124;border-radius:16px;overflow:hidden}.preview img{max-width:100%;max-height:100%;object-fit:contain}.preview iframe{width:100%;height:100%;border:0;background:white}.notice{color:#6e6e73;font-size:12px}@media(max-width:520px){.preview{height:60vh}}</style>
