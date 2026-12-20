import { buildSync } from 'esbuild';
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const [output, sample] = process.argv.slice(2);
const here = file => fileURLToPath(new URL(file, import.meta.url));
const bundle = buildSync({
  entryPoints:[here('./editor.js')], bundle:true, write:false, minify:true, legalComments:'inline'
}).outputFiles[0].text;
const notices = ['three', ...readdirSync(here('./node_modules/@pixiv')).filter(n=>n.startsWith('three-vrm')).map(n=>'@pixiv/'+n)]
  .map(name=>name+'\n'+readFileSync(here('./node_modules/'+name+'/LICENSE'),'utf8')).join('\n');
const html = readFileSync(here('./editor.html'),'utf8')
  .replace('/*bundle*/', () => bundle.replaceAll('</script','<\\/script'))
  .replace('<!--model-->', () => sample ? readFileSync(sample).toString('base64') : '');
writeFileSync(output,html+'\n<!--\n'+notices+'\n-->',{flag:'wx'});
