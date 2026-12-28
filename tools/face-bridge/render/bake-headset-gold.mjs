import {chromium} from 'playwright-core';
import {readFileSync,writeFileSync} from 'node:fs';

const [source,out,mode]=process.argv.slice(2);
if(mode && !['--center','--honey'].includes(mode)) throw Error('Expected --center or --honey');
if(!out) throw Error('Expected a Headset 38, 40 or 43 VRM and new atlas path');
const bytes=readFileSync(source);
const length=bytes.readUInt32LE(12);
const doc=JSON.parse(bytes.subarray(20,20+length).toString());
const index=doc.materials[1].pbrMetallicRoughness.baseColorTexture.index;
if(index!==(mode==='--honey'?119:mode?114:68)) throw Error('Unexpected iris atlas');
const view=doc.bufferViews[doc.images[doc.textures[index].source].bufferView];
const start=length+28+view.byteOffset;
const alpha=bytes.subarray(start,start+view.byteLength).toString('base64');
const code=readFileSync(new URL('../../engine-handoff/unity-runtime/Runtime/Resources/VertexHeadsetIris.cginc',import.meta.url),'utf8');
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const page=await browser.newPage();
  const png=await page.evaluate(async ({alpha,code,mode})=>{
    const src=new Image();
    src.src='data:image/png;base64,'+alpha;
    await src.decode();
    if(src.width!==2048 || src.height!==1024) throw Error('Invalid Headset iris layout');
    const canvas=document.createElement('canvas');
    canvas.width=src.width;canvas.height=src.height;
    const gl=canvas.getContext('webgl2',{premultipliedAlpha:false,antialias:false});
    const program=gl.createProgram();
    function attach(type,body) {
      const shader=gl.createShader(type);
      gl.shaderSource(shader,'#version 300 es\nprecision highp float;\n'+body);
      gl.compileShader(shader);
      if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
      gl.attachShader(program,shader);
    }
    attach(gl.VERTEX_SHADER,`
      void main() {
        vec2 v=vec2(gl_VertexID==1 ? 3. : -1.,gl_VertexID==2 ? 3. : -1.);
        gl_Position=vec4(v,0.,1.);
      }`);
    attach(gl.FRAGMENT_SHADER,code+`
      uniform sampler2D atlas;
      out vec4 color;
      void main() {
        vec2 uv=vec2(gl_FragCoord.x,1024.-gl_FragCoord.y)/vec2(2048.,1024.);
        float coverage=texelFetch(atlas,ivec2(uv*vec2(2048.,1024.)),0).a;
        vec3 gold=headsetPigment(uv,vec2(0.),0.,vec4(.86,1.,.95,0.),${mode?'0.':'.098'},${mode==='--honey'});
        color=vec4(coverage>0. ? gold : vec3(0.),coverage);
      }`);
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    gl.disable(gl.DITHER);
    gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,src);
    gl.drawArrays(gl.TRIANGLES,0,3);
    if(gl.getError()!==gl.NO_ERROR) throw Error('Atlas draw failed');
    return canvas.toDataURL().split(',')[1];
  },{alpha,code,mode});
  writeFileSync(out,Buffer.from(png,'base64'),{flag:'wx'});
} finally {await browser.close()}
