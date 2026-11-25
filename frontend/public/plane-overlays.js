window.createPlaneOverlays=function(viewer,THREE){
 let group=null;
 function clear(){if(!group)return;group.traverse(object=>{object.geometry?.dispose();if(Array.isArray(object.material))object.material.forEach(material=>material.dispose());else object.material?.dispose()});viewer.scene.scene.remove(group);group=null}
 function update(value){
  clear();
  if(viewer.scene.volumes.some(volume=>volume.clip))return;
  const cloud=viewer.scene.pointclouds[0],offset=cloud?.pcoGeometry?.offset||cloud?.geometry?.offset;
  if(!cloud||!offset)throw new Error('无法确认点云坐标偏移，已禁用平面叠加');
  group=new THREE.Group();
  value.planes.forEach((plane,index)=>{
   if(value.hidden.includes(plane.id))return;
   const points=plane.boundaryPolygon.map(p=>cloud.localToWorld(new THREE.Vector3(p.x-offset.x,p.y-offset.y,p.z-offset.z)));
   if(points.length<3)return;
   const origin=points[0],positions=[];
   for(let i=1;i<points.length-1;i++)for(const p of [origin,points[i],points[i+1]])positions.push(p.x-origin.x,p.y-origin.y,p.z-origin.z);
   const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));geometry.computeVertexNormals();
   const selected=value.selected===plane.id,color=[0x61b9ff,0xffc66d,0xb9d98b,0xd4a5ff][index%4];
   const mesh=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({color,transparent:true,opacity:selected?.48:.2,side:THREE.DoubleSide,depthWrite:false}));
   mesh.position.copy(origin);mesh.raycast=()=>{};
   const lineGeometry=new THREE.BufferGeometry().setFromPoints([...points,points[0]].map(p=>p.clone().sub(origin)));
   const line=new THREE.Line(lineGeometry,new THREE.LineBasicMaterial({color:selected?0xffffff:color}));line.position.copy(origin);line.raycast=()=>{};
   group.add(mesh,line);
  });
  viewer.scene.scene.add(group);
 }
 return {update,clear};
};
