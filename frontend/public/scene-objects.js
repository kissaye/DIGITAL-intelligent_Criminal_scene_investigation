/* M11 object interaction is isolated from measurement tools. No point-cloud materials are changed. */
(() => {
  let group, session, preview, values = [], selected = '', blocked = true, detachSelect
  const labels = new Map()
  const post = (type, payload = {}) => parent.postMessage({ source: 'dici-potree', type, ...payload }, location.origin)
  const xyz = p => ({ x: p.x, y: p.y, z: p.z })
  const finite = p => p && [p.x, p.y, p.z].every(n => typeof n === 'number' && Number.isFinite(n))
  const valid = g => g && (g.type === 'POINT' ? finite(g.position) : g.type === 'BOX' && finite(g.center) && finite(g.size) && finite(g.rotation) && Object.values(g.size).every(n => n > 1e-6 && n <= 1000000))
  function cloud() {
    const c = viewer?.scene.pointclouds[0]
    if (!c?.pcoGeometry?.offset) throw new Error('无法确认点云坐标偏移，已停止对象叠加')
    c.updateMatrixWorld(true)
    return c
  }
  function world(p) { const c = cloud(), o = c.pcoGeometry.offset; return c.localToWorld(new THREE.Vector3(p.x-o.x,p.y-o.y,p.z-o.z)) }
  function raw(p) { const c = cloud(), o = c.pcoGeometry.offset, v = c.worldToLocal(p.clone()); return { x:v.x+o.x,y:v.y+o.y,z:v.z+o.z } }
  function boxMatrix(g) {
    const c=cloud(),o=c.pcoGeometry.offset
    return new THREE.Matrix4().multiplyMatrices(c.matrixWorld,new THREE.Matrix4().compose(new THREE.Vector3(g.center.x-o.x,g.center.y-o.y,g.center.z-o.z),new THREE.Quaternion().setFromEuler(new THREE.Euler(g.rotation.x,g.rotation.y,g.rotation.z)),new THREE.Vector3(1,1,1)))
  }
  function dispose(root) {
    if (!root) return
    root.traverse(o => { o.geometry?.dispose(); if (Array.isArray(o.material)) o.material.forEach(m=>m.dispose()); else o.material?.dispose() })
    viewer?.scene.scene.remove(root)
  }
  function clear() { detachSelect?.(); detachSelect=null; dispose(group); group = null; labels.forEach(l=>l.remove()); labels.clear() }
  function cancel() { session?.(); session = null; dispose(preview); preview = null }
  function shape(g, color) {
    const root = new THREE.Group()
    if (g.type === 'POINT') {
      root.position.copy(world(g.position))
      const dot = new THREE.Mesh(new THREE.SphereGeometry(.12,12,8), new THREE.MeshBasicMaterial({ color, depthTest:false }))
      dot.raycast = () => {}; root.add(dot)
    } else {
      root.matrixAutoUpdate=false;root.matrix.copy(boxMatrix(g))
      const geometry = new THREE.BoxGeometry(g.size.x,g.size.y,g.size.z)
      const edges = new THREE.EdgesGeometry(geometry); geometry.dispose()
      const line = new THREE.LineSegments(edges,new THREE.LineBasicMaterial({color,depthTest:true})); line.raycast=()=>{}; root.add(line)
    }
    viewer.scene.scene.add(root); return root
  }
  function attachSelection() {
    const canvas=viewer.renderer.domElement;let down
    const start=e=>{if(e.button===0)down={x:e.clientX,y:e.clientY}}
    const end=e=>{
      if(blocked||session||e.button!==0||!down||Math.hypot(e.clientX-down.x,e.clientY-down.y)>4)return
      down=null
      const rect=canvas.getBoundingClientRect(),caster=new THREE.Raycaster()
      caster.setFromCamera(new THREE.Vector2((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1),viewer.scene.getActiveCamera())
      let nearest=null,distance=Infinity
      for(const b of values){
        const g=b.geometry,center=world(g.type==='POINT'?g.position:g.center);let hit
        if(g.type==='POINT')hit=caster.ray.intersectSphere(new THREE.Sphere(center,.2),new THREE.Vector3())
        else{
          const matrix=boxMatrix(g)
          const inverse=matrix.clone();if(inverse.invert)inverse.invert();else inverse.getInverse(matrix)
          const local=caster.ray.clone().applyMatrix4(inverse),half=new THREE.Vector3(g.size.x/2,g.size.y/2,g.size.z/2)
          hit=local.intersectBox(new THREE.Box3(half.clone().negate(),half),new THREE.Vector3());if(hit)hit.applyMatrix4(matrix)
        }
        if(hit&&hit.distanceTo(caster.ray.origin)<distance){nearest=b.id;distance=hit.distanceTo(caster.ray.origin)}
      }
      if(nearest)post('object-selected',{id:nearest})
    }
    canvas.addEventListener('pointerdown',start);canvas.addEventListener('pointerup',end)
    detachSelect=()=>{canvas.removeEventListener('pointerdown',start);canvas.removeEventListener('pointerup',end)}
  }
  function render() {
    clear()
    if (blocked) return
    if (mock) {
      values.forEach((b,i)=>{
        const button=document.createElement('button');button.textContent=`${b.object.objectCode} · ${b.object.name}（模拟标注）`
        Object.assign(button.style,{position:'absolute',left:'36%',top:`${34+i*9}%`,maxWidth:'28%',border:`1px solid ${selected===b.id?'#ffc66d':'#73bfff'}`,background:'#182333',color:'#fff',borderRadius:'10px',padding:'10px'})
        button.addEventListener('click',()=>post('object-selected',{id:b.id}));document.body.appendChild(button);labels.set(b.id,button)
      });return
    }
    if (!viewer) return
    group = new THREE.Group(); viewer.scene.scene.add(group)
    for (const b of values) {
      const item = shape(b.geometry,b.id===selected?0xffc66d:0x73bfff)
      viewer.scene.scene.remove(item); group.add(item)
      const button=document.createElement('button'); button.textContent=`${b.object.objectCode} · ${b.object.name}`
      Object.assign(button.style,{position:'absolute',zIndex:3,background:'#182333e8',border:`1px solid ${b.id===selected?'#ffc66d':'#73bfff'}`,color:'#fff',padding:'5px 9px',borderRadius:'9px',maxWidth:'220px',overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap',cursor:'pointer'})
      button.addEventListener('click',()=>post('object-selected',{id:b.id}));document.body.appendChild(button);labels.set(b.id,button)
    }
    attachSelection()
  }
  function updateLabels() {
    if (!mock && viewer && !blocked) {
      const camera=viewer.scene.getActiveCamera(), canvas=viewer.renderer.domElement, rect=canvas.getBoundingClientRect()
      for (const b of values) {
        const label=labels.get(b.id);if(!label)continue
        const p=world(b.geometry.type==='POINT'?b.geometry.position:b.geometry.center).project(camera)
        label.style.display=Math.abs(p.x)<=1&&Math.abs(p.y)<=1&&p.z<=1&&p.z>=-1?'block':'none'
        label.style.left=`${rect.left+(p.x+1)*rect.width/2}px`;label.style.top=`${rect.top+(1-p.y)*rect.height/2}px`
      }
    }
  }
  function drawPoint() {
    cancel()
    if (mock) return post('object-drawn',{geometry:{type:'POINT',position:{x:1,y:2,z:3}}})
    const canvas=viewer.renderer.domElement;let down
    const start=e=>{if(e.button===0)down={x:e.clientX,y:e.clientY}}
    const end=e=>{
      if(e.button!==0||!down||Math.hypot(e.clientX-down.x,e.clientY-down.y)>4)return
      down=null
      const r=canvas.getBoundingClientRect(),mouse=new THREE.Vector2(e.clientX-r.left,e.clientY-r.top)
      const hit=Potree.Utils.getMousePointCloudIntersection(mouse,viewer.scene.getActiveCamera(),viewer,viewer.scene.pointclouds,{pickClipped:true})
      if(!hit?.location)return post('tool-status',{message:'未选中有效点云，请重新选择'})
      const geometry={type:'POINT',position:raw(hit.location)};cancel();post('object-drawn',{geometry})
    }
    const key=e=>{if(e.key==='Escape'){cancel();post('tool-status',{message:'已取消对象定位'})}}
    const right=e=>{e.preventDefault();cancel()}
    canvas.addEventListener('pointerdown',start);canvas.addEventListener('pointerup',end);canvas.addEventListener('contextmenu',right);window.addEventListener('keydown',key)
    session=()=>{canvas.removeEventListener('pointerdown',start);canvas.removeEventListener('pointerup',end);canvas.removeEventListener('contextmenu',right);window.removeEventListener('keydown',key)}
    post('tool-status',{message:'请单击真实点云，为对象选择点位；Esc 取消'})
  }
  function drawBox() {
    cancel()
    if(mock)return post('object-drawn',{geometry:{type:'BOX',center:{x:1,y:2,z:3},size:{x:2,y:3,z:4},rotation:{x:0,y:0,z:0}}})
    const box=viewer.volumeTool.startInsertion({clip:false,name:'对象待绑定包围框'});box.showVolumeLabel=false
    const drop=()=>{
      box.updateMatrixWorld(true)
      const c=cloud(),inverse=c.matrixWorld.clone();if(inverse.invert)inverse.invert();else inverse.getInverse(c.matrixWorld)
      const local=new THREE.Matrix4().multiplyMatrices(inverse,box.matrixWorld),position=new THREE.Vector3(),quaternion=new THREE.Quaternion(),scale=new THREE.Vector3()
      local.decompose(position,quaternion,scale)
      const offset=c.pcoGeometry.offset,rotation=new THREE.Euler().setFromQuaternion(quaternion)
      const geometry={type:'BOX',center:{x:position.x+offset.x,y:position.y+offset.y,z:position.z+offset.z},size:xyz(scale),rotation:xyz(rotation)}
      cancel();if(valid(geometry))post('object-drawn',{geometry});else post('tool-status',{message:'包围框尺寸无效，请重新绘制'})
    }
    const key=e=>{if(e.key==='Escape')cancel()},right=e=>{e.preventDefault();cancel()}
    box.addEventListener('drop',drop);window.addEventListener('keydown',key);viewer.renderer.domElement.addEventListener('contextmenu',right)
    session=()=>{
      box.removeEventListener('drop',drop);window.removeEventListener('keydown',key);viewer.renderer.domElement.removeEventListener('contextmenu',right)
      viewer.scene.removeVolume(box)
      box.traverse(o=>{o.geometry?.dispose();if(Array.isArray(o.material))o.material.forEach(m=>m.dispose());else o.material?.dispose()})
    }
  }
  addEventListener('message',e=>{
    if(e.source!==parent||e.origin!==location.origin||e.data?.source!=='dici-parent'||e.data.type!=='scene-object')return
    const {action,value}=e.data
    try {
      if(action==='clear'){cancel();clear();values=[];return}
      if(action==='cancel'){cancel();return}
      if(action==='set'){
        if(!value||!Array.isArray(value.bindings)||value.bindings.length>10000||typeof value.blocked!=='boolean'||!value.bindings.every(b=>typeof b.id==='string'&&typeof b.objectId==='string'&&b.object?.status==='ACTIVE'&&typeof b.object.name==='string'&&typeof b.object.objectCode==='string'&&valid(b.geometry)))return
        blocked=value.blocked;values=blocked?[]:value.bindings;selected=typeof value.selected==='string'?value.selected:'';render();return
      }
      if(blocked)return
      if(action==='draw-point')drawPoint()
      if(action==='draw-box')drawBox()
      if(action==='preview'&&valid(value?.geometry)){dispose(preview);preview=mock?null:shape(value.geometry,0xffc66d)}
      if(action==='locate'){
        const b=values.find(b=>b.id===value?.id);if(!b||mock)return
        const target=world(b.geometry.type==='POINT'?b.geometry.position:b.geometry.center),view=viewer.scene.view
        view.position.copy(target.clone().add(new THREE.Vector3(8,8,8)));view.lookAt(target)
      }
    }catch{clear();post('tool-status',{message:'对象图形暂不可用：请检查点云坐标变换'})}
  })
  const timer=setInterval(updateLabels,80)
  addEventListener('pagehide',()=>{clearInterval(timer);cancel();clear()})
})()
