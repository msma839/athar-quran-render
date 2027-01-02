#!/usr/bin/env python3
"""Archive one validated review, its verified timing and proof; never raw credentials."""
import hashlib,json,shutil,sys
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
modpath=Path(__file__).with_name('validate-fixtures.py');s=spec_from_file_location('fixture_validation',modpath);m=module_from_spec(s);s.loader.exec_module(m)
segment,source,out=sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]);row=m.load_segment(segment)
reports=['verify.json','check-pages.json','check-timing.json','audio-integrity.json','clock-integrity.json','centering.json','clock-video-only.json','background-sequence-proof.json']
for f in reports:
    p=source/f; x=json.loads(p.read_text())
    if x.get('passed') is not True: raise ValueError('verification failed: '+f)
q=json.loads((source/'background-sequence-proof.json').read_text())
assert q['frames']==row['frames'] and q['fps']==30 and q['policy']=='native-fresh-stock-one-pass-no-loop' and q['loop_instances']==0 and q['repeated_source_duration_seconds']==0.0 and q['source_footage_speed']==1.0 and q['unique_assets']==row['unique_background_ids']
fixture=json.loads((modpath.parent/('part-'+segment)/'input/fixture.json').read_text())
assert [x['source_sha256'] for x in q['clips']]==[x['sha256'] for x in fixture['backgrounds']] and [x['used_frames'] for x in q['clips']]==[x['frames'] for x in fixture['background_sequence']['clips']] and [x['output_frames'] for x in q['clips']]==[x['output_frames'] for x in fixture['background_sequence']['clips']]
review=list(source.glob('athar-surah-006-*-1080p-review.mp4')); timings=list(source.glob('athar-surah-006-*-timings.json'))
if len(review)!=1 or len(timings)!=1: raise ValueError('missing or duplicate review/timings')
t=json.loads(timings[0].read_text()); h=m.sha256(review[0]);
if t.get('master_sha256')!=h: raise ValueError('master hash mismatch')
if t.get('fixture',{}).get('source_pcm_sha256')!=row['source_pcm_sha256']: raise ValueError('source proof mismatch')
# Source range receipt name is pinned by the reviewed index before deployment.
receipt=source/row['source_receipt_filename'];source_receipt=json.loads(receipt.read_text())
if source_receipt.get('verified') is not True or source_receipt.get('audio_codec')!='pcm_f32le': raise ValueError('source format/verification mismatch')
if source_receipt.get('payload_sha256')!=row['source_pcm_sha256'] or source_receipt.get('source_pcm_sha256')!=row['source_pcm_sha256']: raise ValueError('padded source receipt mismatch')
if source_receipt.get('source_raw_sha256')!=row['source_raw_sha256']: raise ValueError('original source byte receipt mismatch')
pad=row['final_silence_padding_samples']
expected=row['source_samples'];real=row['source_real_samples']
if not (isinstance(expected,list) and len(expected)==2 and all(isinstance(n,int) for n in expected) and isinstance(real,list) and len(real)==2 and all(isinstance(n,int) for n in real) and 0<=pad<1470 and source_receipt.get('padding_samples')==pad and source_receipt.get('source_samples')==expected and source_receipt.get('real_samples')==real and expected[0]==real[0] and expected[1]-expected[0]==row['frames']*1470 and real[1]+pad==expected[1]): raise ValueError('source/frame clock mismatch')
if pad==0 and row['source_raw_sha256']!=row['source_pcm_sha256']: raise ValueError('unexpected padding/hash mismatch')

extra=[*source.glob('athar-surah-006-*.srt'),*source.glob('athar-surah-006-*.vtt')]
proof=[source/f for f in reports]+[receipt,*extra]
if row['ayah_range'][0]==1:
    bp=source/'basmala-safe-position.json'
    if json.loads(bp.read_text()).get('passed') is not True:raise ValueError('Basmala safe-position proof failed')
    proof.append(bp)
if row.get('continuous_seams',0)>0:
    hc=source/'hardcut-seam-check.json'; sc=source/'check-timing-stock-original.json'; resolved=json.loads((source/'check-timing.json').read_text())
    if json.loads(hc.read_text()).get('passed') is not True or resolved.get('original_stock_result')!=json.loads(sc.read_text()): raise ValueError('hardcut evidence mismatch')
    proof.extend([hc,sc])
if out.exists(): raise ValueError('refuse replacing prior output')
out.mkdir(parents=True);files=[review[0],timings[0],*proof]
for p in files: shutil.copyfile(p,out/p.name)
manifest={'segment':segment,'source_pcm_sha256':row['source_pcm_sha256'],'frames':row['frames'],'files':[{ 'name':p.name,'size':p.stat().st_size,'sha256':m.sha256(p)} for p in out.iterdir()]}
(out/'artifact-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest))
