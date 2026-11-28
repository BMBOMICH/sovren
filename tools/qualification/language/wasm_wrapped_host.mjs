// Qualification host for the actual generated wrapper source.
import fs from 'node:fs';
import {pathToFileURL} from 'node:url';
import os from 'node:os';
import path from 'node:path';
const [profile,filename,argsJson='[]',project]=process.argv.slice(2);
const args=JSON.parse(argsJson);let result;
if(profile==='6'){
  const html=fs.readFileSync(filename,'utf8');
  const source=html.split('<script type="module">')[1]?.split('</script>')[0];
  if(!source)throw new Error('HTML lacks module source');
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'sovren-html-'));
  let links=[];const blobs=new Map();const create=URL.createObjectURL;
  URL.createObjectURL=blob=>{const id='blob:'+blobs.size;blobs.set(id,blob);return id;};
  const output={textContent:'',dataset:{}};const controls={output,args:{value:JSON.stringify(args)},run:{},files:{},downloads:{replaceChildren(){links=[];},append(...items){links.push(...items.filter(x=>x.href));}}};
  globalThis.document={getElementById:id=>controls[id],createElement:()=>({})};
  try{
    const mod=path.join(temp,'app.mjs');fs.writeFileSync(mod,source);
    await import(pathToFileURL(mod));
    if(project){
      const files=[];
      const walk=dir=>{for(const ent of fs.readdirSync(dir,{withFileTypes:true})){const name=path.join(dir,ent.name);if(ent.isDirectory())walk(name);else if(ent.isFile()&&ent.name.endsWith('.sov'))files.push({name:ent.name,webkitRelativePath:'project/'+path.relative(project,name),arrayBuffer:async()=>fs.readFileSync(name)});}};
      walk(project);await controls.files.onchange({target:{files}});await controls.run.onclick();
      for(const link of links){const target=path.resolve(project,'.'+link.textContent);if(!target.startsWith(path.resolve(project)+path.sep))throw new Error('download path outside qualification project');fs.mkdirSync(path.dirname(target),{recursive:true});fs.writeFileSync(target,new Uint8Array(await blobs.get(link.href).arrayBuffer()));}
    }
    result={rc:Number(output.dataset.exitCode??1),stdout:output.textContent,stderr:''};
  }finally{URL.createObjectURL=create;fs.rmSync(temp,{recursive:true,force:true});}
}else{
  const mod=await import(pathToFileURL(filename));
  if(profile==='7'){
    const runtime=await mod.createSovren({cwd:process.cwd()});result=await runtime.run(args);
  }else{
    const filesystem=new mod.MemoryFS();
    if(project){const walk=dir=>{for(const ent of fs.readdirSync(dir,{withFileTypes:true})){const name=path.join(dir,ent.name);if(ent.isDirectory())walk(name);else if(ent.isFile()&&ent.name.endsWith('.sov'))filesystem.add('/'+path.relative(project,name),fs.readFileSync(name));}};walk(project);filesystem.add('/work/full-language/.directory','');}
    const runtime=await mod.default({cwd:'/',filesystem});result=await runtime.callMain(args);
    if(project)for(const name of filesystem.changed){const data=filesystem.files.get(name);if(!data)continue;const target=path.resolve(project,'.'+name);if(!target.startsWith(path.resolve(project)+path.sep))throw new Error('output path outside qualification project');fs.mkdirSync(path.dirname(target),{recursive:true});fs.writeFileSync(target,data);}
  }
}
process.stdout.write(JSON.stringify(result));
