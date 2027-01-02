#!/usr/bin/env python3
"""Restore only existing exact approved artifact ZIPs; SHA and CRC before extraction."""
import argparse,hashlib,json,os,pathlib,stat,subprocess,zipfile,shutil
p=argparse.ArgumentParser();p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
contract=json.loads((pathlib.Path(__file__).resolve().parent/'contract.json').read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert os.environ.get('GITHUB_REPOSITORY')=='msma839/athar-quran-render'
token=os.environ.pop('GH_TOKEN')
a.out.mkdir(parents=True,exist_ok=True)
for s in contract['parts']:
 zpath=a.out/f"{s['part']}.zip";dest=a.out/s['part'];assert not zpath.exists() and not dest.exists()
 # Token is confined to official API host; curl strips Authorization on redirects to other hosts.
 url=f"https://api.github.com/repos/msma839/athar-quran-render/actions/artifacts/{s['artifact_id']}/zip"
 subprocess.run(['curl','-fsSL','--retry','2','--max-time','180','--proto','=https','--proto-redir','=https','-H',f'Authorization: Bearer {token}','-H','Accept: application/vnd.github+json','-o',str(zpath),url],check=True)
 assert zpath.stat().st_size==s['zip_bytes'] and sha(zpath)==s['zip_sha256']
 with zipfile.ZipFile(zpath) as z:
  entries=z.infolist();names=[x.filename for x in entries];assert len(names)==len(set(names))
  assert all(pathlib.PurePosixPath(n).name==n and n not in ('.','..') and '/' not in n and '\\' not in n for n in names)
  assert all(not n.is_dir() and stat.S_IFMT(n.external_attr>>16) in (0,stat.S_IFREG) for n in entries)
  assert z.testzip() is None
  mraw=z.read('artifact-manifest.json');assert hashlib.sha256(mraw).hexdigest()==s['manifest_sha256']
  m=json.loads(mraw);assert m['segment']==s['part'] and m['source_pcm_sha256']==s['source_pcm_sha256'] and m['frames']==s['independent_clock']['frames']
  assert set(names)=={f['name'] for f in m['files']}|{'artifact-manifest.json'}
  assert len(m['files'])==len(names)-1
  dest.mkdir()
  for entry in entries:
   with z.open(entry) as f,(dest/entry.filename).open('xb') as g:shutil.copyfileobj(f,g,1024*1024)
  for f in m['files']:
   q=dest/f['name'];assert q.stat().st_size==f['size'] and sha(q)==f['sha256']
  assert sha(dest/s['review_name'])==s['review_sha256'] and sha(dest/s['timing_name'])==s['timing_sha256']
 print('Exact original ZIP and every member verified:',s['part'],flush=True)
# Title visual input separately licensed and pinned, no source audio re-fetch.
bg=contract['title_background']; assert bg['licence']=='Mixkit Stock Video Free License'
f=a.out/'title-bg.mp4';assert not f.exists()
subprocess.run(['curl','-fsSL','--retry','2','--max-time','180','--proto','=https','--proto-redir','=https','-o',str(f),bg['url']],check=True);assert sha(f)==bg['sha256']
