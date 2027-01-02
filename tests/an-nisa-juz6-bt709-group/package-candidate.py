#!/usr/bin/env python3
import pathlib,json,hashlib,shutil
src=pathlib.Path('out/nisa-juz6-bt709-candidate');dst=pathlib.Path('out/nisa-juz6-bt709-package');stage=pathlib.Path(__file__).resolve().parent
dst.mkdir()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
qa=next(src.glob('*-qa.json'));q=json.loads(qa.read_text());assert q['passed'] and len(q['bt709_seek_checks'])==10 and all(all(x['passed'] for x in z['checks'].values()) for z in q['bt709_seek_checks'])
assert q['surah']==4 and q['ayah_range']==[148,176] and q['frames']==23269 and q['decoded_frames']==23269 and q['proof_chain_sha256']==sha(stage/'contract.json')
paths=[*src.glob('*-1080p.mp4'),*src.glob('*-timings.json'),*src.glob('*.srt'),*src.glob('*.vtt'),qa,src/'title/ident.jpg',src/'title/video-only.mp4',stage/'contract.json']
assert len(paths)==8
files=[]
for p in paths:
 assert p.is_file()
 target=dst/p.name;shutil.copy2(p,target);files.append({'name':target.name,'size':target.stat().st_size,'sha256':sha(target)})
(dst/'artifact-manifest.json').write_text(json.dumps({'status':'awaiting-independent-final-review','surah':4,'ayah_range':[148,176],'frames':23269,'files':files},indent=2)+'\n')
