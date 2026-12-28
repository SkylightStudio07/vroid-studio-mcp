const el=id=>document.getElementById(id);

export function bindGear(vrm,doc) {
  const slices=[];
  for(const key of ['innerLocks','templeLocks']) {
    const locks=el(key);
    if(!locks) continue;
    const mesh=doc.meshes[2];
    for(const [id,part] of Object.entries(mesh.extras[key])) {
      const name=doc.materials[mesh.primitives[id].material].name;
      const count=slices.length;
      vrm.scene.traverse(o=>{
        if(!o.isMesh || ![o.material].flat().some(m=>m.name===name)) return;
        const extra=mesh.extras.earLocks?.[id]?.addedTriangles??0;
        if(o.geometry.index.count!==part.parentIndices+3*(part.addedTriangles+extra))
          throw Error('Unexpected lock topology');
        slices.push([o,part.parentIndices,locks]);
      });
      if(slices.length===count) throw Error('Missing lock '+name);
    }
  }
  const joints=JSON.parse(el('gripPose').textContent).joints.map(q=>{
    const bone=vrm.scene.getObjectByName(q.name);
    if(!bone) throw Error('Missing grip joint '+q.name);
    return {bone,rest:bone.quaternion.clone(),target:[q.x,q.y,q.z,q.w]};
  });
  const props=[],others=[];
  vrm.scene.traverse(o=>{
    if(!o.isMesh) return;
    if(o.morphTargetDictionary?.WrenchTravel!==undefined) props.push(o);
    else others.push([o,o.visible]);
  });
  if(!props.length) throw Error('Missing wrench');
  return ()=>{
    for(const [o,n,locks] of slices) o.geometry.setDrawRange(0,locks.checked?Infinity:n);
    const shown=el('wrench').checked,solo=el('isolate').checked;
    const mm=el('travel').valueAsNumber;
    const angle=-2*Math.PI*mm*8.6/24;
    const weights=[mm/7,(1-Math.cos(angle))/2,Math.max(0,Math.sin(angle)),Math.max(0,-Math.sin(angle))];
    el('millimeters').value=mm.toFixed(1)+' mm';
    for(const {bone,rest,target} of joints) {
      if(shown) bone.quaternion.fromArray(target);
      else bone.quaternion.copy(rest);
    }
    for(const o of props) {
      o.visible=shown;
      for(const [i,n] of ['WrenchTravel','WrenchHalfTurn','WrenchSin','WrenchSinReverse'].entries())
        o.morphTargetInfluences[o.morphTargetDictionary[n]]=weights[i];
    }
    for(const [o,visible] of others) o.visible=visible && !(solo && shown);
  };
}
