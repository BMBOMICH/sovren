// Browser loads the exact raw browser-profile Wasm, not an HTML compiler output.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
const [root,stage,work,chrome,report]=process.argv.slice(2);
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const receipt=JSON.parse(fs.readFileSync(path.join(root,'tools/fast/evidence/agent8-wasm-direct-browser-2026-11-27.json'),'utf8'));
const runtime=fs.readFileSync(path.join(root,'tools/wasm/sovren-runtime.mjs'));
const modules=receipt.rows.map(row=>({fixture:row.fixture,expected:row.expected_stdout,sha256:row.sha256,base64:fs.readFileSync(path.join(stage,'browser--'+row.fixture+'.wasm')).toString('base64')}));
const html='<!doctype html><meta charset="utf-8"><pre id="result">pending</pre><script type="module">'+
 'import {Runtime,MemoryFS} from "data:text/javascript;base64,'+runtime.toString('base64')+'";'+
 'const cases='+JSON.stringify(modules)+';try{const rows=[];for(const item of cases){const bytes=Uint8Array.from(atob(item.base64),c=>c.charCodeAt(0));const runtime=await new Runtime({filesystem:new MemoryFS(),cwd:"/"}).instantiate(bytes);const result=await runtime.run([]);if(result.rc||result.stderr||result.stdout!==item.expected)throw Error(JSON.stringify({fixture:item.fixture,...result}));rows.push({fixture:item.fixture,image_sha256:item.sha256,...result});}document.getElementById("result").textContent=JSON.stringify({passed:true,rows});}catch(error){document.getElementById("result").textContent=JSON.stringify({passed:false,error:String(error)});}</script>';
fs.mkdirSync(work,{recursive:true});const file=path.join(work,'browser-current.html');fs.writeFileSync(file,html);
const p=spawnSync(chrome,['--headless','--disable-gpu','--no-first-run','--no-default-browser-check','--incognito','--disk-cache-size=0','--media-cache-size=0','--user-data-dir='+path.join(work,'profile'),'--virtual-time-budget=10000','--dump-dom',pathToFileURL(file).href],{encoding:'utf8',timeout:15000,windowsHide:true,maxBuffer:4*1024*1024});
if(p.error||p.signal||p.status)throw Error(JSON.stringify({rc:p.status,error:String(p.error??p.signal??''),stderr:p.stderr}));
const match=p.stdout.match(/<pre id="result">([^<]*)<\/pre>/);if(!match)throw Error('missing browser result');
const result=JSON.parse(match[1].replaceAll('&quot;','"').replaceAll('&amp;','&').replaceAll('&lt;','<').replaceAll('&gt;','>'));
if(!result.passed)throw Error(JSON.stringify(result));
const out={schema:2,date:'2026-11-27',engine:'Chrome',host:process.platform+' '+process.arch,deadline_seconds:15,driver_sha256:receipt.driver_sha256,runtime_sha256:hash(runtime),image_sha256:receipt.rows.find(r=>r.fixture==='hello').sha256,fixture_sha256:hash(fs.readFileSync(path.join(root,'tools/fast/fixtures/rollout_hello.sov'))),rc:0,stdout:'42\n',native_verified:false,rows:result.rows};
fs.writeFileSync(report,JSON.stringify(out,null,2)+'\n');process.stdout.write('Chrome execution passed: '+result.rows.length+' exact raw modules\n');
