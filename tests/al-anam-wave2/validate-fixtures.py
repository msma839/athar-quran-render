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
    if row['source_samples'][1]-row['source_samples'][0]!=row['frames']*1470:raise ValueError('source frame span mismatch')
    folder=root/('part-'+segment)
    expected=row['file_sha256']
    paths={str(p.relative_to(folder)):p for p in folder.rglob('*') if p.is_file()}
    if set(expected)!=set(paths): raise ValueError('unexpected/missing fixture files')
    for name,p in paths.items():
        if p.is_symlink() or not p.resolve().is_relative_to(folder.resolve()) or sha256(p)!=expected[name]: raise ValueError('fixture mismatch: '+name)
    for n,h in row.get('static_extra_proofs',{}).items():
        q=root/'static-proofs'/n
        if q.is_symlink() or not q.is_file() or sha256(q)!=h: raise ValueError('extra static proof mismatch: '+n)
    if 'run-fixture.py' not in paths: raise ValueError('runner not present')
    import importlib.util
    fp=folder/'validate_stock_plan.py'
    spec=importlib.util.spec_from_file_location('exact_stock_validation',fp);validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
    fixture=json.loads((folder/'input/fixture.json').read_text());alloc=json.loads((folder/'input/fresh-background-allocation.json').read_text())
    if validator.validate(fixture,alloc) is not True:raise ValueError('stock plan invalid')
    if row['background_frames']!=row['frames'] or row['unique_background_ids']!=[x['id'] for x in fixture['backgrounds']] or row['background_loop_instances']!=0:raise ValueError('background ledger mismatch')
    if len(set(i for r in index['segments'] for i in r['unique_background_ids']))!=sum(len(r['unique_background_ids']) for r in index['segments']):raise ValueError('stock reused across this provider wave')

    for name,h in index['renderer_sha256'].items():
        p=Path.cwd()/name
        if sha256(p)!=h: raise ValueError('approved renderer mismatch: '+name)
    return row

if __name__=='__main__':
    row=load_segment(sys.argv[1]);print(json.dumps({k:row[k] for k in ('segment','frames','source_pcm_sha256','status')}))
