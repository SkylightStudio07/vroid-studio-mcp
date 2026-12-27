import * as T from 'three';

const el=id=>document.getElementById(id);
export function bindHeadsetLids(vrm,redraw) {
  const state=new T.Vector4(),weight=new T.Vector4();
  const uniforms={lidState:{value:state},lidWeight:{value:weight},lidTip:{value:0},lidOn:{value:false},ink36:{value:false}};
  const lib=`
    uniform vec4 lidState,lidWeight;
    uniform float lidTip;
    uniform bool lidOn,ink36;
    ${el('lidShader').textContent}
  `;
  const lit='diffuseColor *= sampledDiffuseColor;';
  const shade='texture2D( shadeMultiplyTexture, shadeMultiplyTextureUv ).rgb';
  const exit='gl_FragColor = vec4( col, diffuseColor.a );';
  for(const [name,width,height,change] of [
    ['_EyeWhite_',1024,512,'c.rgb=headsetWhite(mapUv,c.rgb,closed,lidState.zw,lidWeight.xy);'],
    ['_FaceEyeline_',2048,512,'c=ink36?headsetInkLine(mapUv,c,closed,lidWeight.z,lidWeight.w):headsetLine(mapUv,c,closed,lidWeight.z,lidWeight.w);'],
    ['_Face_00_SKIN',1024,1024,null]
  ]) {
    const [m,...extra]=vrm.materials.filter(m=>!m.isOutline && m.name.includes(name));
    if(!m || extra.length || m.map?.image.width!==width || m.map.image.height!==height)
      throw Error('Unexpected Headset eye surface '+name);
    const compile=m.onBeforeCompile.bind(m);
    m.onBeforeCompile=(program,renderer)=>{
      compile(program,renderer);
      Object.assign(program.uniforms,uniforms);
      let code=program.fragmentShader;
      if(!code.includes(exit) || !code.includes(lit) || !code.includes(shade))
        throw Error('Unexpected MToon eye shader');
      const start='float closed=mapUv.x<.5 ? lidState.x : lidState.y;';
      if(change) {
        code=code.replace(lit,`
          if(lidOn) {
            ${start}
            vec4 c=sRGBTransferOETF(sampledDiffuseColor);
            ${change}
            sampledDiffuseColor=sRGBTransferEOTF(c);
          }
          ${lit}`).replace(shade,`(lidOn ? sampledDiffuseColor.rgb : ${shade})`);
      } else {
        const i=code.lastIndexOf(exit);
        code=code.slice(0,i)+`
          if(lidOn && mapUv.y>.44 && mapUv.y<.63 && abs(mapUv.x-.5)<.25) {
            ${start}
            vec3 original=sRGBTransferOETF(vec4(col,1.)).rgb;
            vec3 tone=ink36?headsetInkSkin(mapUv,original,closed,lidTip,lidWeight.w):headsetLidSkin(mapUv,original,closed,lidTip,lidWeight.w);
            col+=sRGBTransferEOTF(vec4(tone,1.)).rgb-sRGBTransferEOTF(vec4(original,1.)).rgb;
          }
        `+code.slice(i);
      }
      program.fragmentShader=lib+code;
    };
    m.customProgramCacheKey=()=>'headset32-'+m.uuid;
  }
  const panel=el('lidControls');
  const controls=['cast','tint','lash','fold','tip'].map(el);
  function refresh() {
    const [shadow,white,ink,fold,tip]=controls.map(input=>{
      input.labels[0].querySelector('output').value=input.value+'%';
      return input.valueAsNumber/100;
    });
    weight.set(shadow,white,ink,fold);
    uniforms.lidTip.value=tip;
  }
  refresh();
  panel.oninput=()=>{refresh();redraw()};
  el('resetLids').onclick=()=>{
    for(const input of controls) input.value=input.defaultValue;
    el('lids').checked=true;
    refresh();redraw();
  };
  return (lids,key)=>{
    uniforms.ink36.value=!!el('gearControls') || el('aperture')?.dataset.anchor==='true' || !!el('linework')?.checked;
    uniforms.lidOn.value=el('lids').checked && Math.min(lids.x,lids.y)<.985;
    state.set(lids.x,lids.y,key.x,key.y);
  };
}
