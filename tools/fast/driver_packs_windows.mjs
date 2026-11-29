// Fresh native Windows compiler/runtime verification. No result cache.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {spawnSync} from 'node:child_process';
const [root,compiler,stage,derived]=process.argv.slice(2);
const engine=path.join(root,"compilers/drivers/sovren-backend-win-x64.pack");
if(process.platform!=='win32'||!derived)throw Error('Windows, repository, compiler, stage and derived .sov required');
fs.mkdirSync(stage,{recursive:true});
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
function run(exe,args=[]){
 const before=performance.now();
 const p=spawnSync(exe,args,{cwd:root,encoding:'utf8',timeout:15000,windowsHide:true,maxBuffer:4*1024*1024});
 const r={rc:p.status,stdout:(p.stdout??'').replaceAll('\r\n','\n'),stderr:(p.stderr??'').replaceAll('\r\n','\n'),ms:performance.now()-before};
 if(p.error||p.signal||r.rc!==0)throw Error(JSON.stringify({exe,args,...r,error:String(p.error??p.signal??'')}));
 return r;
}
function pe(exe){
 const b=fs.readFileSync(exe),h=b.readUInt32LE(60),o=h+24;
 if(b.toString('ascii',0,2)!=='MZ'||b.readUInt32LE(h)!==0x4550||b.readUInt16LE(h+4)!==0x8664||b.readUInt16LE(o)!==0x20b)throw Error('PE32+ required');
 if((b.readUInt16LE(o+70)&0x160)!==0x160)throw Error('DllCharacteristics');
 const n=b.readUInt16LE(h+6),s=o+b.readUInt16LE(h+20);
 for(let i=0;i<n;i++){const f=b.readUInt32LE(s+i*40+36);if(((f>>>29)&5)===5)throw Error('W+X');}
 if(!b.readUInt32LE(o+152)||!b.readUInt32LE(o+156))throw Error('relocation directory missing');
 return {image_bytes:b.length,image_sha256:sha(exe),dll_characteristics:'0x'+b.readUInt16LE(o+70).toString(16),wx:true};
}
const fixtures={
 hello:{source:fs.readFileSync(path.join(root,'tools/fast/fixtures/rollout_hello.sov'),'utf8'),args:[],expected:'42\n'},
 argv:{source:'main argc argv:\n    print argc\n    i: 1\n    as long as i < argc\n        print as text peek_ptr(argv,i)\n        i: i + 1\n    return 0\n',args:['alpha beta','quoted"word','trailing\\','Ə🙂'],expected:'5\nalpha beta\nquoted"word\ntrailing\\\nƏ🙂\n'},
 entropy:{source:fs.readFileSync(path.join(root,'tools/fast/fixtures/windows_entropy.sov'),'utf8'),args:[]},
 files:{source:`main argc argv:
    p: peek_ptr(argv,1)
    q: peek_ptr(argv,2)
    fd: syscall(2,p,578,384,0,0,0)
    if fd < 0
        return 11
    if syscall(1,fd,"abc",3,0,0,0) is not 3
        return 12
    if syscall(74,fd,0,0,0,0,0) is not 0
        return 13
    if syscall(91,fd,448,0,0,0,0) is not 0
        return 14
    m: syscall(9,0,4096,1,2,fd,0)
    if m < 0 or peek_byte(m,0) is not 97 or peek_byte(m,2) is not 99
        return 15
    if syscall(11,m,4096,0,0,0,0) is not 0
        return 16
    if syscall(3,fd,0,0,0,0,0) is not 0
        return 17
    if syscall(82,p,q,0,0,0,0) is not 0
        return 18
    return 0
`,args:[path.join(stage,'file-before.txt'),path.join(stage,'file-after.txt')],expected:''}
};
const rows=[];
for(const [name,f]of Object.entries(fixtures)){
 const source=path.join(stage,name+' ü.sov'),exe=path.join(stage,name+'.exe');
 fs.writeFileSync(source,f.source.replace(/^(\S[^\r\n]*:\r?\n)((?:[ \t]+[^\r\n]*\r?\n|\r?\n)*)/gm, (all, head, body) => head+'    unsafe:\n'+body.split('\n').map(line=>line ? '    '+line : line).join('\n')));
 const hashes=[],compile_ms=[];
 for(let i=0;i<3;i++){const r=run(compiler,[source,'-o',exe]);if(r.stdout||r.stderr)throw Error('unexpected compiler output: '+JSON.stringify(r));hashes.push(sha(exe));compile_ms.push(r.ms);}
 if(new Set(hashes).size!==1)throw Error('nondeterministic '+name);
 const native=[];
 for(let i=0;i<(name==='entropy'?3:1);i++){
  const r=run(exe,f.args);if(r.stderr)throw Error(r.stderr);
  if(f.expected!==undefined&&r.stdout!==f.expected)throw Error(name+' output '+JSON.stringify(r));
  if(name==='entropy'&&!r.stdout.startsWith('32\n'))throw Error('entropy output');
  native.push(r);
 }
 // Size is recorded separately by this functional run.
 if(name==='entropy'&&new Set(native.map(r=>r.stdout.split('\n')[1])).size<2)throw Error('repeated entropy');
 if(name==='files'&&fs.readFileSync(f.args[1],'utf8')!=='abc')throw Error('file contents');
 rows.push({fixture:name,source_sha256:sha(source),...pe(exe),compile_ms,native,rc:native[0].rc,stdout:native[0].stdout});
}
const generations=[];
let previous=compiler;
for(let i=0;i<3;i++){
 const exe=path.join(stage,'self-'+i+'.exe');
 const result=run(previous,[derived,'-o',exe,'--unsafe','--allow-fs']);
 generations.push({...result,...pe(exe)});
 previous=exe;
}
if(generations.some(r=>r.image_sha256!==sha(compiler)))throw Error('native fixed point mismatch');
const backendGenerations=[];
previous=engine;
for(let i=0;i<3;i++){
 const exe=path.join(stage,'backend-self-'+i+'.exe');
 const result=run(previous,[path.join(root,'compilers/windows/compiler.sov'),'-o',exe,'--unsafe','--allow-fs']);
 backendGenerations.push({...result,...pe(exe)});
 if(sha(exe)!==sha(engine))throw Error('native backend fixed point mismatch');
 previous=exe;
}
if(fs.statSync(compiler).size>100000)throw Error('Windows core exceeds 100,000 bytes');
const negativeControls=[];
const isolated=path.join(stage,'isolated ü');
const isolatedCore=path.join(isolated,'compilers/windows/compiler.exe');
const isolatedPacks=path.join(isolated,'compilers/drivers');
fs.mkdirSync(path.dirname(isolatedCore),{recursive:true});
fs.mkdirSync(isolatedPacks,{recursive:true});
fs.copyFileSync(compiler,isolatedCore);
fs.copyFileSync(path.join(root,'compilers/drivers/index.json'),path.join(isolatedPacks,'index.json'));
const isolatedEngine=path.join(isolatedPacks,'sovren-backend-win-x64.pack');
const forbidden=path.join(stage,'must-not-exist.exe');
function refused(label){
 const p=spawnSync(isolatedCore,[path.join(stage,'hello ü.sov'),'-o',forbidden],{cwd:root,encoding:'utf8',timeout:15000,windowsHide:true});
 if(p.error||p.status!==2||fs.existsSync(forbidden))throw Error('pack negative control '+label+': '+JSON.stringify(p));
 negativeControls.push({case:label,rc:p.status,stderr:p.stderr.trim()});
}
refused('missing');
let bytes=Buffer.from(fs.readFileSync(engine));bytes[Math.floor(bytes.length/2)]^=1;
fs.writeFileSync(isolatedEngine,bytes);refused('same-length corruption');
fs.copyFileSync(path.join(root,'compilers/drivers/sovren-backend-linux-x64.pack'),isolatedEngine);refused('wrong host');
fs.writeFileSync(isolatedEngine,fs.readFileSync(engine).subarray(0,-1));refused('truncated');
fs.rmSync(isolatedEngine);
const result={schema:2,date:'2026-11-29',host:process.platform+' '+process.arch,execution:'Windows kernel',node:process.version,deadline_seconds:15,virtual_address_limit:'Windows native process; POSIX RLIMIT_AS does not apply',compiler_sha256:sha(compiler),source_sha256:sha(derived),fixed_point:true,negativeControls,core:pe(compiler),backend:pe(engine),backendGenerations,hello_2kib_goal_met:rows.find(r=>r.fixture==='hello').image_bytes<=2048,generations,rows};
fs.writeFileSync(path.join(stage,'evidence.json'),JSON.stringify(result,null,2)+'\n');
process.stdout.write(JSON.stringify(result,null,2)+'\n');
