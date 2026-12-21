import { chromium } from 'playwright-core';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { bakeSkin } from './skin.mjs';

const [folder, profile] = process.argv.slice(2);
const fragment = readFileSync(new URL('./ink.frag', import.meta.url), 'utf8');
const {iris:params,skin} = JSON.parse(readFileSync(profile, 'utf8'));
const browser = await chromium.launch({
  channel: 'chrome', headless: true, args: ['--enable-unsafe-swiftshader']
});
try {
  const page = await browser.newPage();
  if (skin) await bakeSkin(page, folder, skin);
  for (const [layer, height] of [['iris', 1024], ['liner', 512]]) {
    const png = await page.evaluate(({ layer, height, fragment, params }) => {
      const canvas = document.createElement('canvas');
      canvas.width = 2048;
      canvas.height = height;
      const gl = canvas.getContext('webgl2', { premultipliedAlpha: false });
      if (!gl) throw Error('WebGL2 required');
      const program = gl.createProgram();
      function attach(type, src) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, src);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
        gl.attachShader(program, shader);
      }
      attach(gl.VERTEX_SHADER, `#version 300 es
        void main() {
          vec2 a = vec2((gl_VertexID<<1)&2,gl_VertexID&2);
          gl_Position = vec4(a*2.-1.,0.,1.);
        }`);
      attach(gl.FRAGMENT_SHADER, fragment);
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
      gl.useProgram(program);
      gl.uniform2f(gl.getUniformLocation(program, 'size'), canvas.width, height);
      gl.uniform1i(gl.getUniformLocation(program, 'isEye'), layer === 'iris');
      for (const [key, value] of Object.entries(params)) {
        const loc = gl.getUniformLocation(program, key);
        if (loc === null) throw Error('Unknown iris parameter ' + key);
        if (key === 'lashWidths') gl.uniform1fv(loc, value);
        else if (Array.isArray(value)) gl.uniform3fv(loc, value);
        else gl.uniform1f(loc, value);
      }
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (gl.getError()) throw Error('Shader bake failed');
      return canvas.toDataURL();
    }, { layer, height, fragment, params });
    writeFileSync(join(folder, layer + '.png'), Buffer.from(png.split(',')[1], 'base64'), {flag:'wx'});
  }
} finally {
  await browser.close();
}
