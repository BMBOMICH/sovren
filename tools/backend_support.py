"""Registry access shared by discovery, builds, integrity checks and CI."""
import hashlib,json,platform
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def validate_registry(data):
 if not isinstance(data,dict) or data.get('schema')!=2:
  raise ValueError('registry must be a schema-2 object')
 entries=data.get('entries')
 if not isinstance(entries,list) or not entries:
  raise ValueError('registry entries must be a nonempty list')
 ids=[]
 for index,entry in enumerate(entries):
  if not isinstance(entry,dict) or not isinstance(entry.get('id'),str) or not entry['id']:
   raise ValueError(f'registry row {index} requires a nonempty string identity')
  if entry['id'] in ids:raise ValueError('duplicate registry identity: '+entry['id'])
  ids.append(entry['id'])
 return entries

def load():
 return validate_registry(json.loads((ROOT/'compilers/registry.json').read_text(encoding='utf-8')))

def integrity(entry,views=False):
 errors=[]
 if not isinstance(entry,dict):return ['registry entry must be an object']
 def pin(name,sha,label,physical=False):
  if not isinstance(name,str) or not name or Path(name).is_absolute() or '..' in Path(name).parts:
   errors.append('invalid '+label+' path');return
  if not isinstance(sha,str) or len(sha)!=64 or any(c not in '0123456789abcdef' for c in sha):
   errors.append('invalid '+label+' SHA256');return
  p=ROOT/name
  if not p.is_file() or physical and p.is_symlink():errors.append('missing or invalid '+label+': '+name)
  elif digest(p)!=sha:errors.append(label+' hash mismatch: '+name)
 for key in ['source','executable']:
  if key=='source' and entry.get(key,'missing') is None:
   if entry.get('source_sha256') is not None:errors.append('nullable source cannot have a hash')
   if not isinstance(entry.get('shared_source_sha256'),dict) or not entry['shared_source_sha256']:
    errors.append('nullable source requires pinned shared sources')
  else:pin(entry.get(key),entry.get(key+'_sha256'),key)
 for field in ['shared_source_sha256']+(['entrypoint_sha256'] if views else []):
  table=entry.get(field,{})
  if not isinstance(table,dict):errors.append('invalid '+field+' mapping');continue
  for name,sha in table.items():pin(name,sha,field,physical=field=='entrypoint_sha256')
 if views:
  name=entry.get('compatibility_source','missing')
  if name is None:
   if entry.get('compatibility_source_sha256') is not None:errors.append('nullable compatibility source cannot have a hash')
  else:pin(name,entry.get('compatibility_source_sha256'),'compatibility source',physical=True)
 return errors

def select(name,allow_experimental=False,features=()):
 entry=next((e for e in load() if e['id']==name),None)
 if not entry:raise ValueError('unknown backend: '+name)
 errors=integrity(entry)
 if errors:raise ValueError('; '.join(errors))
 if platform.system()!='Linux' or platform.machine().lower() not in ['x86_64','amd64']:raise ValueError('these driver binaries require a Linux x86-64 host; output target is not a compiler-host port')
 if entry['availability']=='experimental' and not allow_experimental:raise ValueError('uncertified backend; explicitly pass --allow-experimental to use legacy output without a semantics guarantee')
 if features:
  evidence=ROOT/'compilers/capabilities.json'
  if not evidence.is_file():raise ValueError('feature certification evidence is missing')
  profiles=json.loads(evidence.read_text(encoding='utf-8'))['profiles'];profile=profiles.get(entry['capability_profile'],{})
  for feature in features:
   if profile.get('features',{}).get(feature)!='tested':raise ValueError('required feature is not certified: '+feature)
 return entry
def source_snapshot():
 paths=[ROOT/'tools/fast/rt.sov']
 for root in ['compilers','library','frontend','runtime']:
  paths.extend(p for p in (ROOT/root).rglob('*.sov') if p.is_file() and not p.is_symlink())
 return {p.relative_to(ROOT).as_posix():digest(p) for p in sorted(set(paths))}

def layout_integrity():
 errors=[]
 base=ROOT/'compilers'
 allowed={base,base/'shared',base/'webassembly'/'shared'}
 for entry in load():
  folder=ROOT/entry['canonical_directory']
  while folder!=ROOT:
   allowed.add(folder)
   if folder==base:break
   folder=folder.parent
 for folder in base.rglob('*'):
  if folder.is_dir() and not folder.is_relative_to(base/'shared') and '__pycache__' not in folder.parts and folder not in allowed:
   errors.append('unregistered compiler directory: '+folder.relative_to(ROOT).as_posix())
 return errors
