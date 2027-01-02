#!/usr/bin/env python3
"""Fetch pinned original MP3 once; continuous decode and validate exact PCM once.
Only reviewed HF32 slice WAV(s) and licensed background(s) go to workspace.
Local preflight accepts existing authorized bytes only; no network in local mode.
"""
import os,sys,json,hashlib,subprocess,urllib.request,urllib.parse,urllib.error,time,email.utils,datetime,argparse,shutil
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
root=Path(__file__).resolve().parent
spec=spec_from_file_location('validate',root/'validate-fixtures.py');mod=module_from_spec(spec);spec.loader.exec_module(mod)
a=argparse.ArgumentParser();a.add_argument('out',type=Path);a.add_argument('--local-source',type=Path);a.add_argument('--local-pcm',type=Path);a.add_argument('--local-backgrounds',type=Path);a=a.parse_args()
assert bool(a.local_source)==bool(a.local_pcm)==bool(a.local_backgrounds),'local mode requires all source paths'
rows=json.loads((root/'fixture-index.json').read_text())['segments']
for r in rows:mod.load_segment(r['segment'])
assert len(rows)==3 and [r['segment'] for r in rows]==['004-027-040','005-041-050','006-051-064']
for x,y in zip(rows,rows[1:]):
 assert x['source_frames'][1]==y['source_frames'][0] and x['source_samples'][1]==y['source_samples'][0] and x['ayah_range'][1]+1==y['ayah_range'][0]

fixtures=[json.loads((root/('part-'+r['segment'])/'input/fixture.json').read_text()) for r in rows]
s=fixtures[0]['source'];assert all(x['source']==s for x in fixtures)
assert s['surah']==5 and s['license']=='CC0' and s['source_encoding']=='MP3' and s['sample_rate']==44100 and s['channels']==2
assert s['size']==170035239 and s['sha1']=='b4433a63f504c55d5818187baa24e9bbc2c04c75' and s['sha256']=='77368bda9e83e83454f94ee345824658deb401ee9a09a628c44f1c62317d3d3f'
assert s['decoded_bytes']==1499691712 and s['decoded_sha256']=='79d640511ea15a6ddd791fe6598673e7db6f2f219c26fe40c0fb9a046f4c36ea'
assert urllib.parse.urlsplit(s['file_url']).scheme=='https' and urllib.parse.urlsplit(s['file_url']).hostname=='upload.wikimedia.org'
o=a.out.resolve();o.mkdir(parents=True,exist_ok=False);audio=o/'audio';audio.mkdir();bg=o/'backgrounds';bg.mkdir()
ffver=subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0]
cache_dir=os.environ.get('ATHAR_MAIDAH_PERSISTENT_MP3_CACHE')
assert not (cache_dir and a.local_source),'explicit local preflight is isolated from persistent CI cache'
cache=Path(cache_dir).resolve() if cache_dir else None
cached=(cache/'original.mp3') if cache is not None else None
cache_hit=bool(cached is not None and cached.exists())
if cache_hit:assert cached.is_file() and not cached.is_symlink(),'invalid restored original MP3 cache entry'
source=a.local_source.resolve() if a.local_source else (cached if cache_hit else o/'original.mp3')
decoded=a.local_pcm.resolve() if a.local_pcm else o/'source-f32le.pcm'
def digest(path,algo):
 h=hashlib.new(algo)
 with path.open('rb') as f:
  for z in iter(lambda:f.read(4<<20),b''):h.update(z)
 return h.hexdigest()
if not a.local_source and not cache_hit:
 req=urllib.request.Request(s['file_url'],headers={'User-Agent':'Athar-Quran-Render/1.0 (CC0 verified project source; contact repository owner)','Accept-Encoding':'identity'})
 for attempt in range(2):
  try:resp=urllib.request.urlopen(req,timeout=120);break
  except urllib.error.HTTPError as exc:
   if exc.code!=429 or attempt:raise
   ra=exc.headers.get('Retry-After')
   if not ra:raise
   try:wait=float(ra)
   except ValueError:wait=(email.utils.parsedate_to_datetime(ra)-datetime.datetime.now(datetime.timezone.utc)).total_seconds()
   if not 0<=wait<=300:raise
   print('Respecting Retry-After',wait,flush=True);time.sleep(max(1,wait)+1)
 with resp,source.open('xb') as f:
  assert resp.status==200 and int(resp.headers.get('Content-Length') or s['size'])==s['size']
  total=0
  for z in iter(lambda:resp.read(4<<20),b''):
   f.write(z);total+=len(z);assert total<=s['size']
  assert total==s['size']
assert source.stat().st_size==s['size'] and digest(source,'sha1')==s['sha1'] and digest(source,'sha256')==s['sha256']
if cache is not None and not cache_hit:
 cache.mkdir(parents=True,exist_ok=True);assert not cached.exists(),'unexpected cache race';source.replace(cached);source=cached
if cache_hit:print('Exact original MP3 restored from immutable cache and verified by both SHA hashes',flush=True)

if not a.local_pcm:
 subprocess.run(['ffmpeg','-v','error','-nostdin','-threads','1','-i',str(source),'-map','0:a:0','-vn','-sn','-dn','-c:a','pcm_f32le','-f','f32le',str(decoded)],check=True)
assert decoded.stat().st_size==s['decoded_bytes'] and digest(decoded,'sha256')==s['decoded_sha256'],'decoder/source mismatch: fail closed, no timing approximation'
print('Exact full original MP3 and continuous decoded PCM verified',flush=True)
# Existing approved extraction tool; source/PCM cache explicit, no remote fallback.
env=dict(os.environ,ATHAR_MAIDAH_SOURCE_CACHE=str(o/'lock-cache'),ATHAR_MAIDAH_SOURCE_PCM_CACHE=str(decoded));env.pop('ATHAR_MAIDAH_PREP_CACHE',None)
for r in rows:
 p=root/('part-'+r['segment'])
 subprocess.run([sys.executable,str(p/'fetch-source-slice.py'),'--fixture',str(p/'input/fixture.json'),'--output',str(audio/(r['segment']+'.wav')),'--local-source',str(source)],env=env,check=True)
all_bg={}
for f in fixtures:
 for b in f['backgrounds']:
  assert b['licence']=='Mixkit Stock Video Free License' and urllib.parse.urlsplit(b['url']).hostname=='assets.mixkit.co'
  if b['id'] in all_bg:assert all_bg[b['id']]==b
  all_bg[b['id']]=b
for id,b in all_bg.items():
 target=bg/(str(id)+'.mp4')
 if a.local_backgrounds:
  local=a.local_backgrounds/(str(id)+'.mp4');assert local.is_file() and digest(local,'sha256')==b['sha256'];shutil.copyfile(local,target)
 else:subprocess.run(['curl','--fail','--location','--retry','1','--retry-max-time','300','--max-time','600',b['url'],'-o',str(target)],check=True)
 assert digest(target,'sha256')==b['sha256']
files=[{'name':str(f.relative_to(o)),'size':f.stat().st_size,'sha256':digest(f,'sha256')} for q in [audio,bg] for f in sorted(q.iterdir())]
assert sum(f['size'] for f in files)<1900000000
manifest={'verified':True,'source_sha1':s['sha1'],'source_sha256':s['sha256'],'source_original_bytes':s['size'],'decoded_source_sha256':s['decoded_sha256'],'decoded_source_bytes':s['decoded_bytes'],'ffmpeg':ffver,'mode':'local-pinned-preflight' if a.local_source else 'remote-single-original-verified-continuous-decode','persistent_original_cache':{'enabled':bool(cache),'restored_exact':cache_hit,'retention_days':1,'content':'original MP3 only; PCM continuously decoded and independently hash-verified every preparation'},'files':files,'segment_pcm_hashes':{r['segment']:r['source_pcm_sha256'] for r in rows}}
(o/'source-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
if not a.local_source:
 if cache is None:source.unlink()
 decoded.unlink()
print('All shared inputs verified',sum(f['size'] for f in files),flush=True)
