#!/usr/bin/env python3
"""Fetch audited exact PCM float32 bytes from CC0 RIFF via one bounded public HTTP range."""
import argparse,hashlib,json,subprocess,urllib.request,os,shutil
from pathlib import Path
ap=argparse.ArgumentParser()
ap.add_argument('--fixture',type=Path,required=True)
ap.add_argument('--output',type=Path,required=True)
ap.add_argument('--local-source',type=Path,default=None,help='test against already verified full original')
x=ap.parse_args()
m=json.loads(x.fixture.read_text()); r=m['source']; start,end=m['source_samples']; real_start,real_end=m['source_real_samples']; pad=m['final_silence_padding_samples']
assert start==real_start and end==real_end+pad and 0<=start<real_end<=r['source_sample_frames']
assert r['source_sample_bytes']==8 and r['sample_rate']==44100 and r['channels']==2 and r['pcm_codec']=='pcm_f32le'
assert 0<=pad<1470 and (not pad or real_end==r['source_sample_frames'])
off=r['source_data_offset']; byte_start=off+start*8; byte_end=off+real_end*8-1
expected_bytes=byte_end-byte_start+1
cache=os.environ.get('ATHAR_ALI_PREP_CACHE')
if cache and not x.local_source:
 c=Path(cache)/(m['segment']+'.wav')
 assert c.is_file() and not c.is_symlink(),'prepared exact source slice missing'
 info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,sample_rate,channels,duration_ts','-of','json',str(c)]))['streams'][0]
 assert info['codec_name']=='pcm_f32le' and info['sample_rate']=='44100' and info['channels']==2 and info['duration_ts']==end-start,info
 stream=subprocess.Popen(['ffmpeg','-v','error','-i',str(c),'-map','0:a:0','-c:a','copy','-f','f32le','-'],stdout=subprocess.PIPE)
 whole=hashlib.sha256();original=hashlib.sha256();count=0
 with stream.stdout as b:
  for data in iter(lambda:b.read(1<<20),b''):
   real=max(0,min(len(data),expected_bytes-count))
   original.update(data[:real]);whole.update(data)
   assert not any(data[real:]),'nonzero EOF padding'
   count+=len(data)
 assert stream.wait()==0 and count==(end-start)*8 and original.hexdigest()==m['source_raw_sha256'] and whole.hexdigest()==m['source_pcm_sha256']
 assert not x.output.exists(),'refuse replacing previous audio output'
 shutil.copyfile(c,x.output)
 print('prepared source slice verified exact PCM',m['source_pcm_sha256'],flush=True)
 raise SystemExit(0)
raw=x.output.with_suffix('.pcm.part')
assert not raw.exists(),'retain initial diagnostic, refuse overwrite'
sha=hashlib.sha256(); written=0
with raw.open('xb') as f:
 if x.local_source:
  src=x.local_source.open('rb'); src.seek(byte_start)
 else:
  req=urllib.request.Request(r['url'],headers={'Range':f'bytes={byte_start}-{byte_end}','User-Agent':'Athar-Quran-Render/1.0 (CC0 verified source interval)','Accept-Encoding':'identity'})
  src=urllib.request.urlopen(req,timeout=90)
  assert src.status==206 and src.headers.get('Content-Range')==f'bytes {byte_start}-{byte_end}/{r["size"]}', (src.status,src.headers.get('Content-Range'))
  assert int(src.headers.get('Content-Length') or expected_bytes)==expected_bytes
 with src:
  while written<expected_bytes:
   data=src.read(min(1<<20,expected_bytes-written))
   assert data,'incomplete exact audio range'
   f.write(data);sha.update(data);written+=len(data)
  if not x.local_source: assert not src.read(1),'oversized response'
 assert sha.hexdigest()==m['source_raw_sha256'],('raw source slice SHA mismatch',sha.hexdigest())
 if pad:
  zeros=bytes(pad*8);f.write(zeros);sha.update(zeros)
assert sha.hexdigest()==m['source_pcm_sha256'],('padded source SHA mismatch',sha.hexdigest())
# No quantization, no resampling; wrap the byte-identical float32 samples.
subprocess.run(['ffmpeg','-v','error','-y','-f','f32le','-ar','44100','-ac','2','-i',str(raw),'-map','0:a:0','-c:a','copy',str(x.output)],check=True)
info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,sample_rate,channels,duration_ts','-of','json',str(x.output)]))['streams'][0]
assert info['codec_name']=='pcm_f32le' and info['sample_rate']=='44100' and info['channels']==2 and info['duration_ts']==end-start,info
# Independently verify actual WAV packet payload byte equality after wrapping.
ss=subprocess.Popen(['ffmpeg','-v','error','-i',str(x.output),'-map','0:a:0','-c:a','copy','-f','f32le','-'],stdout=subprocess.PIPE)
h=hashlib.sha256()
with ss.stdout as p:
 for b in iter(lambda:p.read(1<<20),b''):h.update(b)
assert ss.wait()==0 and h.hexdigest()==m['source_pcm_sha256']
raw.unlink()
print('source slice verified exact bytes:',written,'real samples:',real_end-start,'pad:',pad,'sha256:',h.hexdigest(),flush=True)
