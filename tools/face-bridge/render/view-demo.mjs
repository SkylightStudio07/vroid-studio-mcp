import { buildSync } from 'esbuild';
import { fileURLToPath } from 'node:url';
import { readFileSync,writeFileSync,readdirSync } from 'node:fs';
const [model,destination]=process.argv.slice(2);
const local=path=>fileURLToPath(new URL(path,import.meta.url));
const code=buildSync({entryPoints:[local('view-demo.js')],bundle:true,write:false,minify:true}).outputFiles[0].text;
const packages=['three',...readdirSync(local('node_modules/@pixiv'),{withFileTypes:true})
  .filter(d=>d.isDirectory()&&d.name.startsWith('three-vrm')).map(d=>'@pixiv/'+d.name)];
const notices=packages.map(name=>name+'\n'+readFileSync(local('node_modules/'+name+'/LICENSE'),'utf8')).join('\n');
const html=readFileSync(local('view-demo.html'),'utf8');
writeFileSync(destination,html.replace('<!--notices-->',()=>notices.replaceAll('&','&amp;').replaceAll('<','&lt;'))
  .replace('<!--script-->',()=>code.replace(/<\/script/gi,'<\\/script'))
  .replace('<!--model-->',()=>readFileSync(model).toString('base64')),{flag:'wx'});
