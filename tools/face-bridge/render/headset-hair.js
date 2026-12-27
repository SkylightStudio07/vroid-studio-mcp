import * as T from 'three';

export function bindHeadsetHair(vrm,redraw) {
  const el=id=>document.getElementById(id);
  const head=vrm.humanoid.getRawBoneNode('head');
  const eyes=['leftEye','rightEye'].map(name=>vrm.humanoid.getRawBoneNode(name));
  const frame=new T.Matrix4(),key=new T.Vector3(),view=new T.Vector3(),control=new T.Vector3();
  const shader=el('hairShader').textContent;
  const plume=new T.Vector2();
  const fixedFlow=!!el('aperture') || !!el('linework');
  if(fixedFlow) {
    plume.set(1,.88);
    vrm.scene.traverse(o=>{
      const flow=o.geometry?.getAttribute('uv1');
      if(flow) o.geometry.setAttribute('flowData',flow);
    });
  }
  const count=[0,0,0];
  for(const m of vrm.materials) {
    if(m.isOutline || !m.map) continue;
    const group=Number(/^FaceBridge_(0[1-5]|1[567])_/.exec(m.name)?.[1]);
    if(!group) continue;
    const kind=group<5?0:group===5?1:2;
    count[kind]++;
    const previous=m.onBeforeCompile.bind(m);
    m.onBeforeCompile=(program,renderer)=>{
      previous(program,renderer);
      const flow=kind===2 && (fixedFlow || el('flowLight'));
      if(flow) {
        program.uniforms.plume={value:plume};
        program.vertexShader='attribute vec2 flowData; varying float cavity;\n'+
          program.vertexShader.replace(/void main\s*\(\s*\)\s*\{/,m=>m+'\n cavity=flowData.x;\n');
      }
      Object.assign(program.uniforms,{
        viewToHair:{value:frame},hairKey:{value:key},hairView:{value:view},hairConfig:{value:control}
      });
      const hook='gl_FragColor = vec4( col, diffuseColor.a );';
      const i=program.fragmentShader.lastIndexOf(hook);
      if(i<0) throw Error('Unexpected MToon hair output');
      program.fragmentShader=`
        uniform mat4 viewToHair;
        uniform vec3 hairKey,hairView,hairConfig;
        ${flow?'uniform vec2 plume; varying float cavity;':''}
        ${shader}
      `+program.fragmentShader.slice(0,i)+`
        if(hairConfig.z>0.) {
          vec3 pHair=(viewToHair*vec4(-vViewPosition,1.)).xyz;
          vec3 nHair=normalize(mat3(viewToHair)*normal);
          vec3 pigment=sRGBTransferOETF(sampledDiffuseColor).rgb;
          vec3 cHair=headsetHair(pigment,mapUv,pHair,nHair,hairView,hairKey,${kind}.,
                                 hairConfig.x,hairConfig.y);
          ${flow?'if(plume.x>0.) cHair=headsetPlume(cHair,mapUv,pHair,nHair,hairView,hairKey,cavity,hairConfig.y,plume);':''}
          col=mix(col,sRGBTransferEOTF(vec4(cHair,1.)).rgb,hairConfig.z);
        }
      `+program.fragmentShader.slice(i);
    };
    m.customProgramCacheKey=()=>'headset28-'+m.uuid;
  }
  if(count.join()!=='4,1,6') throw Error('Unexpected Headset hair groups '+count);
  el('hairControls').oninput=redraw;
  el('resetHair').onclick=()=>{
    for(const input of el('hairControls').querySelectorAll('input')) {
      if(input.type==='checkbox') input.checked=input.defaultChecked;
      else input.value=input.defaultValue;
    }
    redraw();
  };
  const center=new T.Vector3(),other=new T.Vector3();
  return (camera,sun)=>{
    eyes[0].getWorldPosition(center).lerp(eyes[1].getWorldPosition(other),.5);
    frame.copy(head.matrixWorld).setPosition(center).invert();
    key.copy(sun.position).transformDirection(frame);
    camera.getWorldDirection(view).negate().transformDirection(frame);
    frame.multiply(camera.matrixWorld);
    if(el('flowLight')) plume.set(el('deck').checked && el('flowLight').checked?1:0,
      el('flowShadow').valueAsNumber/100);
    control.set(el('band').valueAsNumber/10000,el('shine').valueAsNumber/100,
      el('hair').checked?el('pigment').valueAsNumber/100:0);
    el('bandValue').textContent=(control.x*2000).toFixed(1)+' mm';
  };
}
