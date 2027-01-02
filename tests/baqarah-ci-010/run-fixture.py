#!/usr/bin/env python3
"""Portable CI proof: approved Athar main source + explicit pre-reviewed local interval.
All downloads are licensed origins, no credentials, no deploy/publish. Run from repo root.
"""
import argparse,json,hashlib,subprocess,sys,os,wave,importlib.util
from pathlib import Path
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
p=Path(__file__).resolve().parent;repo=Path.cwd();inputs=p/'input';a=argparse.ArgumentParser();a.add_argument('--jobs',type=int,default=2);a.add_argument('--threads',type=int,default=2);a.add_argument('--out',type=Path,default=Path('out/baqarah-ci-010'));a.add_argument('--cloud-url');a.add_argument('--cloud-sha');args=a.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
def sha(f):
 h=hashlib.sha256()
 with open(f,'rb') as r:
  for x in iter(lambda:r.read(1<<20),b''):h.update(x)
 return h.hexdigest()
def run(*x):subprocess.run(list(map(str,x)),check=True)
def ff(*x):run('ffmpeg','-v','error','-y',*x)
def probe(f):return json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,width,height,nb_frames,r_frame_rate,pix_fmt','-of','json',str(f)]))['streams'][0]
def check(f,n):
 x=probe(f);assert x['codec_name']=='h264' and x['width']==1920 and x['height']==1080 and x['r_frame_rate']=='30/1' and x['pix_fmt']=='yuv420p' and int(x['nb_frames'])==n,x
m=json.loads((inputs/'fixture.json').read_text());t=json.loads((inputs/'timeline.json').read_text());d=json.loads((inputs/'data.json').read_text());assert len(t['global_card_map'])==d['ayahCount']==11
for n,h in m['input_sha256'].items():assert sha(inputs/n)==h,(n,'fixture mismatch')
for n,h in m['renderer']['sha256'].items():assert sha(repo/n)==h,(n,'approved renderer changed')
rv=json.loads((inputs/'split-boundary-review.json').read_text());assert rv['passed'] and rv['diagnostic_sha256']==sha(inputs/'isolated-page-asr.json') and rv['timeline_sha256']==sha(inputs/'timeline.json')
# Fetch original CC0 source and verify full file before extracting exact sample-clock clip.
mp3=out/'source.mp3';run('curl','--fail','--location','--retry','3','--max-time','900','--user-agent','Athar-Quran-Render/1.0 (CC0 verification)',m['source']['url'],'-o',mp3);assert sha(mp3)==m['source']['sha256']
wav=out/'audio-source.wav';a,b=m['source_samples'];ff('-i',mp3,'-map','0:a:0','-af',f'atrim=start_sample={a}:end_sample={b},asetpts=PTS-STARTPTS','-ac','2','-ar','44100','-c:a','pcm_s16le',wav)
with wave.open(str(wav),'rb') as w:
 assert w.getnframes()==b-a and w.getnchannels()==2 and w.getframerate()==44100;h=hashlib.sha256()
 for chunk in iter(lambda:w.readframes(44100*30),b''):h.update(chunk)
 assert h.hexdigest()==m['source_pcm_sha256'],('decoded PCM differs from audited local source',h.hexdigest())
# Download independently licensed background(s); optional source must match audited SHA.
backgrounds=[dict(b) for b in m['backgrounds']]
if args.cloud_url:
 assert args.cloud_sha=='0bf6a6df1dcaf90d926f141781fab6905d3a44f2863c3605b19a30a4052634b4';backgrounds.append({'url':args.cloud_url,'sha256':args.cloud_sha})
for i,bg in enumerate(backgrounds):
 f=out/f'background-{i}.mp4';run('curl','--fail','--location','--retry','3','--max-time','600',bg['url'],'-o',f);assert sha(f)==bg['sha256'];bg['file']=f
# Fail before expensive encoding if portable fixture metadata is not serializable.
json.dumps(m, ensure_ascii=False)
# Build cards from exact QPC glyph input, never stock proportional splits.
work=out/'part-010-104-112';work.mkdir(exist_ok=True);(work/'data.json').write_bytes((inputs/'data.json').read_bytes());(work/'timeline.json').write_bytes((inputs/'timeline.json').read_bytes());cards=work/'cards'
with open(work/'cards.log','w') as log:subprocess.run([sys.executable,str(repo/'bin/cards.py'),'--data',str(work/'data.json'),'--size','16x9','--out',str(cards),'--font-dir',str(repo/'node_modules/@tlawat/mushaf-fonts-qpc-v4-tajweed/fonts'),'--assets',str(repo/'assets'),'--reciter-label','عاقب عزيز','--work',str(work),'--tajweed'],stdout=log,stderr=subprocess.STDOUT,check=True)
assert not (cards/'splits.json').exists() and 'translation left off' not in (work/'cards.log').read_text()
# Approved repo main compose implementation, explicit page entries and cached grade.
spec=importlib.util.spec_from_file_location('compose',repo/'bin/compose.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c);c.PRESET='veryfast';c.LUT=str(repo/'assets/luts/athar-soft.cube');rr=SimpleNamespace(logo=str(repo/'assets/logo-badge-name.png'),cards=str(cards),crf=22,size='16x9')
plates=[c.bg_plate(str(bg['file']),(1920,1080),30,str(work),f'bg{i}',args.threads)[0] for i,bg in enumerate(backgrounds)]
intervals=[(str(cards/f'card-{i:03}.png'),t['bounds'][i],t['bounds'][i+1]) for i in range(d['ayahCount'])];frames=[round(intervals[0][1]*30)]+[round(e*30) for _,_,e in intervals];assert frames[0]==0 and frames[-1]==7093
cuts=[];i=0
while i<len(intervals):
 j=i+1
 while j<len(intervals) and j-i<3 and intervals[j][2]-intervals[i][1]<=55:j+=1
 cuts.append((i,j));i=j
chunkmeta=[]
def encode(q):
 k,a,b=q;bg=backgrounds[k%len(backgrounds)];wd=work/f'chunk-work-{k:02d}';wd.mkdir(exist_ok=True)
 f=Path(c.build_chunk(rr,(1920,1080),b-a,intervals[a:b],30,str(wd),k,str(bg['file']),args.threads,plates[k%len(plates)],intervals[a][1]));check(f,frames[b]-frames[a]);return f,{'frames':[frames[a],frames[b]],'cards':[a,b],'sha256':sha(f)}
with ThreadPoolExecutor(max_workers=args.jobs) as pool:results=list(pool.map(encode,[(k,a,b) for k,(a,b) in enumerate(cuts)]))
concat=work/'concat.txt';concat.write_text(''.join(f"file '{f.resolve()}'\n" for f,_ in results));vo=out/'video-only.mp4';ff('-f','concat','-safe','0','-i',concat,'-map','0:v','-an','-c:v','copy',vo);check(vo,7093)
body=out/'baqarah-104-112-body.mp4';ff('-i',vo,'-i',wav,'-map','0:v','-map','1:a','-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',body);check(body,7093)
# Actual visual/audio checks, not merely render success.
run(sys.executable,repo/'bin/verify.py','--video',body,'--data',work/'data.json','--timeline',work/'timeline.json','--cards',cards,'--logo',repo/'assets/logo-badge-name.png','--size','16x9','--json',out/'verify.json')
# Portable verifier expects relative part folder; use a copy adjacent to work dir.
verify=out/'verify-rendered-pages.py';verify.write_bytes((p/'verify-rendered-pages.py').read_bytes());run(sys.executable,verify,'--part','010-104-112','--video',body,'--out',out/'check-pages.json')
# Actual timing correlation rows for stock check-timing.
measured=c.audio_onsets(str(wav),[(s,e) for _,s,e in intervals]);rows=[]
for i,((_,s,e),g,on) in enumerate(zip(intervals,t['global_card_map'],measured)):
 rows.append({'order':i+1,'card':f'ayah {i+1}','global_ayah':g['global_ayah'],'page':g['page'],'pages':g['pages'],'card_start':s,'card_end':e,'card_duration':e-s,'audio_onset':on,'offset':None if on is None else s-on})
mt=work/'card-timings.json';mt.write_text(json.dumps({'surah':2,'fps':30,'size':'16x9','cards':rows},indent=2));run(sys.executable,repo/'bin/check-timing.py','--video',body,'--timeline',work/'timeline.json','--data',work/'data.json','--cards',cards,'--card-timings',mt,'--json',out/'check-timing.json')
run(sys.executable,p/'audio-check.py','--source',wav,'--video',body,'--out',out/'audio-integrity.json','--expected-frames','7093')
ct=json.loads((inputs/'caption-timeline.json').read_text());cap=json.loads((inputs/'captions.json').read_text());assert len(cap)==len(ct['bounds'])-1==9
def fmt(t,sep):
 q=round(t*1000);hh,q=divmod(q,3600000);mm,q=divmod(q,60000);ss,z=divmod(q,1000);return f'{hh:02}:{mm:02}:{ss:02}{sep}{z:03}'
stem=out/'athar-surah-002-104-112'
for ext,sep in [('srt',','),('vtt','.')]:
 lines=['WEBVTT\n'] if ext=='vtt' else []
 for i,v in enumerate(cap):
  if ext=='srt':lines.append(str(i+1))
  lines.extend([f'{fmt(ct["bounds"][i],sep)} --> {fmt(ct["bounds"][i+1],sep)}',v['ar'],v['en'],''])
 stem.with_suffix('.'+ext).write_text('\n'.join(lines)+'\n')
review=Path(str(stem)+'-1080p-review.mp4');ff('-i',body,'-i',stem.with_suffix('.srt'),'-map','0:v','-map','0:a','-map','1:0','-c','copy','-c:s','mov_text','-metadata:s:s:0','language=ara','-movflags','+faststart',review);check(review,7093)
checks={name:json.loads((out/(name+'.json')).read_text()) for name in ['verify','check-pages','check-timing','audio-integrity']};assert all(x['passed'] for x in checks.values())
rec={'schema':'athar-ci-segment-proof/1','fixture':m,'timing':t,'caption_timing':ct,'checks':checks,'pre_reviewed_isolated_phrase_diagnostics':json.loads((inputs/'isolated-page-asr.json').read_text()),'chunks':[r for _,r in results],'body_sha256':sha(body),'master_sha256':sha(review),'status':'CI artifact only; local independent verification before acceptance'};(out/'athar-surah-002-104-112-timings.json').write_text(json.dumps(rec,ensure_ascii=False,indent=2)+'\n')
print('CI test artifact ready',review,flush=True)
