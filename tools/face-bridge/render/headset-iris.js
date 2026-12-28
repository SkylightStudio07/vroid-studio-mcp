import * as T from 'three';

const el=id=>document.getElementById(id);
export async function bindAxis(vrm,parser) {
  const toggle=el('axis');
  if(!toggle) return ()=>{};
  const parent=parser.json.materials[1].extras.axisParent;
  const prior=await parser.getDependency('texture',parent.texture);
  const honey=el('honey');
  const ruby=honey?await parser.getDependency('texture',parser.json.materials[1].extras.honeyParent):null;
  const old=await parser.getDependency('accessor',parent.position);
  const slots=[];
  vrm.scene.traverse(o=>{
    if(o.isMesh && o.material.name?.includes('_Axis40b')) slots.push(o);
  });
  if(slots.length!==1) throw Error('Expected one aligned iris mesh');
  const [{geometry,material}]=slots;
  const {map,shadeMultiplyTexture}=material,position=geometry.attributes.position;
  if(old.count!==position.count) throw Error('Mismatched parent position stream');
  prior.colorSpace=map.colorSpace;
  prior.needsUpdate=true;
  if(ruby) {
    ruby.colorSpace=map.colorSpace;
    ruby.needsUpdate=true;
  }
  return ()=>{
    const on=toggle.checked;
    if(honey) honey.disabled=!on;
    const base=on && honey && !honey.checked;
    geometry.setAttribute('position',on?position:old);
    material.map=base?ruby:on?map:prior;
    material.shadeMultiplyTexture=base?ruby:on?shadeMultiplyTexture:prior;
  };
}

export function bindHeadsetIris(vrm,redraw,updateLids) {
  const head=vrm.humanoid.getRawBoneNode('head');
  const eyes=['rightEye','leftEye'].map(k=>vrm.humanoid.getRawBoneNode(k));
  const [material,...extra]=vrm.materials.filter(m=>!m.isOutline && m.name.includes('_EyeIris_00_EYE'));
  if(!material || extra.length || material.map?.image.width!==2048 || material.map.image.height!==1024)
    throw Error('Expected one Headset 2048 × 1024 iris map');
  const drift=new T.Vector4(),mix=new T.Vector4(),lids=new T.Vector2();
  const active={value:true},gold39={value:false},inset={value:.098},honey44={value:false};
  const previous=material.onBeforeCompile.bind(material);
  material.onBeforeCompile=(program,renderer)=>{
    previous(program,renderer);
    Object.assign(program.uniforms,{
      goldEnabled:active,gold39,honey44,goldInset:inset,goldDrift:{value:drift},goldSettings:{value:mix},goldLids:{value:lids}
    });
    const lit='diffuseColor *= sampledDiffuseColor;';
    const shade='texture2D( shadeMultiplyTexture, shadeMultiplyTextureUv ).rgb';
    if(!program.fragmentShader.includes(lit) || !program.fragmentShader.includes(shade))
      throw Error('Unexpected iris shader');
    program.fragmentShader=`
      uniform bool goldEnabled,gold39,honey44;
      uniform float goldInset;
      uniform vec4 goldDrift,goldSettings;
      uniform vec2 goldLids;
      ${el('irisShader').textContent}
    `+program.fragmentShader.replace(lit,`
      float closure=mapUv.x<.5 ? goldLids.x : goldLids.y;
      float visibility=goldEnabled ? 1.-smoothstep(.84,.995,closure) : 0.;
      if(visibility>0.) {
        vec2 delta=mapUv.x<.5 ? goldDrift.xy : goldDrift.zw;
        vec3 gold=gold39?headsetPigment(mapUv,delta,closure,goldSettings,goldInset,honey44):headsetIris(mapUv,delta,closure,goldSettings);
        sampledDiffuseColor.rgb=mix(sampledDiffuseColor.rgb,sRGBTransferEOTF(vec4(clamp(gold,0.,1.),1.)).rgb,visibility);
      }
      ${lit}
    `).replace(shade,`(visibility>0. ? sampledDiffuseColor.rgb : ${shade})`);
  };
  material.customProgramCacheKey=()=>'headset31-'+material.uuid;
  const inv=new T.Quaternion(),view=new T.Vector3(),light=new T.Vector3(),key=new T.Vector3();
  const {clamp,smoothstep}=T.MathUtils;
  let face;
  vrm.scene.traverse(o=>{if(o.morphTargetDictionary?.SignatureClosed!==undefined) face=o});
  const weight=k=>face.morphTargetInfluences[face.morphTargetDictionary[k]]??0;
  const panel=el('irisControls');
  function labels() {
    for(const output of panel.querySelectorAll('output')) {
      const id=output.getAttribute('for');
      output.value=el(id).value+(id.startsWith('aim')?'°':'%');
    }
  }
  labels();
  panel.oninput=()=>{labels();redraw()};
  el('resetIris').onclick=()=>{
    for(const field of panel.querySelectorAll('input')) {
      if(field.type==='checkbox') field.checked=field.defaultChecked;
      else field.value=field.defaultValue;
    }
    labels();
    redraw();
  };
  return (camera,sun)=>{
    inset.value=material.name.includes('_Axis40b') && (el('axis')?.checked??true)?0:.098;
    active.value=el('iris').checked;
    honey44.value=material.name.includes('_Honey44') && inset.value===0 && (el('honey')?.checked??true);
    gold39.value=material.name.includes('_HeadsetGold39') && (el('aperture')?.checked??true);
    if(!active.value && !updateLids) return;
    const travel=el('glide').valueAsNumber/100;
    for(const [i,eye] of eyes.entries()) {
      eye.getWorldQuaternion(inv).invert();
      camera.getWorldDirection(view).negate().applyQuaternion(inv);
      light.copy(sun.position).normalize().applyQuaternion(inv);
      drift.setComponent(i*2,travel*clamp(.126*view.x+.095*light.x,-.135,.135));
      drift.setComponent(i*2+1,travel*clamp(.061-.122*view.y-.088*light.y,-.09,.105));
    }
    head.getWorldQuaternion(inv).invert();
    key.copy(sun.position).normalize().applyQuaternion(inv);
    const power=.54+.46*smoothstep(.5+.6*key.z,0,1);
    mix.set(power*el('amber').valueAsNumber/100,el('ring').valueAsNumber/100,
      power*el('spark').valueAsNumber/100,key.x);
    const common=weight('Fcl_EYE_Close')+weight('SignatureClosed')+weight('SmirkClosed')+weight('TalkWarmClosed');
    lids.set(clamp(common+weight('Fcl_EYE_Close_R')+weight('WinkRight'),0,1),
             clamp(common+weight('Fcl_EYE_Close_L')+weight('WinkLeft'),0,1));
    updateLids?.(lids,key);
  };
}
