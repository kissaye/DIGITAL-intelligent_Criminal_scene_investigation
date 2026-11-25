import http,{responseData} from './http'
import type {Point3D} from '@/types/viewer'
export interface PlaneParameters {distanceThreshold:number;numIterations:number;minInliers:number;maxPlanes:number;voxelSize:number}
export interface PlaneJob {id:string;caseVersionId:string;status:'PENDING'|'RUNNING'|'SUCCEEDED'|'FAILED';parameters:PlaneParameters;algorithmVersion:string;coordinateUnit:string;inputPointCount:number|null;analysisPointCount:number|null;resultCount:number;errorMessage:string|null;createdAt:string;startedAt:string|null;finishedAt:string|null}
export interface PlaneResult {id:string;sequence:number;equation:{a:number;b:number;c:number;d:number};inlierCount:number;inlierRatio:number;boundaryPolygon:Point3D[];bounds:{min:[number,number,number];max:[number,number,number]}}
export interface PlaneResults {analysisId:string;status:string;coordinateUnit:string;inlierRatioDenominator:string;errorMessage:string|null;planes:PlaneResult[]}
const mock=import.meta.env.VITE_USE_MOCK!=='false'
const jobs=new Map<string,PlaneJob>()
export async function createPlaneAnalysis(version:string,value:PlaneParameters):Promise<PlaneJob>{
 const {distanceThreshold,numIterations,minInliers,maxPlanes,voxelSize}=value
 if(!mock)return responseData(await http.post('/api/v1/case-versions/'+version+'/plane-analyses',{distanceThreshold,numIterations,minInliers,maxPlanes,voxelSize}))
 const item:PlaneJob={id:crypto.randomUUID(),caseVersionId:version,status:'PENDING',parameters:{...value},algorithmVersion:'模拟流程',coordinateUnit:'UNKNOWN',inputPointCount:null,analysisPointCount:null,resultCount:0,errorMessage:null,createdAt:new Date().toISOString(),startedAt:null,finishedAt:null}
 jobs.set(item.id,item);sessionStorage.setItem('dici.mock-plane-'+item.id,JSON.stringify(item));return item
}
export async function getPlaneAnalysis(id:string):Promise<PlaneJob>{
 if(!mock)return responseData(await http.get('/api/v1/plane-analyses/'+encodeURIComponent(id)))
 const item=jobs.get(id)||JSON.parse(sessionStorage.getItem('dici.mock-plane-'+id)||'null')
 if(!item)throw new Error('模拟任务不存在')
 return {...item,status:'SUCCEEDED'}
}
export async function getPlaneResults(id:string):Promise<PlaneResults>{
 if(!mock)return responseData(await http.get('/api/v1/plane-analyses/'+encodeURIComponent(id)+'/results'))
 return {analysisId:id,status:'SUCCEEDED',coordinateUnit:'UNKNOWN',inlierRatioDenominator:'ANALYSIS_POINTS',errorMessage:null,planes:[]}
}
