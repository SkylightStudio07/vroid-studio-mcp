import { createServer } from 'node:http';
import { randomUUID, createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import { readFile, writeFile } from 'node:fs/promises';

const html = (await readFile(new URL('studio.html', import.meta.url), 'utf8'))
  .replace('/* portrait-library */', await readFile(new URL('portrait.js', import.meta.url), 'utf8'));
const key = randomUUID();
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
let sequence = 0;
export async function call(name, args = {}) {
  const response = await fetch('http://127.0.0.1:17891/mcp', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({jsonrpc:'2.0', id:++sequence, method:'tools/call', params:{name, arguments:args}}),
    signal: AbortSignal.timeout(120000)
  });
  const {result, error} = await response.json();
  if (error) throw Error(error.message);
  const text = result.content[0].text;
  if (result.isError) throw Error(text);
  if (name === 'screenshot') return Buffer.from(result.content.find(c=>c.type==='image').data,'base64');
  try { return JSON.parse(text); } catch { return text; }
}

const base64 = async path => (await readFile(path)).toString('base64');
let root, targets, current, candidate, undo;
async function select(ids) {
  const original = await call('texture_export', {...ids, output_path:join(root, randomUUID()+'.png')});
  current = {ids, original, ticket:randomUUID()};
  candidate = null;
  return {ticket:current.ticket, png:await base64(original.texture_path), revision:original.revision,
    restore:undo?.after === original.pixel_sha256 && undo.layer === ids.layer_id && undo.target === ids.target_id};
}

async function action(name, body) {
  if (name === 'targets') {
    const listing = await call('texture_targets');
    targets = listing.targets;
    root = join(listing.workspace_root, 'reference', key);
    return targets;
  }
  if (name === 'layers' || name === 'select') {
    const id = body.target_id;
    if (!targets?.some(t => t.target_id === id)) throw Error('Refresh targets');
    const {layers} = await call('texture_layers',{target_id:id});
    if (name === 'layers') return layers;
    if (!layers.some(l => l.layer_id === body.layer_id)) throw Error('Refresh layers');
    return select({target_id:id,layer_id:body.layer_id});
  }
  if (!current || current.ticket !== body.ticket) throw Error('Refresh the current layer');
  const {ids, original} = current;
  const expected_revision = original.revision;
  if (name === 'preview') {
    candidate = null;
    const input = Buffer.from(body.png,'base64');
    if (input.length > 64*1024*1024 || input.toString('hex',0,8) !== '89504e470d0a1a0a') throw Error('PNG required');
    const mapping = JSON.stringify(body.mapping);
    if (!mapping || mapping.length > 8192) throw Error('Invalid mapping');
    const source = join(root, hash(input)+'.png');
    try { await writeFile(source,input,{flag:'wx'}); }
    catch (e) { if (e.code !== 'EEXIST' || hash(await readFile(source)) !== hash(input)) throw e; }
    const output = join(root, randomUUID()+'.png');
    const result = await call('texture_project', {...ids,expected_revision,mapping,input_path:source,output_path:output});
    const png = await readFile(output);
    if (result.source_sha256 !== hash(input)) throw Error('Reference changed');
    await writeFile(output+'.json', JSON.stringify({mapping:body.recipe||body.mapping,
      projection:body.mapping, original, result}, null, 2), {flag:'wx'});
    candidate = {output, digest:hash(png), id:randomUUID(), result};
    return {...result, candidate:candidate.id, png:png.toString('base64')};
  }
  if (name === 'apply') {
    if (!candidate || body.candidate !== candidate.id || !candidate.result.changed_pixels ||
        hash(await readFile(candidate.output)) !== candidate.digest) throw Error('Preview again before applying');
    const result = await call('texture_import', {...ids, expected_revision, input_path:candidate.output,
      alpha_mode:candidate.result.alpha_changes ? 'replace' : 'preserve'});
    undo = {id:result.backup_id, after:result.pixel_sha256, layer:ids.layer_id, target:ids.target_id};
    return {...await select(ids), backup:result.backup_path};
  }
  if (name === 'restore' && undo && undo.after === original.pixel_sha256 &&
      undo.target === ids.target_id && undo.layer === ids.layer_id) {
    await call('texture_restore',{backup_id:undo.id, expected_revision});
    undo = null;
    return select(ids);
  }
  throw Error('Invalid operation');
}

export function start() {
  let busy = false;
  const server = createServer(async (req,res) => {
    const address = '127.0.0.1:'+server.address().port;
    const origin = 'http://'+address;
    res.setHeader('Cache-Control','no-store');
    res.setHeader('Referrer-Policy','no-referrer');
    res.setHeader('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; connect-src 'self'; frame-ancestors 'none'");
    if (req.headers.host !== address || !req.url.startsWith('/'+key+'/')) return res.writeHead(404).end();
    const op = req.url.slice(key.length+2);
    if (req.method === 'GET' && !op) return res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'}).end(html);
    if (req.method !== 'POST' || req.headers.origin !== origin || req.headers['content-type'] !== 'application/json')
      return res.writeHead(403).end();
    if (busy) return res.writeHead(409).end('{"error":"Busy"}');
    busy = true;
    res.setHeader('Content-Type','application/json');
    try {
      const chunks = [];
      let size = 0;
      for await (const data of req) {
        size += data.length;
        if (size > 90*1024*1024) throw Error('Request too large');
        chunks.push(data);
      }
      res.end(JSON.stringify(await action(op, JSON.parse(Buffer.concat(chunks)))));
    } catch (e) {
      res.writeHead(400).end(JSON.stringify({error:e.message}));
    } finally { busy = false; }
  });
  server.listen(0,'127.0.0.1',()=>{
    server.studioUrl = 'http://127.0.0.1:'+server.address().port+'/'+key+'/';
    console.log(server.studioUrl);
  });
  return server;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) start();
