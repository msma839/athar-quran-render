#!/usr/bin/env python3
"""Archive one validated review, its verified timing and proof; never raw credentials."""
import hashlib,json,shutil,sys
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
modpath=Path(__file__).with_name('validate-fixtures.py');s=spec_from_file_location('fixture_validation',modpath);m=module_from_spec(s);s.loader.exec_module(m)
segment,source,out=sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]);row=m.load_segment(segment)
reports=['verify.json','check-pages.json','check-timing.json','audio-integrity.json','clock-integrity.json','centering.json','clock-video-only.json']
for f in reports:
    p=source/f; x=json.loads(p.read_text())
    if x.get('passed') is not True: raise ValueError('verification failed: '+f)
review=list(source.glob('athar-surah-003-*-1080p-review.mp4')); timings=list(source.glob('athar-surah-003-*-timings.json'))
if len(review)!=1 or len(timings)!=1: raise ValueError('missing or duplicate review/timings')
t=json.loads(timings[0].read_text()); h=m.sha256(review[0]);
if t.get('master_sha256')!=h: raise ValueError('master hash mismatch')
if t.get('fixture',{}).get('source_pcm_sha256')!=row['source_pcm_sha256']: raise ValueError('source proof mismatch')
# Source range receipt name is pinned by the reviewed index before deployment.
receipt=source/row['source_receipt_filename'];source_receipt=json.loads(receipt.read_text())
if source_receipt.get('verified') is not True or source_receipt.get('codec')!='pcm_f32le': raise ValueError('source format/verification mismatch')
if source_receipt.get('payload_sha256')!=row['source_pcm_sha256'] or source_receipt.get('source_pcm_sha256')!=row['source_pcm_sha256']: raise ValueError('padded source receipt mismatch')
if source_receipt.get('source_raw_sha256')!=row['source_raw_sha256']: raise ValueError('original source byte receipt mismatch')
pad=row['final_silence_padding_samples']
if not (isinstance(pad,int) and 0<=pad<1470 and source_receipt.get('padding_samples')==pad and source_receipt.get('source_samples')==row['frames']*1470 and source_receipt.get('real_samples')+pad==source_receipt.get('source_samples')): raise ValueError('source/frame clock mismatch')
if pad==0 and row['source_raw_sha256']!=row['source_pcm_sha256']: raise ValueError('unexpected padding/hash mismatch')

extra=[*source.glob('athar-surah-003-*.srt'),*source.glob('athar-surah-003-*.vtt')]
proof=[source/f for f in reports]+[receipt,*extra]
if out.exists(): raise ValueError('refuse replacing prior output')
out.mkdir(parents=True);files=[review[0],timings[0],*proof]
for p in files: shutil.copyfile(p,out/p.name)
manifest={'segment':segment,'source_pcm_sha256':row['source_pcm_sha256'],'frames':row['frames'],'files':[{ 'name':p.name,'size':p.stat().st_size,'sha256':m.sha256(p)} for p in out.iterdir()]}
(out/'artifact-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest))
