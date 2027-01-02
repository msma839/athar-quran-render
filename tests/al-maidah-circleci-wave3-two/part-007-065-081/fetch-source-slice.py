#!/usr/bin/env python3
"""MP3-specific full source/cache decode with exact float PCM hashes. No arbitrary compressed byte range."""
import argparse,hashlib,json,subprocess,urllib.request,os,fcntl,urllib.parse
from pathlib import Path
ap=argparse.ArgumentParser();ap.add_argument('--fixture',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--local-source',type=Path)
x=ap.parse_args();m=json.loads(x.fixture.read_text());r=m['source']
start,end=m['source_samples'];real_start,real_end=m['source_real_samples'];pad=m['final_silence_padding_samples']
assert start==real_start and end==real_end+pad and 0<=start<real_end<=r['source_sample_frames']
assert r['surah']==5 and r['source_encoding']=='MP3' and r['sample_rate']==44100 and r['channels']==2
assert r['size']==170035239 and r['sha1']=='b4433a63f504c55d5818187baa24e9bbc2c04c75' and r['sha256']=='77368bda9e83e83454f94ee345824658deb401ee9a09a628c44f1c62317d3d3f'
assert 0<=pad<1470 and (not pad or real_end==r['source_sample_frames'])
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8<<20),b''):h.update(b)
 return h.hexdigest()
# Circle workspace contains only prepared byte-exact reviewed slices. Explicit
# cache failure is fatal; a render job must never download or decode again.
prepared=os.environ.get('ATHAR_MAIDAH_PREP_CACHE')
if prepared and not x.local_source:
 import shutil
 c=Path(prepared)/(m['segment']+'.wav')
 assert c.is_file() and not c.is_symlink(),'prepared reviewed source slice absent'
 info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,sample_rate,channels,duration_ts','-of','json',str(c)]))['streams'][0]
 assert info['codec_name']=='pcm_f32le' and info['sample_rate']=='44100' and info['channels']==2 and info['duration_ts']==end-start,info
 stream=subprocess.Popen(['ffmpeg','-v','error','-nostdin','-i',str(c),'-map','0:a:0','-c:a','copy','-f','f32le','-'],stdout=subprocess.PIPE)
 original=hashlib.sha256();whole=hashlib.sha256();count=0;real_bytes=(real_end-real_start)*8
 with stream.stdout as b:
  for data in iter(lambda:b.read(1<<20),b''):
   real=max(0,min(len(data),real_bytes-count));original.update(data[:real]);whole.update(data)
   assert not any(data[real:]),'nonzero end padding';count+=len(data)
 assert stream.wait()==0 and count==(end-start)*8 and original.hexdigest()==m['source_raw_sha256'] and whole.hexdigest()==m['source_pcm_sha256']
 assert not x.output.exists(),'refuse replacing previous exact audio'
 shutil.copyfile(c,x.output)
 assert sha(c)==sha(x.output)
 print('Shared workspace source slice verified',m['source_pcm_sha256'],flush=True)
 raise SystemExit(0)
cache=Path(os.environ.get('ATHAR_MAIDAH_SOURCE_CACHE',str(x.output.parent/'source-cache'))).resolve()
cache.mkdir(parents=True,exist_ok=True)
with (cache/'decode.lock').open('a') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 source=x.local_source or cache/'athar-surah-005-original-cc0.mp3'
 decoded=Path(os.environ.get('ATHAR_MAIDAH_SOURCE_PCM_CACHE',str(cache/'source-f32le.pcm'))).resolve()
 if not source.is_file():
  assert not x.local_source
  url=urllib.parse.urlparse(r['file_url']);assert url.scheme=='https' and url.hostname=='upload.wikimedia.org' and url.path
  tmp=source.with_suffix('.mp3.part');assert not tmp.exists()
  q=urllib.request.Request(r['file_url'],headers={'User-Agent':'Athar-Quran-Render/1.0 (CC0 verified complete source)','Accept-Encoding':'identity'})
  h=hashlib.sha256();n=0
  with urllib.request.urlopen(q,timeout=90) as resp,tmp.open('xb') as f:
   assert resp.status==200 and (not resp.headers.get('Content-Length') or int(resp.headers['Content-Length'])==r['size'])
   while True:
    b=resp.read(4<<20)
    if not b:break
    f.write(b);h.update(b);n+=len(b);assert n<=r['size']
  assert n==r['size'] and h.hexdigest()==r['sha256']
  tmp.replace(source)
 assert source.stat().st_size==r['size'] and sha(source)==r['sha256']
 if not decoded.exists():
  assert 'ATHAR_MAIDAH_SOURCE_PCM_CACHE' not in os.environ,'Explicit exact decoded cache absent'
  tmp=decoded.with_suffix('.pcm.part');assert not tmp.exists()
  subprocess.run(['ffmpeg','-v','error','-nostdin','-threads','1','-i',str(source),'-map','0:a:0','-vn','-sn','-dn','-c:a','pcm_f32le','-f','f32le',str(tmp)],check=True)
  assert tmp.stat().st_size==r['decoded_bytes'] and sha(tmp)==r['decoded_sha256'],'Decoder build mismatch; exact lossless PCM cache required'
  tmp.replace(decoded)
 assert decoded.stat().st_size==r['decoded_bytes'] and sha(decoded)==r['decoded_sha256'],'Decoded source checksum mismatch'
 raw=x.output.with_suffix('.pcm.part');assert not raw.exists() and not x.output.exists()
 h=hashlib.sha256()
 with decoded.open('rb') as f,raw.open('xb') as out:
  f.seek(real_start*8);remain=(real_end-real_start)*8
  while remain:
   b=f.read(min(remain,4<<20));assert b;out.write(b);h.update(b);remain-=len(b)
  assert h.hexdigest()==m['source_raw_sha256']
  if pad:b=bytes(pad*8);out.write(b);h.update(b)
 assert h.hexdigest()==m['source_pcm_sha256']
 subprocess.run(['ffmpeg','-v','error','-y','-f','f32le','-ar','44100','-ac','2','-i',str(raw),'-map','0:a:0','-c:a','copy',str(x.output)],check=True)
 info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,sample_rate,channels,duration_ts','-of','json',str(x.output)]))['streams'][0]
 assert info['codec_name']=='pcm_f32le' and info['sample_rate']=='44100' and info['channels']==2 and info['duration_ts']==end-start,info
 ss=subprocess.Popen(['ffmpeg','-v','error','-i',str(x.output),'-map','0:a:0','-c:a','copy','-f','f32le','-'],stdout=subprocess.PIPE);h=hashlib.sha256()
 with ss.stdout as p:
  for b in iter(lambda:p.read(4<<20),b''):h.update(b)
 assert ss.wait()==0 and h.hexdigest()==m['source_pcm_sha256']
 raw.unlink()
 print('Source MP3 and whole decoded PCM verified; real samples',real_end-start,'padding',pad,'payload SHA',h.hexdigest())
