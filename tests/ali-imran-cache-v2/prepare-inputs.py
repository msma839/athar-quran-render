#!/usr/bin/env python3
"""Single shared compliant acquisition: exact CC0 original once, five licensed background files once."""
from pathlib import Path
import json,sys,hashlib,subprocess,urllib.parse,urllib.request,urllib.error,time,email.utils,datetime
from validate_fixtures_import import validate_all
root=Path(__file__).resolve().parent
idx=json.loads((root/'fixture-index.json').read_text());rows=idx['segments']
validate_all(root,rows)
src=[json.loads((root/('part-'+r['segment'])/'input/fixture.json').read_text()) for r in rows]
s=src[0]['source'];assert all(m['source']==s for m in src)
assert s['licence']=='CC0' and s['size']==1791154100 and s['sha1']=='6d16eeb75e15edeb23fc08f2789f1720851019c0'
assert urllib.parse.urlsplit(s['url']).hostname=='upload.wikimedia.org'
out=Path(sys.argv[1]).resolve();out.mkdir(parents=True,exist_ok=False)
audio=out/'audio';audio.mkdir(); backgrounds=out/'backgrounds';backgrounds.mkdir()
original=out/'original.wav'
def digest(path,algo):
 h=hashlib.new(algo)
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1<<20),b''):h.update(block)
 return h.hexdigest()
# One full download replaces N parallel range requests. Only retry 429 once
# when Retry-After explicitly grants a bounded wait; otherwise fail and defer.
req=urllib.request.Request(s['url'],headers={'User-Agent':'Athar-Quran-Render/1.0 (CC0 verified project source; contact repository owner)','Accept-Encoding':'identity'})
for attempt in range(2):
 try:
  resp=urllib.request.urlopen(req,timeout=120)
  break
 except urllib.error.HTTPError as exc:
  if exc.code!=429 or attempt:raise
  ra=exc.headers.get('Retry-After')
  if not ra:raise
  try:wait=float(ra)
  except ValueError:wait=(email.utils.parsedate_to_datetime(ra)-datetime.datetime.now(datetime.timezone.utc)).total_seconds()
  if not 0<=wait<=300:raise
  print('Source rate limit; respecting Retry-After',wait,flush=True)
  time.sleep(max(1,wait)+1)
with resp,original.open('xb') as f:
 assert resp.status==200 and int(resp.headers.get('Content-Length') or s['size'])==s['size']
 count=0
 while True:
  b=resp.read(1<<20)
  if not b:break
  f.write(b);count+=len(b);assert count<=s['size']
assert count==s['size'] and digest(original,'sha1')==s['sha1'] and digest(original,'sha256')==s['sha256']
print('Exact original verified, extracting distinct slices',flush=True)
for r in rows:
 path=root/('part-'+r['segment'])
 subprocess.run([sys.executable,str(path/'fetch-source-slice.py'),'--fixture',str(path/'input/fixture.json'),'--output',str(audio/(r['segment']+'.wav')),'--local-source',str(original)],check=True)
original.unlink()
bg={}
for m in src:
 for b in m['backgrounds']:
  assert b['licence']=='Mixkit Stock Video Free License' and urllib.parse.urlsplit(b['url']).hostname=='assets.mixkit.co'
  if b['id'] in bg:assert bg[b['id']]==b
  bg[b['id']]=b
for k,b in bg.items():
 target=backgrounds/(str(k)+'.mp4')
 subprocess.run(['curl','--fail','--location','--retry','1','--retry-max-time','300','--max-time','600',b['url'],'-o',str(target)],check=True)
 assert digest(target,'sha256')==b['sha256']
files=[{'name':str(f.relative_to(out)),'size':f.stat().st_size,'sha256':digest(f,'sha256')} for q in (audio,backgrounds) for f in sorted(q.iterdir())]
assert sum(x['size'] for x in files)<1900000000,'workspace cache exceeds bounded storage allocation'
(out/'source-manifest.json').write_text(json.dumps({'verified':True,'source_sha256':s['sha256'],'files':files},indent=2)+'\n')
print('All source slices and background cache verified',sum(x['size'] for x in files),flush=True)
