#!/usr/bin/env python3
import hashlib,json,sys
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec
p=Path(__file__).resolve().parent;s=spec_from_file_location('fixture_validation',p/'validate-fixtures.py');m=module_from_spec(s);s.loader.exec_module(m)
segment,cache=sys.argv[1],Path(sys.argv[2]).resolve()
r=m.load_segment(segment);f=json.loads((p/('part-'+segment)/'input/fixture.json').read_text());ss=f['source']
manifest=json.loads((cache/'source-manifest.json').read_text());assert manifest['verified'] and manifest['source_sha1']==ss['sha1'] and manifest['source_sha256']==ss['sha256'] and manifest['decoded_source_sha256']==ss['decoded_sha256'] and manifest['decoded_source_bytes']==ss['decoded_bytes']
assert manifest['segment_pcm_hashes'][segment]==r['source_pcm_sha256']
entries={x['name']:x for x in manifest['files']}
need={'audio/'+segment+'.wav',*('backgrounds/'+str(x['id'])+'.mp4' for x in f['backgrounds'])}
for n in need:
 x=entries[n];q=cache/n;assert q.is_file() and not q.is_symlink() and q.resolve().is_relative_to(cache) and q.stat().st_size==x['size'] and m.sha256(q)==x['sha256']
for b in f['backgrounds']:assert entries['backgrounds/'+str(b['id'])+'.mp4']['sha256']==b['sha256']
print('Exact prepared source manifest, slice WAV and required backgrounds verified',segment)
