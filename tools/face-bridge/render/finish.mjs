import { chromium } from 'playwright-core';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const root = process.argv[2];
const lineGroups = ['portrait','contour','strands','neck','penFace','penHair','midface','smile'];
const sharedGroups = ['irisInk','skinInk','hairInk','fabricInk','armorInk'];
const eyeGroups = ['eyeIris','eyeWhite','eyeLiner','lidSkin','lidLine','fringeSkin','fringeLine'];
const silkGroups = ['silkSkin','silkCrown','silkLength','silkPlait'];
const fragment = readFileSync(new URL('./finish.frag', import.meta.url), 'utf8');
const {jobs, controls} = JSON.parse(readFileSync(join(root,'jobs.json'),'utf8'));
const browser = await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']});
try {
  const page = await browser.newPage();
  for (const job of jobs) {
    if (![...silkGroups,...eyeGroups,...sharedGroups,...lineGroups,'silk','crown','tail','top','denim','sleeve','cuff','matcap','transfer','reflection','glints','palette','cloth','ponytail','face','body'].includes(job.group))
      throw Error('Unsupported group');
    const id = job.indices[0];
    const source = id < 0 ? null : readFileSync(join(root,id+'.png')).toString('base64');
    const clean = job.group==='fringeSkin' ? readFileSync(join(root,'clean.png')).toString('base64') : null;
    const result = await page.evaluate(async ({job, controls, source, clean, fragment}) => {
      const canvas=document.createElement('canvas'), img=new Image();
      if(source) {
        img.src='data:image/png;base64,'+source;
        await img.decode();
      }
      const panel=!!job.source;
      if(panel && (img.width!==256 || img.height!==128)) throw Error('Unexpected panel palette');
      canvas.width=panel?1024:img.width||256;
      canvas.height=panel?1152:img.height||256;
      const gl=canvas.getContext('webgl2',{antialias:false,premultipliedAlpha:false});
      if(!gl) throw Error('WebGL2 required');
      const program=gl.createProgram();
      function attach(kind,src) {
        const sh=gl.createShader(kind);
        gl.shaderSource(sh,src);
        gl.compileShader(sh);
        if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(sh));
        gl.attachShader(program,sh);
      }
      attach(gl.VERTEX_SHADER,`#version 300 es
        layout(location=0) in vec2 atlas;
        layout(location=1) in vec2 original;
        layout(location=2) in vec3 position;
        out vec2 uv, st;
        out vec3 mm;
        uniform bool mesh;
        void main(){
          uv=mesh ? atlas : vec2((gl_VertexID<<1)&2,gl_VertexID&2);
          st=mesh ? original : uv;
          mm=1000.*position;
          gl_Position=vec4(uv*vec2(2.,-2.)+vec2(-1.,1.),0.,1.);
        }`);
      attach(gl.FRAGMENT_SHADER,'#version 300 es\n#define '+job.group.toUpperCase()+'\n'+fragment);
      gl.linkProgram(program);
      if(!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
      gl.useProgram(program);
      const location=name=>gl.getUniformLocation(program,name);
      for(const [k,v] of Object.entries({...controls,...job.uniforms})) {
        if(Array.isArray(v)) gl.uniform3fv(location(k),v.flat());
        else gl.uniform1f(location(k),v);
      }
      if(source) {
        gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);
      }
      if(clean) {
        const skin=new Image();
        skin.src='data:image/png;base64,'+clean;
        await skin.decode();
        if(skin.width!==img.width || skin.height!==img.height) throw Error('Invalid skin size');
        gl.activeTexture(gl.TEXTURE1);
        gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,skin);
        gl.uniform1i(location('cleanSkin'),1);
      }
      gl.drawArrays(gl.TRIANGLES,0,3);
      if(job.points) {
        gl.uniform1i(location('mesh'),1);
        for(const [i,values] of [job.uv,job.light||job.source||job.uv,job.points].entries()){
          gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
          gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(values),gl.STATIC_DRAW);
          gl.vertexAttribPointer(i,i===2?3:2,gl.FLOAT,false,0,0);
          gl.enableVertexAttribArray(i);
        }
        gl.drawArrays(gl.TRIANGLES,0,job.points.length/3);
      }
      if(gl.getError()) throw Error('Surface bake failed');
      // Extend boundary texels through the gutter so filtering never samples the palette.
      let output=canvas;
      if(panel){
        output=document.createElement('canvas');
        output.width=canvas.width;
        output.height=canvas.height;
        const dst=output.getContext('2d');
        dst.imageSmoothingEnabled=false;
        dst.drawImage(canvas,0,0);
        dst.drawImage(canvas,8,8,1008,1,8,0,1008,8);
        dst.drawImage(canvas,8,1015,1008,1,8,1016,1008,8);
        dst.drawImage(output,8,0,1,1024,0,0,8,1024);
        dst.drawImage(output,1015,0,1,1024,1016,0,8,1024);
      }
      const png=output.toDataURL().split(',')[1];
      gl.getExtension('WEBGL_lose_context')?.loseContext();
      return png;
    },{job,controls,source,clean,fragment: job.group==='smile'
      ?readFileSync(new URL('./smile.frag', import.meta.url),'utf8')
      :job.group==='midface'
      ?readFileSync(new URL('./midface.frag', import.meta.url),'utf8')
      :['penFace','penHair'].includes(job.group)
      ?readFileSync(new URL('./contour.frag', import.meta.url),'utf8')
      :silkGroups.includes(job.group)
      ?readFileSync(new URL('./silk.frag', import.meta.url),'utf8')
      :job.group.startsWith('fringe')
      ?readFileSync(new URL('./fringe.frag', import.meta.url),'utf8')
      :job.group.startsWith('lid')
      ?readFileSync(new URL('./lids.frag', import.meta.url),'utf8')
      :eyeGroups.includes(job.group)
      ?readFileSync(new URL('./eyes.frag', import.meta.url),'utf8').replace('// IRIS_LIBRARY',
        readFileSync(new URL('../../engine-handoff/unity-runtime/Runtime/Resources/VertexIris.cginc', import.meta.url),'utf8'))
      :sharedGroups.includes(job.group)
      ?readFileSync(new URL('./shared.frag', import.meta.url),'utf8')
      :lineGroups.includes(job.group)
      ?readFileSync(new URL('./lines.frag', import.meta.url),'utf8')
      :['face','body'].includes(job.group)
      ?readFileSync(new URL('./cel.frag', import.meta.url),'utf8')
      :['glints','palette','cloth','ponytail'].includes(job.group)
      ?readFileSync(new URL('./illustration.frag', import.meta.url),'utf8')
      :job.group==='transfer'||job.group==='reflection'
      ?readFileSync(new URL('./transfer.frag', import.meta.url),'utf8'):fragment});
    writeFileSync(join(root,'out'+id+'.png'),Buffer.from(result,'base64'),{flag:'wx'});
  }
} finally { await browser.close() }
