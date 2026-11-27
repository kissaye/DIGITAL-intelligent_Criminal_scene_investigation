<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

type HighlightRule = { id: string; type: 'HIDE'|'DELETE'; title: string; range: {min:number[];max:number[]} }
const props = defineProps<{ manifestUrl: string; mock: boolean; masks?: Array<{ id: string; type: 'HIDE' | 'DELETE'; title: string; range: { min: [number, number, number]; max: [number, number, number] }; enforced: boolean }>; hidePreview?: boolean; selectedRule?: HighlightRule }>()
const emit = defineEmits<{
  objectDrawn: [value: import('@/types/sceneObject').ObjectGeometry]
  objectSelected: [id: string]
  volume: [value: {center:{x:number;y:number;z:number};size:{x:number;y:number;z:number};rotation:{x:number;y:number;z:number}}]
  profile: [value:{points:Array<{x:number;y:number;z:number}>}]
  polygon: [value: {points: Array<{x:number;y:number;z:number}>}]
  loaded: []
  error: [message: string]
  camera: [state: Record<string, unknown>]
  pick: [point: { x: number; y: number; z: number }]
  measurement: [points: { startPoint: { x: number; y: number; z: number }; endPoint: { x: number; y: number; z: number } }]
  area: [area: { center: [number, number, number]; size: [number, number, number]; rotation: [number, number, number] }]
}>()
const frame = ref<HTMLIFrameElement>()
const status = ref('正在初始化 Viewer…')
const src = computed(() => `/potree-viewer.html?mock=${props.mock ? '1' : '0'}`)
function send(type: string, payload: Record<string, unknown> = {}) { frame.value?.contentWindow?.postMessage({ source: 'dici-parent', type, ...payload }, window.location.origin) }
let objectState: Record<string, unknown> | undefined
function sceneObjectAction(action: string, value: Record<string, unknown> = {}) {
  if (action === 'set') objectState = JSON.parse(JSON.stringify(value))
  send('scene-object', { action, value: JSON.parse(JSON.stringify(value)) })
}
function objectMessage(event: MessageEvent) {
  if (event.source !== frame.value?.contentWindow || event.origin !== window.location.origin || event.data?.source !== 'dici-potree') return
  const d = event.data
  if (d.type === 'loaded' && objectState) sceneObjectAction('set', objectState)
  if (d.type === 'object-selected' && !objectState?.blocked && typeof d.id === 'string' && Array.isArray(objectState?.bindings) && objectState.bindings.some(b => b.id === d.id)) emit('objectSelected', d.id)
  if (d.type === 'object-drawn') {
    const g = d.geometry
    const p = (v: any) => v && [v.x,v.y,v.z].every((n: unknown) => typeof n === 'number' && Number.isFinite(n))
    if (g?.type === 'POINT' && p(g.position)) emit('objectDrawn', { type: 'POINT', position: { x:g.position.x,y:g.position.y,z:g.position.z } })
    if (g?.type === 'BOX' && p(g.center) && p(g.size) && p(g.rotation) && [g.size.x,g.size.y,g.size.z].every(n => n>1e-6&&n<=1000000)) emit('objectDrawn', JSON.parse(JSON.stringify(g)))
  }
}
onMounted(() => window.addEventListener('message', objectMessage))
onBeforeUnmount(() => window.removeEventListener('message', objectMessage))
let latestPlaneOverlays: unknown
function setPlaneOverlays(value: unknown){latestPlaneOverlays=JSON.parse(JSON.stringify(value));send('plane-overlays',{value:latestPlaneOverlays})}
function restorePlaneOverlays(event:MessageEvent){if(event.source===frame.value?.contentWindow&&event.origin===window.location.origin&&event.data?.source==='dici-potree'&&event.data.type==='loaded'&&latestPlaneOverlays)send('plane-overlays',{value:latestPlaneOverlays})}
onMounted(()=>window.addEventListener('message',restorePlaneOverlays))
onBeforeUnmount(()=>window.removeEventListener('message',restorePlaneOverlays))
function resetView() { send('reset') }
function startPointPick() { send('pick-point') }
function startMeasurement() { send('measure') }
function startVolume(){send('volume')}
function volumeAction(action:string,value:unknown={}){send('volume-'+action,JSON.parse(JSON.stringify(value)))}
function startProfile(){send('profile')}
function profileAction(action:string,value:Record<string,unknown>={}){send('profile-'+action,JSON.parse(JSON.stringify(value)))}
function startPolygon(){send('polygon')}
function polygonAction(action:string){send('polygon-'+action)}
function startArea() { send('area') }
function syncMasks() { send('set-desensitization-masks', { masks: JSON.parse(JSON.stringify(props.masks || [])), hidePreview: props.hidePreview === true, selectedRule: props.selectedRule ? JSON.parse(JSON.stringify(props.selectedRule)) : null }) }
// manifestUrl 由后端受控下发，必须保持为同源的 /api 相对路径；不传递 Token 或原始点云路径。
function load() { if (props.mock) send('load-mock'); else if (props.manifestUrl) send('load', { manifestUrl: props.manifestUrl }); else emit('error', '后端未返回受控点云清单地址，无法加载 Viewer。') }
function message(event: MessageEvent) { if (event.source !== frame.value?.contentWindow || event.origin !== window.location.origin || event.data?.source !== 'dici-potree') return; if (event.data.type === 'ready') load(); if (event.data.type === 'loaded') { status.value = 'Viewer 已就绪'; syncMasks(); emit('loaded') } if (event.data.type === 'error') { status.value = '加载失败'; emit('error', event.data.message || 'Potree 加载失败') } if (event.data.type === 'tool-status' && event.data.message) status.value = event.data.message; if (event.data.type === 'camera') emit('camera', event.data.camera || {}) ; if (event.data.type === 'pick') emit('pick', event.data.point); if (event.data.type === 'measurement' && event.data.startPoint && event.data.endPoint) emit('measurement', { startPoint: event.data.startPoint, endPoint: event.data.endPoint }); if(event.data.type==='volume'&&event.data.center&&event.data.size&&event.data.rotation)emit('volume',{center:event.data.center,size:event.data.size,rotation:event.data.rotation}); if(event.data.type==='profile'&&Array.isArray(event.data.points))emit('profile',{points:event.data.points.map((p:{x:number;y:number;z:number})=>({x:p.x,y:p.y,z:p.z}))}); if(event.data.type==='polygon'&&Array.isArray(event.data.points))emit('polygon',{points:event.data.points.map((point:{x:number;y:number;z:number})=>({x:point.x,y:point.y,z:point.z}))}); if (event.data.type === 'area') emit('area', event.data.area) }
onMounted(() => { window.addEventListener('message', message); frame.value?.addEventListener('load', load) })
onBeforeUnmount(() => window.removeEventListener('message', message))
watch(() => props.manifestUrl, load)
watch(() => [props.masks, props.hidePreview, props.selectedRule], syncMasks, { deep: true })
defineExpose({ sceneObjectAction, setPlaneOverlays, resetView, startPointPick, startMeasurement, startArea, startPolygon, polygonAction, startProfile, profileAction, startVolume, volumeAction, status })
</script>
<template><div class="potree-frame"><iframe ref="frame" :src="src" title="Potree 点云浏览器" sandbox="allow-scripts allow-same-origin" /><span class="viewer-status">{{ status }}</span></div></template>
<style scoped>.potree-frame { position: relative; width: 100%; height: 100%; background: #101827; }.potree-frame iframe { width: 100%; height: 100%; border: 0; }.viewer-status { position: absolute; left: 12px; bottom: 10px; padding: 5px 8px; color: #d7e5f6; background: rgb(8 18 32 / 75%); border-radius: 4px; font-size: 12px; }</style>
