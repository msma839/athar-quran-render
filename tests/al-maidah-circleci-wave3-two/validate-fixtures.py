#!/usr/bin/env python3
"""Fail-closed preflight for one explicitly reviewed project fixture."""
import hashlib, json, re, sys
from pathlib import Path

def sha256(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def load_segment(segment):
    if not re.fullmatch(r'\d{3}-\d{3}-\d{3}',segment): raise ValueError('invalid segment')
    root=Path(__file__).resolve().parent
    index=json.loads((root/'fixture-index.json').read_text())
    matches=[r for r in index['segments'] if r['segment']==segment]
    if len(matches)!=1: raise ValueError('segment absent or duplicate')
    row=matches[0]
    if row['status']!='reviewed-ready' or row['frames']<=0 or not all(re.fullmatch(r'[0-9a-f]{64}',row[k]) for k in ('source_pcm_sha256','source_raw_sha256')) or not 0<=row['final_silence_padding_samples']<1470: raise ValueError('segment not reviewed')
    if row.get('static_centers_passed') is not True or row.get('static_card_split_files_absent') is not True: raise ValueError('static review incomplete')
    stat=root/'static-proofs'/(segment+'.json')
    if sha256(stat)!=row['static_centering_sha256'] or json.loads(stat.read_text()).get('passed') is not True:raise ValueError('static proof mismatch')
    assert row['requires_basmala'] is (row['ayah_range'][0]==1)
    if row['requires_basmala']:
        assert sha256(root/'static-proofs'/(segment+'-basmala.json'))==row['static_basmala_sha256']
        b=json.loads((root/'static-proofs'/(segment+'-basmala.json')).read_text());assert b['passed'] and b['horizontal_shift']==0 and b['native_rgba_sha256']==b['final_rgba_sha256'] and b['all_native_nonzero_alpha_pixels_preserved']
    else:
        assert not (root/'static-proofs'/(segment+'-basmala.json')).exists()
    if row['source_samples'][1]-row['source_samples'][0]!=row['frames']*1470:raise ValueError('source frame span mismatch')
    folder=root/('part-'+segment)
    expected=row['file_sha256']
    paths={str(p.relative_to(folder)):p for p in folder.rglob('*') if p.is_file()}
    if set(expected)!=set(paths): raise ValueError('unexpected/missing fixture files')
    for name,p in paths.items():
        if p.is_symlink() or not p.resolve().is_relative_to(folder.resolve()) or sha256(p)!=expected[name]: raise ValueError('fixture mismatch: '+name)
    fixture=json.loads((folder/'input/fixture.json').read_text())
    assert sha256(folder/'input/fixture.json')==row['fixture_sha256'] and fixture['segment']==segment
    assert fixture['source_frames']==row['source_frames'] and fixture['source_samples']==row['source_samples'] and fixture['source_pcm_sha256']==row['source_pcm_sha256']
    for fn,h in fixture['input_sha256'].items():assert sha256(folder/'input'/fn)==h
    if 'run-fixture.py' not in paths: raise ValueError('runner not present')
    for name,h in index['renderer_sha256'].items():
        p=Path.cwd()/name
        if sha256(p)!=h: raise ValueError('approved renderer mismatch: '+name)
    return row

if __name__=='__main__':
    row=load_segment(sys.argv[1]);print(json.dumps({k:row[k] for k in ('segment','frames','source_pcm_sha256','status')}))
