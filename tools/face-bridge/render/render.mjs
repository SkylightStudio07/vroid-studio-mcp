import { chromium } from 'playwright-core';
import { buildSync } from 'esbuild';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const [profile, ...models] = process.argv.slice(2);
const settings = JSON.parse(readFileSync(profile, 'utf8'));
const code = buildSync({
  entryPoints: [fileURLToPath(new URL('./scene.js', import.meta.url))],
  bundle: true, write: false
}).outputFiles[0].text;
const browser = await chromium.launch({
  channel: 'chrome', headless: true, args: ['--enable-unsafe-swiftshader']
});
try {
  for (const model of models) {
    const page = await browser.newPage({ serviceWorkers: 'block' });
    if (settings.labelViews) page.on('console', msg => {
      if (msg.type() === 'error') console.error(msg.text().slice(0,1200));
    });
    await page.route('**/*', route => {
      const url = route.request().url();
      if (url === 'http://face.invalid/') return route.fulfill({
        contentType: 'text/html', body: '<!DOCTYPE html><body></body>'
      });
      if (url === 'http://face.invalid/avatar.vrm') return route.fulfill({
        contentType: 'application/octet-stream', path: model
      });
      return route.abort();
    });
    await page.goto('http://face.invalid/');
    await page.addScriptTag({ content: code });
    const count = await page.evaluate(opts => window.loadFace(opts), settings);
    for (const [name, view] of Object.entries(settings.views)) {
      if (!/^[a-z0-9_-]+$/i.test(name)) throw Error('Invalid view name');
      const png = await page.evaluate(opts => window.capture(opts), view);
      if (view[9] && typeof view[9] === 'object') {
        const marks = await page.evaluate(() => window.projectedBones);
        writeFileSync(model + '.' + name + '.bones.json', JSON.stringify(marks), {flag:'wx'});
      }
      writeFileSync(model + '.' + name + '.png', Buffer.from(png.split(',')[1], 'base64'), {flag:'wx'});
    }
    if (settings.labelViews) {
      const labels = await page.evaluate(() => window.startLabels());
      writeFileSync(model+'.labels.json',JSON.stringify(labels),{flag:'wx'});
      for (const name of settings.labelViews) {
        if (!Object.hasOwn(settings.views,name)) throw Error('Unknown label view');
        const png = await page.evaluate(opts => window.capture(opts), settings.views[name]);
        writeFileSync(model+'.'+name+'.ids.png',Buffer.from(png.split(',')[1],'base64'),{flag:'wx'});
      }
    }
    if (settings.exerciseHair) {
      const motion = await page.evaluate(() => window.exerciseHair());
      writeFileSync(model+'.motion.json',JSON.stringify(motion),{flag:'wx'});
    }
    console.log(model, count, 'expressions');
    await page.close();
  }
} finally {
  await browser.close();
}
