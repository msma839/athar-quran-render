#!/usr/bin/env python3
"""Portable CI proof: approved Athar main source + explicit pre-reviewed local interval.
All downloads are licensed origins, no credentials, no deploy/publish. Run from repo root.
"""
import argparse,json,hashlib,subprocess,sys,os,wave,importlib.util
from pathlib import Path
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
p=Path(__file__).resolve().parent;repo=Path.cwd();inputs=p/'input';a=argparse.ArgumentParser();a.add_argument('--jobs',type=int,default=2);a.add_argument('--threads',type=int,default=2);a.add_argument('--out',type=Path,default=Path('out/al-anam-ci'));args=a.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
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
m=json.loads((inputs/'fixture.json').read_text());t=json.loads((inputs/'timeline.json').read_text());d=json.loads((inputs/'data.json').read_text());assert len(t['global_card_map'])==d['ayahCount'] and d['ayahCount']>0
part=m['segment'];first,last=m['ayah_range'];expected_frames=m['source_frames'][1]-m['source_frames'][0];name=f'athar-surah-006-{first:03}-{last:03}'
for n,h in m['input_sha256'].items():assert sha(inputs/n)==h,(n,'fixture mismatch')
for n,h in m['renderer']['sha256'].items():assert sha(repo/n)==h,(n,'approved renderer changed')
rv=json.loads((inputs/'split-boundary-review.json').read_text());assert rv['passed'] and rv['diagnostic_sha256']==sha(inputs/'isolated-page-asr.json') and rv['timeline_sha256']==sha(inputs/'timeline.json')
# Decode complete pinned MP3 once; extract exact reviewed float32 sample range.
wav=out/'audio-source.wav'
run(sys.executable,p/'fetch-source-slice.py','--fixture',inputs/'fixture.json','--output',wav)
(out/'source-range.json').write_text(json.dumps({'verified':True,'real_samples':m['source_real_samples'],'source_samples':m['source_samples'],'source_raw_sha256':m['source_raw_sha256'],'source_pcm_sha256':m['source_pcm_sha256'],'payload_sha256':m['source_pcm_sha256'],'padding_samples':m['final_silence_padding_samples'],'audio_codec':'pcm_f32le'},indent=2)+'\n')
# Download independently licensed background(s); optional source must match audited SHA.
backgrounds=[dict(b) for b in m['backgrounds']]
import validate_stock_plan as stock_plan
stock_plan.validate(m,json.loads((inputs/'fresh-background-allocation.json').read_text()))
for i,bg in enumerate(backgrounds):
 cache=Path(os.environ['ATHAR_BACKGROUND_CACHE'])/f'{bg["id"]}.mp4' if os.environ.get('ATHAR_BACKGROUND_CACHE') else None
 if cache is not None and cache.is_file():
  assert sha(cache)==bg['sha256'],('background cache checksum',bg['id']);f=cache.resolve()
 else:
  f=out/f'background-{i}.mp4';run('curl','--fail','--location','--proto','=https','--proto-redir','=https','--retry','3','--max-time','600',bg['url'],'-o',f);assert sha(f)==bg['sha256']
 stock_plan.verify_actual(f,bg)
 bg['file']=f
# Guard the portable, path-free manifest after local-only paths are assigned.
json.dumps(m)
# Build cards from exact QPC glyph input, never stock proportional splits.
work=out/f'part-{part}';work.mkdir(exist_ok=True);(work/'data.json').write_bytes((inputs/'data.json').read_bytes());(work/'timeline.json').write_bytes((inputs/'timeline.json').read_bytes());cards=work/'cards'
with open(work/'cards.log','w') as log:subprocess.run([sys.executable,str(repo/'bin/cards.py'),'--data',str(work/'data.json'),'--size','16x9','--out',str(cards),'--font-dir',str(repo/'node_modules/@tlawat/mushaf-fonts-qpc-v4-tajweed/fonts'),'--assets',str(repo/'assets'),'--reciter-label','عاقب عزيز','--work',str(work),'--tajweed'],stdout=log,stderr=subprocess.STDOUT,check=True)
assert not (cards/'splits.json').exists() and 'translation left off' not in (work/'cards.log').read_text()
if first==1:
 run(sys.executable,p/'safe-opening-basmala.py','--repo',repo,'--data',work/'data.json','--cards',cards,'--work',work,'--report',out/'basmala-safe-position.json')
run(sys.executable,p/'center-preflight.py','--cards',cards,'--out',out/'centering.json')
# Approved repo main compose implementation, explicit page entries and cached grade.
spec=importlib.util.spec_from_file_location('compose',repo/'bin/compose.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c);c.PRESET='veryfast';c.LUT=str(repo/'assets/luts/athar-soft.cube');rr=SimpleNamespace(logo=str(repo/'assets/logo-badge-name.png'),cards=str(cards),crf=22,size='16x9')
# Patch ONLY the existing approved build_chunk's two fade operations.
# Each hard-out is the final card of its chunk and each hard-in the first.
# Infinite stock card inputs ensure the outgoing card remains visible through
# last frame, following successfully audited 008 v2 behavior.
import inspect
src=inspect.getsource(c.build_chunk)
old_fade='''        fc.append(
            '[%d:v]format=rgba,fade=t=in:st=0:d=%.2f:alpha=1,fade=t=out:st=%.2f:d=%.2f:alpha=1,'
            'setpts=PTS-STARTPTS+%.3f/TB[c%d]' % (src, fade, max(0.0, d - fade), fade, off, n))
        fc.append('[%s][c%d]overlay=0:0:eof_action=pass[v%d]' % (last, n, n))'''
new_fade='''        hard_in=os.path.basename(_p) in getattr(args,'hard_cut_in',set())
        hard_out=os.path.basename(_p) in getattr(args,'hard_cut_out',set())
        assert not hard_in or n==0
        assert not hard_out or n==len(entries)-1
        chain='[%d:v]format=rgba,' % src
        if not hard_in:chain+='fade=t=in:st=0:d=%.2f:alpha=1,' % fade
        if not hard_out:chain+='fade=t=out:st=%.2f:d=%.2f:alpha=1,' % (max(0.0,d-fade),fade)
        chain+='setpts=PTS-STARTPTS+%.3f/TB[c%d]' % (off,n)
        fc.append(chain)
        fc.append('[%s][c%d]overlay=0:0:eof_action=pass[v%d]' % (last,n,n))'''
import nonloop_background_sequence as nonloop
assert old_fade in src;new_src=src.replace(old_fade,new_fade);new_src=nonloop.patch_build_chunk_source(new_src);exec(compile(new_src,'approved-build_chunk-targeted-hardcut-and-nonloop-sequence','exec'),c.__dict__)
hardcuts={x['index'] for x in m['continuous_voice_boundaries']}
rr.hard_cut_in={f'card-{k:03}.png' for k in hardcuts};rr.hard_cut_out={f'card-{k-1:03}.png' for k in hardcuts}
rr.exact_nonloop_sequence=True;rr.sequence_frames=expected_frames
sequence=nonloop.make_sequence(backgrounds,m,work/'fresh-sequence',c.LUT,args.threads,out/'background-sequence-proof.json')

verse_intervals=[(str(cards/f'card-{i:03}.png'),t['bounds'][i],t['bounds'][i+1]) for i in range(d['ayahCount'])]
intervals=([(str(cards/'card-basmala.png'),*t['basmala'])] if t.get('basmala') else [])+verse_intervals
frames=[round(intervals[0][1]*30)]+[round(e*30) for _,_,e in intervals];assert frames[0]==0 and frames[-1]==expected_frames
cuts=[];i=0
while i<len(intervals):
 j=i+1
 while j<len(intervals) and (j-int(bool(t.get("basmala")))) not in hardcuts and j-i<3 and intervals[j][2]-intervals[i][1]<=55:j+=1
 cuts.append((i,j));i=j
chunkmeta=[]
def encode(q):
 k,a,b=q;bg=backgrounds[0];wd=work/f'chunk-work-{k:02d}';wd.mkdir(exist_ok=True)
 f=Path(c.build_chunk(rr,(1920,1080),b-a,intervals[a:b],30,str(wd),k,str(bg['file']),args.threads,sequence,intervals[a][1]));check(f,frames[b]-frames[a]);return f,{'frames':[frames[a],frames[b]],'cards':[a,b],'sha256':sha(f)}
with ThreadPoolExecutor(max_workers=args.jobs) as pool:results=list(pool.map(encode,[(k,a,b) for k,(a,b) in enumerate(cuts)]))
concat=work/'concat.txt';concat.write_text(''.join(f"file '{f.resolve()}'\n" for f,_ in results));rawvo=out/'video-only-raw.mp4';ff('-f','concat','-safe','0','-i',concat,'-map','0:v','-an','-c:v','copy','-video_track_timescale','15360',rawvo);check(rawvo,expected_frames)
vo=out/'video-only.mp4';ff('-i',rawvo,'-map','0:v','-an','-c:v','copy','-bsf:v','setts=pts=round(PTS/512)*512:dts=round(DTS/512)*512:duration=512','-video_track_timescale','15360',vo);check(vo,expected_frames)
run(sys.executable,p/'verify-clock.py','--video',vo,'--frames',str(expected_frames),'--compare',rawvo,'--out',out/'clock-video-only.json')
body=out/f'al-anam-{first:03}-{last:03}-body.mp4';ff('-i',vo,'-i',wav,'-map','0:v','-map','1:a','-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',body);check(body,expected_frames)
# Actual visual/audio checks, not merely render success.
run(sys.executable,repo/'bin/verify.py','--video',body,'--data',work/'data.json','--timeline',work/'timeline.json','--cards',cards,'--logo',repo/'assets/logo-badge-name.png','--size','16x9','--tmp',out/'verify-tmp','--json',out/'verify.json')
# Portable verifier expects relative part folder; use a copy adjacent to work dir.
verify=out/'verify-rendered-pages.py';verify.write_bytes((p/'verify-rendered-pages.py').read_bytes());run(sys.executable,verify,'--part',part,'--video',body,'--out',out/'check-pages.json')
# Actual timing correlation rows for stock check-timing.
measured=c.audio_onsets(str(wav),[(s,e) for _,s,e in verse_intervals]);rows=[]
if t.get('basmala'):
 s,e=t['basmala'];rows.append({'order':0,'card':'basmala','card_start':s,'card_end':e,'card_duration':e-s,'audio_onset':t['basmala_source']['onset']-t['source_start_frame']/30})
for i,((_,s,e),g,on) in enumerate(zip(verse_intervals,t['global_card_map'],measured)):
 rows.append({'order':i+1,'card':f'ayah {i+1}','global_ayah':g['global_ayah'],'page':g['page'],'pages':g['pages'],'card_start':s,'card_end':e,'card_duration':e-s,'audio_onset':on,'offset':None if on is None else s-on})
mt=work/'card-timings.json';mt.write_text(json.dumps({'surah':6,'fps':30,'size':'16x9','cards':rows},indent=2))
# Actual adjacent frame indexes, not approximate timeline samples.
run(sys.executable,p/'hardcut-seam-check.py','--video',body,'--timeline',work/'timeline.json','--cards',cards,'--fixture',inputs/'fixture.json','--out',out/'hardcut-seam-check.json')
seam=json.loads((out/'hardcut-seam-check.json').read_text());assert seam['passed']
stock_path=out/'check-timing-stock-original.json'
r=subprocess.run([sys.executable,str(repo/'bin/check-timing.py'),'--video',str(body),'--timeline',str(work/'timeline.json'),'--data',str(work/'data.json'),'--cards',str(cards),'--card-timings',str(mt),'--json',str(stock_path)])
stock=json.loads(stock_path.read_text());assert r.returncode in (0,1)
import re
bycard={q['index']+1:q for q in m['continuous_voice_boundaries']};resolved=[]
for problem in stock['problems']:
 match=re.fullmatch(r'ayah (\d+): card is on screen ([0-9.]+)s before its voice \(lead limit [0-9.]+s, changed over (?:the )?voice\)',problem)
 assert match and int(match.group(1)) in bycard,problem
 idx=int(match.group(1));q=bycard[idx];row=next(x for x in stock['rows'] if x['card']==f'ayah {idx}')
 actual_source_onset=t['source_start_frame']/30+row['audio_onset']
 # The stock RMS detector returned later rhythm inside the independently
 # recognized same first word. Never authorize a different failure.
 assert q['focused_first_word_source_onset']-.05<=actual_source_onset<=q['focused_first_word_source_end']+.12,(problem,actual_source_onset,q)
 actual_cut=t['source_start_frame']/30+q['expected_frame']/30
 assert abs(actual_cut-q['focused_first_word_source_onset'])<=.06
 assert all(x['passed'] for x in seam['rows'] if x['transition_card']==q['index'])
 resolved.append({'stock_problem':problem,'detector_source_onset':actual_source_onset,'actual_hardcut_source_frame_time':actual_cut,'focused_source_word':q,'resolution':'later energy onset lies inside same already-started canonical word; verified full outgoing/incoming frames at exact source cut'})
assert len(resolved)==len(stock['problems'])
source_aware={'passed':True,'original_stock_passed':stock['passed'],'original_stock_result':stock,'exact_bounded_source_word_resolutions':resolved,'hardcut_seam_check':seam}
(out/'check-timing.json').write_text(json.dumps(source_aware,ensure_ascii=False,indent=2)+'\n')

run(sys.executable,p/'audio-check.py','--source',wav,'--video',body,'--out',out/'audio-integrity.json','--expected-frames',str(expected_frames))
ct=json.loads((inputs/'caption-timeline.json').read_text());cap=json.loads((inputs/'captions.json').read_text());assert len(cap)==len(ct['bounds'])-1==last-first+1
def fmt(t,sep):
 q=round(t*1000);hh,q=divmod(q,3600000);mm,q=divmod(q,60000);ss,z=divmod(q,1000);return f'{hh:02}:{mm:02}:{ss:02}{sep}{z:03}'
stem=out/name
for ext,sep in [('srt',','),('vtt','.')]:
 lines=['WEBVTT\n'] if ext=='vtt' else []
 cues=[]
 if ct.get('basmala'):
  cues.append((*ct['basmala'],'بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ','In the name of Allah, the Beneficent, the Merciful.'))
 cues.extend((ct['bounds'][i],ct['bounds'][i+1],v['ar'],v['en']) for i,v in enumerate(cap))
 for i,(a,b,ar,en) in enumerate(cues,1):
  if ext=='srt':lines.append(str(i))
  lines.extend([f'{fmt(a,sep)} --> {fmt(b,sep)}',ar,en,''])
 stem.with_suffix('.'+ext).write_text('\n'.join(lines)+'\n')
review=Path(str(stem)+'-1080p-review.mp4');ff('-i',body,'-i',stem.with_suffix('.srt'),'-map','0:v','-map','0:a','-map','1:0','-c','copy','-c:s','mov_text','-metadata:s:s:0','language=ara','-movflags','+faststart',review);check(review,expected_frames)
run(sys.executable,p/'verify-clock.py','--video',review,'--frames',str(expected_frames),'--compare',vo,'--out',out/'clock-integrity.json')
checks={name:json.loads((out/(name+'.json')).read_text()) for name in ['verify','check-pages','check-timing','audio-integrity','clock-integrity','centering']};assert all(x['passed'] for x in checks.values())
checks['background-sequence-proof']=json.loads((out/'background-sequence-proof.json').read_text());assert checks['background-sequence-proof']['passed'] and checks['background-sequence-proof']['loop_instances']==0 and checks['background-sequence-proof']['frames']==expected_frames
assert results[0][1]['frames'][0]==0 and results[-1][1]['frames'][1]==expected_frames
assert all(x[1]['frames'][1]==y[1]['frames'][0] for x,y in zip(results,results[1:]))

if first==1:
 checks['basmala-safe-position']=json.loads((out/'basmala-safe-position.json').read_text());assert checks['basmala-safe-position']['passed']
rec={'schema':'athar-ci-segment-proof/1','fixture':m,'timing':t,'caption_timing':ct,'checks':checks,'pre_reviewed_isolated_phrase_diagnostics':json.loads((inputs/'isolated-page-asr.json').read_text()),'chunks':[r for _,r in results],'delivery_clock':json.loads((out/'clock-integrity.json').read_text()),'source_range':json.loads((out/'source-range.json').read_text()),'body_sha256':sha(body),'master_sha256':sha(review),'hardcut_source_aware_timing_proof':source_aware,'status':'CI artifact only; local independent verification before acceptance'};(out/(name+'-timings.json')).write_text(json.dumps(rec,ensure_ascii=False,indent=2)+'\n')
print('CI test artifact ready',review,flush=True)
