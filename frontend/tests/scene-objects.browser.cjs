// Fixture / Mock browser acceptance. This does not claim real point-cloud spatial validation.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const output = process.env.M11_SCREENSHOTS || path.resolve('tmp/m11-evidence')
const results = { mode:'Mock + HTTP fixtures; no actual point cloud', consoleErrors:[] }
async function run() {
  fs.mkdirSync(output,{recursive:true})
  const browser = await chromium.connectOverCDP('http://127.0.0.1:9225')
  const context=await browser.newContext({viewport:{width:1440,height:900}}),page=await context.newPage()
  page.on('pageerror',e=>results.consoleErrors.push(e.message))
  const resourceErrors=[]
  page.on('console',message=>{if(message.type()==='error')resourceErrors.push(message.text())})
  const caseRecord={id:'case-m11',internalCode:'DEMO',teachingTitle:'模拟对象建档',caseType:'通用场景',difficulty:'基础',courseTags:[],validUntil:null,desensitizationLevel:'HIDE',file:null,createdAt:'2026-11-26',latestVersion:{id:'version-m11',status:'READY',createdAt:'2026-11-26',jobId:null,progress:100,pointCount:null,bounds:null,failureReason:null}}
  await page.goto('http://127.0.0.1:5199')
  await page.evaluate(record=>{localStorage.setItem('dici.access-token','mock-token-'+btoa('admin'));localStorage.setItem('dici.token-type','bearer');localStorage.setItem('dici.mock-cases',JSON.stringify([record]));localStorage.removeItem('dici.m11.objects')},caseRecord)
  const url='http://127.0.0.1:5199/admin/cases/case-m11/objects?versionId=version-m11'
  await page.goto(url)
  await page.locator('iframe').waitFor()
  await page.waitForTimeout(500)
  const dialog=page.getByRole('dialog')
  const save=()=>dialog.getByRole('button',{name:'保存',exact:true}).click()
  const fill=async(code,name)=>{await dialog.getByRole('textbox').nth(0).fill(code);await dialog.getByRole('textbox').nth(1).fill(name)}
  await page.getByRole('button',{name:'点位建档',exact:true}).click()
  await fill('OBJ-P','模拟物品')
  await dialog.getByRole('button',{name:'保存',exact:true}).evaluate(button=>{button.click();button.click()})
  await page.getByRole('button',{name:/OBJ-P · 物品/}).waitFor()
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('dici.m11.objects')).objects.length),1)
  results.pointCreated=true
  results.duplicateSubmitBlocked=true
  await page.getByRole('button',{name:'框选建档',exact:true}).click()
  await fill('OBJ-B','模拟区域')
  await save()
  await page.getByRole('button',{name:/OBJ-B · 物品/}).waitFor()
  results.boxCreated=true
  await page.getByRole('button',{name:'点位建档',exact:true}).click();await fill('OBJ-P','重复编号保留输入');await save()
  await page.getByText('案例内对象编号重复，请修改编号',{exact:true}).waitFor()
  assert.equal(await dialog.getByRole('textbox').nth(1).inputValue(),'重复编号保留输入')
  results.conflictPreservesInput=true
  await dialog.getByRole('button',{name:'取消',exact:true}).click()
  const viewer=page.frameLocator('iframe')
  await viewer.getByRole('button',{name:/OBJ-P/}).click()
  await page.locator('.objects-record h2').filter({hasText:'OBJ-P'}).waitFor()
  results.viewerToListSelected=true
  await page.getByRole('button',{name:/OBJ-B · 物品/}).click()
  await page.waitForTimeout(150)
  assert.match(await viewer.getByRole('button',{name:/OBJ-B/}).getAttribute('style'),/ffc66d|255, 198, 109/)
  results.listToViewerSelected=true
  await page.getByRole('button',{name:'定位',exact:true}).click()
  results.locateTriggered=true
  await page.getByRole('button',{name:'点位绑定',exact:true}).click();await save()
  await page.waitForTimeout(250)
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('dici.m11.objects')).bindings.find(b=>b.object.objectCode==='OBJ-B').geometry.type),'POINT')
  results.bindingUpdated=true
  await page.getByRole('button',{name:'解除绑定',exact:true}).click()
  await page.getByRole('button',{name:'确认',exact:true}).click()
  await page.waitForTimeout(250)
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('dici.m11.objects')).bindings.length),1)
  results.bindingUnlinked=true
  const record=page.locator('.objects-record')
  await record.getByRole('textbox').nth(0).fill('更新后的模拟区域')
  await page.getByRole('button',{name:'保存档案',exact:true}).click()
  await page.waitForTimeout(200)
  results.recordUpdated=await page.evaluate(()=>JSON.parse(localStorage.getItem('dici.m11.objects')).objects.some(o=>o.name==='更新后的模拟区域'))
  await page.waitForTimeout(3300)
  await page.screenshot({path:path.join(output,'objects-desktop.png')})
  await page.getByRole('button',{name:'归档',exact:true}).click();await page.getByRole('button',{name:'确认',exact:true}).click()
  await page.waitForTimeout(200);assert.equal(await page.getByRole('button',{name:'保存档案',exact:true}).count(),0)
  results.archivedReadonly=true
  await page.reload();await page.getByRole('button',{name:/OBJ-P · 物品/}).click()
  assert.equal(await viewer.getByRole('button',{name:/OBJ-P/}).count(),1)
  results.refreshRestored=true
  await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'对象列表',exact:true}).click()
  await page.screenshot({path:path.join(output,'objects-mobile-list.png')})
  await page.getByRole('button',{name:/OBJ-P · 物品/}).click()
  await page.screenshot({path:path.join(output,'objects-mobile-record.png')})
  results.noHorizontalOverflow=await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)
  assert.equal(results.noHorizontalOverflow,true)
  await page.setViewportSize({width:1440,height:900})
  await page.goto('http://127.0.0.1:5201')
  await page.evaluate(()=>{localStorage.setItem('dici.access-token','fixture-token');localStorage.setItem('dici.token-type','bearer')})
  const fixtureObject={id:'object-access',caseId:'case-m11',objectCode:'ACCESS-01',name:'权限测试物品',objectType:'ITEM',description:'',status:'ACTIVE',bindingCount:1}
  const fixtureBinding={id:'binding-access',objectId:'object-access',caseVersionId:'version-m11',geometry:{type:'POINT',position:{x:1,y:2,z:3}},viewerState:null,object:fixtureObject}
  let permission='OWNER', hideFixture=false, emptyFixture=false, omitAccess=false, rejectWrite=false
  const access=()=>({permission,canEdit:permission!=='READ',canManageAccess:permission==='OWNER'})
  await page.route('**/api/v1/**',async route=>{
    const request=route.request(),p=new URL(request.url()).pathname
    let data={}
    if(p.endsWith('/auth/me'))data={id:2,username:'fixture-reader',roles:['ADMIN']}
    else if(p.endsWith('/cases/case-m11'))data=caseRecord
    else if(p.endsWith('/cases/case-m11/versions'))data=[{id:'version-m11',status:'READY'}]
    else if(p.endsWith('/viewer-config'))data={manifestUrl:'/api/v1/viewer-assets/version-m11/metadata.json',forcedDesensitizationRules:hideFixture?[{id:'hide',mode:'HIDE',title:'夹具遮挡',geometry:{type:'BOX',min:[0,0,0],max:[2,2,2]},enforced:false}]:[],objectOverlayPolicy:{coordinateUnit:'UNKNOWN',whenHidePreviewActive:'DISABLE_OVERLAY'}}
    else if(p.endsWith('/object-bindings'))data=[fixtureBinding]
    else if(p.endsWith('/objects'))data={items:emptyFixture?[]:[fixtureObject],total:emptyFixture?0:1,...(omitAccess?{}:{access:access()})}
    else if(p.endsWith('/scene-objects/object-access')&&request.method()==='GET')data=fixtureObject
    else if(p.endsWith('/scene-objects/object-access')&&request.method()==='PUT'){
      if(rejectWrite)return route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({detail:'Case access is not permitted'})})
      data={...fixtureObject,...request.postDataJSON()}
    }
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({data})})
  })
  await page.goto('http://127.0.0.1:5201/admin/cases/case-m11/objects?versionId=version-m11')
  await page.getByText('OWNER · 可编辑',{exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'点位建档',exact:true}).count(),1)
  results.ownerCanEdit=true
  emptyFixture=true;await page.getByLabel('搜索对象').fill('空结果');await page.waitForTimeout(450)
  await page.getByText('暂无符合条件的对象',{exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'点位建档',exact:true}).count(),1)
  results.emptyResultKeepsAccess=true
  emptyFixture=false;permission='EDIT';await page.reload();await page.getByText('EDIT · 可编辑',{exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'单独建立档案',exact:true}).count(),1)
  results.editCanEdit=true
  permission='READ';await page.reload();await page.getByText('READ · 只读',{exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'点位建档',exact:true}).count(),0)
  assert.equal(await page.getByRole('button',{name:'单独建立档案',exact:true}).count(),0)
  await page.getByRole('button',{name:/ACCESS-01 · 物品/}).click()
  assert.equal(await page.getByRole('button',{name:'定位',exact:true}).isEnabled(),true)
  assert.equal(await page.getByRole('button',{name:'保存档案',exact:true}).count(),0)
  results.readCanViewAndLocate=true
  omitAccess=true;await page.reload();await page.getByText('未收到有效权限信息，当前只读。',{exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'点位建档',exact:true}).count(),0)
  results.missingAccessReadonly=true
  omitAccess=false;permission='EDIT';rejectWrite=false;await page.reload();await page.getByRole('button',{name:/ACCESS-01 · 物品/}).click()
  await page.locator('.objects-record').getByRole('textbox').nth(0).fill('撤权时保留的编辑内容')
  permission='READ';rejectWrite=true;await page.getByRole('button',{name:'保存档案',exact:true}).click()
  await page.getByRole('status').filter({hasText:'编辑权限可能已变化'}).waitFor()
  assert.equal(await page.locator('.objects-record').getByRole('textbox').nth(0).inputValue(),'撤权时保留的编辑内容')
  assert.equal(await page.locator('.objects-record').getByRole('textbox').nth(0).isDisabled(),true)
  assert.equal(await page.getByRole('button',{name:'保存档案',exact:true}).count(),0)
  results.revokedWriteLocksAndPreserves=true
  hideFixture=true;rejectWrite=false;await page.reload()
  await page.getByText('遮挡预览启用：',{exact:false}).waitFor()
  results.hideDisablesOverlay=await page.getByText('遮挡预览启用：',{exact:false}).isVisible()
  assert.equal(results.hideDisablesOverlay,true)
  await page.getByRole('button',{name:/ACCESS-01 · 物品/}).click()
  assert.equal(await page.getByRole('button',{name:'定位',exact:true}).isDisabled(),true)
  await page.goto('http://127.0.0.1:5201/admin/cases/case-m11/objects?versionId=other')
  await page.getByText('当前版本不属于此案例，已停止加载',{exact:false}).waitFor()
  results.versionMismatchBlocked=true
  results.consoleMessages=resourceErrors
  await context.close();await browser.close()
  fs.writeFileSync(path.join(output,'assertions.json'),JSON.stringify(results,null,2))
  console.log(JSON.stringify(results,null,2))
}
run().catch(error=>{console.error(error);process.exit(1)})
