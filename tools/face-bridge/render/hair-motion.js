import * as T from 'three';

// Run after the static captures so spring state cannot affect the reference views.
export function exerciseHair(vrm) {
  const rig = vrm.humanoid, manager = vrm.springBoneManager;
  const head = rig.getNormalizedBoneNode('head');
  const names = ['VI_Centre', 'VI_East', 'VI_West'];
  const chains = names.map(name => [...manager.joints]
    .filter(j => j.bone.name.startsWith(name+'_'))
    .sort((a,b) => a.bone.name.localeCompare(b.bone.name)));
  if (chains.some(chain => chain.length !== 10 || !chain.every(j => j.child && j.colliderGroups.length)))
    throw Error('Expected three skinned hair chains with colliders');
  rig.resetNormalizedPose();
  rig.update();
  vrm.scene.updateMatrixWorld(true);
  manager.reset();
  const local = j => head.worldToLocal(j.child.getWorldPosition(new T.Vector3()));
  const rest = chains.map(c => local(c.at(-1)));
  const results = names.map(name => ({name, peakMm:0, finalMm:0, minGapMm:Infinity, contacts:0}));
  const history = [];
  for (let frame=0; frame<210; frame++) {
    const t = Math.min(frame/119,1);
    const angle = Math.sin(2*Math.PI*t)*Math.sin(Math.PI*t)**2;
    head.rotation.set(.08*Math.sin(Math.PI*t)**2, .38*angle, .09*angle);
    rig.update();
    vrm.scene.updateMatrixWorld(true);
    manager.update(1/60);
    vrm.scene.updateMatrixWorld(true);
    const tips = chains.map((chain,i) => {
      const result = results[i];
      for(const joint of chain) {
        const point = joint.child.getWorldPosition(new T.Vector3());
        for(const group of joint.colliderGroups) for(const collider of group.colliders) {
          const gap = collider.shape.calculateCollision(collider.colliderMatrix,point,joint.settings.hitRadius,new T.Vector3())*1000;
          if (!Number.isFinite(gap)) throw Error('Invalid joint position');
          result.minGapMm = Math.min(result.minGapMm,gap);
          if (gap < -.25) result.contacts++;
        }
      }
      const tip = local(chain.at(-1));
      result.finalMm = rest[i].distanceTo(tip)*1000;
      result.peakMm = Math.max(result.peakMm,result.finalMm);
      return tip.toArray().map(x=>Math.round(x*10000)/10);
    });
    history.push(tips);
  }
  if (results.some(r=>!Number.isFinite(r.minGapMm) || !(r.peakMm>1) || r.peakMm>1000))
    throw Error('Invalid spring travel');
  return {fps:60, results, headLocalTipsMm:history};
}
