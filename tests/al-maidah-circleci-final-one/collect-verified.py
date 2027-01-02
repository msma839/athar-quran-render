#!/usr/bin/env python3
"""Archive one validated review, its verified timing and proof; never raw credentials."""
import hashlib,json,shutil,sys
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
modpath=Path(__file__).with_name('validate-fixtures.py');s=spec_from_file_location('fixture_validation',modpath);m=module_from_spec(s);s.loader.exec_module(m)
segment,source,out=sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]);row=m.load_segment(segment)
reports=['verify.json','check-pages.json','check-timing.json','audio-integrity.json','clock-integrity.json','centering.json','clock-video-only.json']
if row['requires_basmala']:reports.append('basmala-safe-position.json')
for f in reports:
    p=source/f; x=json.loads(p.read_text())
    if x.get('passed') is not True: raise ValueError('verification failed: '+f)
review=list(source.glob('athar-surah-005-*-1080p-review.mp4')); timings=list(source.glob('athar-surah-005-*-timings.json'))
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

center_ref=json.loads((Path(__file__).parent/'static-proofs'/(segment+'.json')).read_text())
center_actual=json.loads((source/'centering.json').read_text())
a={(x['card'],tuple(x['after_bbox']),x['after_rgba_sha256']) for x in center_actual['rows']}
b={(x['card'],tuple(x['after_bbox']),x['after_rgba_sha256']) for x in center_ref['rows']}
assert len(center_actual['rows'])==len(center_ref['rows']) and a==b,'actual generated card differs from exact locally reviewed glyph geometry'
if row['requires_basmala']:
    reference=json.loads((Path(__file__).parent/'static-proofs'/(segment+'-basmala.json')).read_text())
    actual=json.loads((source/'basmala-safe-position.json').read_text())
    assert actual['native_rgba_sha256']==actual['final_rgba_sha256']==reference['final_rgba_sha256'] and actual['horizontal_shift']==0 and actual['all_native_nonzero_alpha_pixels_preserved']
else:
    assert not (source/'basmala-safe-position.json').exists()
assert all(t['checks'][n]['passed'] for n in (['verify','check-pages','check-timing','audio-integrity','clock-integrity','centering']+(['basmala-safe-position'] if row['requires_basmala'] else [])))
assert t['delivery_clock']['frames']==row['frames'] and t['fixture']==json.loads((Path(__file__).parent/('part-'+segment)/'input/fixture.json').read_text())
prep=source/'prepared-source-manifest.json';pp=json.loads(prep.read_text()); assert pp['verified'] and pp['source_sha256']==t['fixture']['source']['sha256'] and pp['decoded_source_sha256']==t['fixture']['source']['decoded_sha256']
extra=[*source.glob('athar-surah-005-*.srt'),*source.glob('athar-surah-005-*.vtt')]
assert len(extra)==2 and {x.suffix for x in extra}=={'.srt','.vtt'};proof=[source/f for f in reports]+[receipt,prep,*extra]
if row.get('continuous_seams',0)>0:
    hc=source/'hardcut-seam-check.json'; sc=source/'check-timing-stock-original.json'; resolved=json.loads((source/'check-timing.json').read_text())
    if json.loads(hc.read_text()).get('passed') is not True or resolved.get('original_stock_result')!=json.loads(sc.read_text()): raise ValueError('hardcut evidence mismatch')
    proof.extend([hc,sc])
if out.exists(): raise ValueError('refuse replacing prior output')
out.mkdir(parents=True);files=[review[0],timings[0],*proof]
for p in files: shutil.copyfile(p,out/p.name)
manifest={'segment':segment,'source_pcm_sha256':row['source_pcm_sha256'],'frames':row['frames'],'files':[{ 'name':p.name,'size':p.stat().st_size,'sha256':m.sha256(p)} for p in out.iterdir()]}
(out/'artifact-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest))
