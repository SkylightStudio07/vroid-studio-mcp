import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

export async function bakeSkin(page, folder, skin) {
  const shader = readFileSync(new URL('./skin.frag', import.meta.url), 'utf8');
  const image = readFileSync(join(folder, 'albedo.png')).toString('base64');
  const result = await page.evaluate(async ({ shader, image, skin }) => {
    const source = new Image();
    source.src = 'data:image/png;base64,' + image;
    await source.decode();
    const canvas = document.createElement('canvas');
    canvas.width = source.width;
    canvas.height = source.height;
    const gl = canvas.getContext('webgl2', {premultipliedAlpha:false, antialias:false});
    if (!gl) throw Error('WebGL2 required');
    const program = gl.createProgram();
    function attach(type, src) {
      const stage = gl.createShader(type);
      gl.shaderSource(stage, src);
      gl.compileShader(stage);
      if (!gl.getShaderParameter(stage, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(stage));
      gl.attachShader(program, stage);
    }
    attach(gl.VERTEX_SHADER, `#version 300 es
      layout(location=0) in vec3 pos;
      layout(location=1) in vec2 coord;
      uniform int pass;
      out vec2 uv;
      out vec3 point;
      out vec2 lightUV;
      void main() {
        point = pos;
        lightUV = .5+(pos.xy-pos.z*vec2(.12,.36))/.25;
        uv = coord;
        if (pass == 0) {
          gl_Position = vec4(lightUV*2.-1.,-pos.z*5.,1.);
        } else {
          if (pass == 1) uv = vec2((gl_VertexID<<1)&2,gl_VertexID&2);
          gl_Position = vec4(uv*vec2(2.,-2.)+vec2(-1.,1.),0.,1.);
        }
      }`);
    attach(gl.FRAGMENT_SHADER,shader);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    const location = name => gl.getUniformLocation(program,name);
    const stage = i => gl.uniform1i(location('pass'),i);
    function texture(unit) {
      const id = gl.createTexture();
      gl.activeTexture(gl.TEXTURE0+unit);
      gl.bindTexture(gl.TEXTURE_2D,id);
      for (const axis of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])
        gl.texParameteri(gl.TEXTURE_2D,axis,gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
      return id;
    }
    function attribute(index, width, values) {
      gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(values),gl.STATIC_DRAW);
      gl.vertexAttribPointer(index,width,gl.FLOAT,false,0,0);
      gl.enableVertexAttribArray(index);
    }
    texture(0);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,source);
    const depth = texture(1);
    gl.texStorage2D(gl.TEXTURE_2D,1,gl.DEPTH_COMPONENT24,1024,1024);
    gl.bindFramebuffer(gl.FRAMEBUFFER,gl.createFramebuffer());
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,depth,0);
    gl.drawBuffers([gl.NONE]);
    gl.readBuffer(gl.NONE);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE) throw Error('Depth map unavailable');
    gl.viewport(0,0,1024,1024);
    gl.enable(gl.DEPTH_TEST);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    stage(0);
    if (skin.fringe.length) {
      attribute(0,3,skin.fringe);
      gl.drawArrays(gl.TRIANGLES,0,skin.fringe.length/3);
      gl.disableVertexAttribArray(0);
    }
    gl.disable(gl.DEPTH_TEST);
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    gl.viewport(0,0,canvas.width,canvas.height);
    gl.uniform1i(location('hairDepth'),1);
    stage(1);
    gl.drawArrays(gl.TRIANGLES,0,3);
    for (const [key,value] of Object.entries(skin.params)) {
      const loc = location(key);
      if (loc === null) throw Error('Unknown skin parameter ' + key);
      if (Array.isArray(value)) gl.uniform3fv(loc,value);
      else gl.uniform1f(loc,value);
    }
    attribute(0,3,skin.points);
    attribute(1,2,skin.uv);
    stage(2);
    gl.drawArrays(gl.TRIANGLES,0,skin.points.length/3);
    if (gl.getError()) throw Error('Face shader bake failed');
    return canvas.toDataURL();
  }, {shader,image,skin});
  writeFileSync(join(folder,'face.png'), Buffer.from(result.split(',')[1],'base64'), {flag:'wx'});
}
