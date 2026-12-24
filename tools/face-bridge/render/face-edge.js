import * as T from 'three';

export function bindEdge(vrm,scene,renderer,redraw) {
  const el=id=>document.getElementById(id);
  const mode=el('edge');
  const regions=['cheek','chin','bridge','lip'];
  const face=[];
  vrm.scene.traverse(o=>{
    if(o.isMesh && [o.material].flat().some(m=>m.name.includes('_Face_00_SKIN'))) face.push(o);
  });
  const materials=[...new Set(face.flatMap(o=>[o.material].flat()))];
  const skin=materials.filter(m=>m.name.includes('_Face_00_SKIN') && !m.isOutline);
  const hull=materials.filter(m=>m.name.includes('_Face_00_SKIN') && m.isOutline);
  if(skin.length!==1 || hull.length!==1 || face.length!==1) throw Error('Expected one Headset face and outline');
  const mask=new T.WebGLRenderTarget(1,1,{samples:4,depthBuffer:false});
  const solid=new T.MeshBasicMaterial({color:0xffffff,side:T.DoubleSide,depthTest:false,toneMapped:false});
  const uniforms={edgeMask:{value:mask.texture},edgeStep:{value:new T.Vector2()},edgeWidths:{value:new T.Vector4()}};
  uniforms.jawPressure={value:0};
  const colors=regions.map((_,i)=>(uniforms['edgeColor'+i]={value:new T.Color()}).value);
  const source=`
    uniform sampler2D edgeMask;
    uniform vec2 edgeStep;
    uniform vec4 edgeWidths;
    uniform float jawPressure;
    uniform vec3 edgeColor0,edgeColor1,edgeColor2,edgeColor3;
    float edgeSample(vec2 p) { return texture2D(edgeMask,p).r; }
    ${el('edgeShader').textContent}
  `;
  const m=skin[0],previous=m.onBeforeCompile.bind(m);
  m.onBeforeCompile=(program,renderer)=>{
    previous(program,renderer);
    Object.assign(program.uniforms,uniforms);
    const hook='gl_FragColor = vec4( col, diffuseColor.a );';
    const i=program.fragmentShader.lastIndexOf(hook);
    if(i<0) throw Error('Unexpected MToon output');
    program.fragmentShader=source+program.fragmentShader.slice(0,i)+`
      vec4 stroke=faceEdge(mapUv,gl_FragCoord.xy*edgeStep,edgeStep,edgeWidths,jawPressure,
                           edgeColor0,edgeColor1,edgeColor2,edgeColor3);
      col=mix(col,stroke.rgb,stroke.a);
    `+program.fragmentShader.slice(i);
  };
  m.customProgramCacheKey=()=>'headset26-'+m.uuid;
  const size=new T.Vector2(),black=new T.Color(0);
  el('lineControls').oninput=redraw;
  el('resetEdge').onclick=()=>{
    for(const input of el('lineControls').querySelectorAll('input')) input.value=input.defaultValue;
    mode.value='ink';redraw();
  };
  return camera=>{
    const on=mode.value==='ink';
    hull[0].visible=mode.value==='stock';
    for(const input of el('lineControls').querySelectorAll('input')) input.disabled=!on;
    const w=uniforms.edgeWidths.value;
    uniforms.jawPressure.value=el('pressure').valueAsNumber/100;
    el('pressureValue').textContent=el('pressure').value+'%';
    w.set(0,0,0,0);
    if(!on) return;
    renderer.getDrawingBufferSize(size);
    mask.setSize(size.x,size.y);
    uniforms.edgeStep.value.set(1/size.x,1/size.y);
    const scale=T.MathUtils.clamp(Math.sqrt(size.y*camera.zoom*.336/((camera.top-camera.bottom)*800)),.65,2.5);
    regions.forEach((id,i)=>{
      const width=el(id+'Width').valueAsNumber;
      el(id+'Value').textContent=width.toFixed(2);
      colors[i].set(el(id+'Color').value);
      w.setComponent(i,width*scale);
    });
    const obj=face[0],layers=obj.layers.mask,cam=camera.layers.mask,bg=scene.background;
    const target=renderer.getRenderTarget(),mat=scene.overrideMaterial;
    try {
      obj.layers.set(31);camera.layers.set(31);
      scene.background=black;
      scene.overrideMaterial=solid;
      renderer.setRenderTarget(mask);
      renderer.render(scene,camera);
    } finally {
      renderer.setRenderTarget(target);
      scene.overrideMaterial=mat;scene.background=bg;
      camera.layers.mask=cam;obj.layers.mask=layers;
    }
  };
}
