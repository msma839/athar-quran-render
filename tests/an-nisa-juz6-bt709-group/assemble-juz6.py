#!/usr/bin/env python3
"""Disk-safe exact source video+PCM stream-copy assemble. Requires approved local chain, no uploads."""
import argparse,hashlib,json,os,re,shutil,subprocess,sys,threading
from pathlib import Path
os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
THREADS=os.environ.get('ATHAR_THREADS','1');assert THREADS in ('1','2')
STAGE=Path(__file__).resolve().parent;ROOT=Path.cwd()
sys.path.insert(0,str(STAGE));import proof_helpers as q
import numpy as np
from PIL import Image
p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--verify',action='store_true');p.add_argument('--input',type=Path,required=True);p.add_argument('--source-pcm',type=Path,required=True);p.add_argument('--title-bg',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
g='juz-6';first,last=148,176
def load(p):return json.loads(Path(p).read_text())
def sha(p):return q.sha(p)
chainpath=STAGE/'contract.json';chain=load(chainpath);m={'recording':chain['source']}
assert chain['surah']==4 and chain['ayah_range']==[148,176] and chain['source_frames']==[143342,166521] and chain['group_frames']==23269
sel=chain['parts'];start,end=chain['source_frames'];frames=chain['group_frames']
assert all(s['independent_audit_passed'] and s['independent_flagged_frames']==0 for s in sel)
assert [i for s in sel for i in range(s['ayah_range'][0],s['ayah_range'][1]+1)]==list(range(first,last+1))
assert all(s['source_frames'][1]==z['source_frames'][0] for s,z in zip(sel,sel[1:]))
src=a.source_pcm; r0,r1=chain['real_source_samples'];pad=chain['final_pad_samples'];source_offset=0
assert pad==1120 and r0==start*1470 and r1+pad==end*1470
assert src.stat().st_size==m['recording']['decoded_bytes'] and sha(src)==m['recording']['decoded_sha256']
for name,h in chain['canonical_sha256'].items():assert sha(STAGE/'sources'/name)==h
for name,h in chain['renderer_sha256'].items():assert sha(ROOT/name)==h
assert sha(a.title_bg)==chain['title_background']['sha256']
refs=[];bounds=[];cardmaps=[];basmala=None;cues=[];records=[]
ar={i['numberInSurah']:i['text'] for i in load(STAGE/'sources/quran-simple.json')['data']['ayahs']};en={i['numberInSurah']:i['text'] for i in load(STAGE/'sources/en.pickthall.json')['data']['ayahs']};ar[1]=' '.join(ar[1].split()[4:])
def original_chunks(lo,hi,tail=0,intro=0):
 if intro:yield bytes(intro*1470*8)
 with src.open('rb') as f:
  f.seek(source_offset+lo*8);remaining=(hi-lo)*8
  while remaining:
   b=f.read(min(remaining,1<<20));assert b;remaining-=len(b);yield b
 if tail:yield bytes(tail*8)
def raw_digest(lo,hi,tail=0,intro=0):
 h=hashlib.sha256()
 for b in original_chunks(lo,hi,tail,intro):h.update(b)
 return h.hexdigest()
for s in sel:
 sid=s['part']; f=a.input/sid/s['review_name']; timing=a.input/sid/s['timing_name']
 assert f.stat().st_size==s['review_bytes'] and sha(f)==s['review_sha256'] and sha(timing)==s['timing_sha256']
 assert sha(a.input/sid/'artifact-manifest.json')==s['manifest_sha256']
 t=load(timing); ns=s['source_frames'][1]-s['source_frames'][0];assert s['independent_clock']['frames']==ns and t['fixture']['source_frames']==s['source_frames']
 real0,real1=t['source_range']['real_samples'];assert [real0,real1]==s['source_real_samples'] and raw_digest(real0,real1,t['source_range']['padding_samples'])==s['source_pcm_sha256']==t['source_range']['source_pcm_sha256']
 vp,config=q.packet_config(f);header=q.body_nal_proof(f);assert len(vp)==ns and header['inband_sps_pps_exact'] and header['first_access_unit_idr']
 h=[x['data_hash'] for x in vp];assert hashlib.sha256('\n'.join(h).encode()).hexdigest()==s['independent_clock']['video_payload_sequence_sha256']
 assert config['extradata_hash']==s['independent_clock']['extradata_hash']
 refs.append((f.resolve(),ns,h));off=(s['source_frames'][0]-start)/30;ct=t['caption_timing'];part_bounds=[off+x for x in ct['bounds']]
 if ct.get('basmala'):basmala=[off+x for x in ct['basmala']]
 if bounds:assert abs(bounds[-1]-part_bounds[0])<1e-5;bounds+=part_bounds[1:]
 else:bounds=part_bounds
 for c in t['timing']['global_card_map']:cardmaps.append({**c,'group_output_frames':[x-start+90 for x in c['source_card_frames']]})
 records.append(dict(part=sid,review_sha256=s['review_sha256'],timing_sha256=s['timing_sha256'],independent_proof_sha256=s['independent_proof_sha256'],source_frames=s['source_frames'],source_pcm_sha256=s['source_pcm_sha256'],video_header=header))
assert len(bounds)==last-first+2 and abs(bounds[-1]-(end-start)/30)<1e-5
if basmala:cues.append((*basmala,'بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ','In the name of Allah, the Beneficent, the Merciful.'))
for i,n in enumerate(range(first,last+1)):cues.append((bounds[i],bounds[i+1],ar[n],en[n]))
def fmt(t,sep):
 n=round((t+3)*1000);h,n=divmod(n,3600000);mi,n=divmod(n,60000);s,ms=divmod(n,1000);return f'{h:02}:{mi:02}:{s:02}{sep}{ms:03}'
print('PREP verified canonical files, approved segment source+packet identities',g,first,last,start,end,frames,pad,flush=True)
if not (a.execute or a.verify):raise SystemExit(0)
out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
stem=out/f'athar-an-nisa-{g}-{first:03}-{last:03}';final=Path(str(stem)+'-1080p.mp4');tmp=Path(str(stem)+'-pending.mp4');timing=Path(str(stem)+'-timings.json');qa=Path(str(stem)+'-qa.json')
title=out/'title';titlevideo=title/'video-only.mp4'
if a.execute:
 assert not final.exists() and not tmp.exists() and not timing.exists() and not qa.exists()
 assert shutil.disk_usage(ROOT).free>sum(f.stat().st_size for f,n,h in refs)+2*1024**3
 assert sha(src)==m['recording']['decoded_sha256'],'source file hash changed'
 title.mkdir(exist_ok=True)
 if not titlevideo.exists():
  label='الجزء السادس • الآيات ١٤٨–١٧٦'
  subprocess.run([sys.executable,str(ROOT/'bin/ident.py'),'--name','سورة النساء','--number','4','--juz',label,'--reciter','القارئ عاقب عزيز','--bg',str(a.title_bg.resolve()),'--size','16x9','--logo',str(ROOT/'assets/logo-badge.png'),'--crf','22','--work',str(title),'--out',str(title/'ident.mp4'),'--still',str(title/'ident.jpg')],check=True,cwd=ROOT)
  # Fresh dune original identifies SMPTE170M matrix; normalize title pixels to BT709, do not merely retag. Body videos remain untouched.
  subprocess.run(['ffmpeg','-nostdin','-v','error','-threads',THREADS,'-y','-i',str(title/'ident.mp4'),'-map','0:v','-an','-vf','scale=in_color_matrix=bt601:out_color_matrix=bt709:in_range=tv:out_range=tv,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709','-frames:v','90','-r','30','-c:v','libx264','-preset','veryfast','-crf','18','-profile:v','high','-level','4.1','-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709:fullrange=off','-video_track_timescale','15360','-movflags','+faststart',str(titlevideo)],check=True)
  subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-ss','1.5','-i',str(titlevideo),'-frames:v','1',str(title/'ident.jpg')],check=True)
 tp,tc=q.packet_config(titlevideo);assert len(tp)==90 and tc['color_range']=='tv' and all(tc[k]=='bt709' for k in ('color_space','color_primaries','color_transfer'))

 for ext,sep in [('srt',','),('vtt','.')]:
  arr=['WEBVTT\n'] if ext=='vtt' else []
  for i,(s,e,ar,en) in enumerate(cues,1):
   if ext=='srt':arr.append(str(i))
   arr.extend([f'{fmt(s,sep)} --> {fmt(e,sep)}',ar,en,''])
  stem.with_suffix('.'+ext).write_text('\n'.join(arr)+'\n')
 lst=out/'concat.txt';lst.write_text("ffconcat version 1.0\nstream\nexact_stream_id 0x1\n"+f"file '{titlevideo}'\nduration 3.000000000\n"+''.join(f"file '{f}'\nduration {n/30:.9f}\n" for f,n,h in refs))
 cmd=['ffmpeg','-nostdin','-v','error','-threads',THREADS,'-f','concat','-safe','0','-auto_convert','0','-i',str(lst),'-f','f32le','-ar','44100','-ac','2','-i','pipe:0','-i',str(stem.with_suffix('.srt')),'-map','0:v','-map','1:a','-map','2:0','-c:v','copy','-bsf:v','setts=pts=round(PTS/512)*512:dts=round(DTS/512)*512:duration=512','-c:a','aac','-b:a','192k','-ar','48000','-c:s','mov_text','-metadata:s:s:0','language=ara','-video_track_timescale','15360','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart',str(tmp)]
 print('Muxing original float32 from source offset; no duplicate video or WAV',flush=True);proc=subprocess.Popen(cmd,stdin=subprocess.PIPE);h=hashlib.sha256()
 for b in original_chunks(r0,r1,pad,90):h.update(b);proc.stdin.write(b)
 proc.stdin.close();assert proc.wait()==0
 tp,tc=q.packet_config(titlevideo);actual,ac=q.packet_config(tmp);ref=[x['data_hash'] for x in tp]+[hh for f,n,hs in refs for hh in hs]
 assert len(tp)==90 and len(actual)==frames and [x['data_hash'] for x in actual]==ref
 pts=sorted(x['pts'] for x in actual);dts=sorted(x['dts'] for x in actual);assert pts==list(range(0,frames*512,512)) and dts==list(range(dts[0],dts[0]+frames*512,512)) and {x['duration'] for x in actual}=={512}
 assert h.hexdigest()==raw_digest(r0,r1,pad,90)
 tmp.rename(final)
 timing.write_text(json.dumps(dict(schema='athar-an-nisa-group/1',surah=4,group=g,ayah_range=[first,last],source=m['recording'],source_frames=[start,end],source_real_samples=[r0,r1],source_f32le_with_title_and_final_pad_sha256=h.hexdigest(),title_frames=90,final_pad_samples=pad,frames=frames,parts=records,caption_timing={'bounds':bounds,'basmala':basmala},global_card_map=cardmaps,background_license_manifest=chain['backgrounds'],title_sha256=sha(titlevideo),artifacts={'master':{'name':final.name,'bytes':final.stat().st_size,'sha256':sha(final)},'srt_sha256':sha(stem.with_suffix('.srt')),'vtt_sha256':sha(stem.with_suffix('.vtt'))},status='assembled-awaiting-independent-review'),ensure_ascii=False,indent=2)+'\n')
 print('MUX VERIFIED payload, frames, exact source float32 SHA',final,final.stat().st_size,flush=True)
if a.verify:
 t=load(timing);assert t['status']=='assembled-awaiting-independent-review' and sha(final)==t['artifacts']['master']['sha256'] and t['parts']==records and t['frames']==frames
 assert all(sha(stem.with_suffix('.'+ext))==t['artifacts'][ext+'_sha256'] for ext in ('srt','vtt'))
 assert sha(titlevideo)==t['title_sha256']
 tp,tc=q.packet_config(titlevideo);pk,fc=q.packet_config(final);h=[x['data_hash'] for x in tp]+[x for f,n,hs in refs for x in hs];assert len(pk)==frames and len(tp)==90 and [x['data_hash'] for x in pk]==h
 assert all(tc.get(k)==fc.get(k) for k in ('extradata_hash','profile','pix_fmt','width','height','color_range','color_space','color_transfer','color_primaries','sample_aspect_ratio'))
 pts=sorted(x['pts'] for x in pk);dts=sorted(x['dts'] for x in pk)
 assert pts==list(range(0,frames*512,512)) and dts==list(range(dts[0],dts[0]+frames*512,512)) and {x['duration'] for x in pk}=={512} and fc['time_base']=='1/15360' and fc['avg_frame_rate']=='30/1'
 # Specific regression gate: exact BT709 frame metadata and YUV/RGB seek equality, including internal keyframe seeks.
 assert fc.get('color_range')=='tv' and all(fc.get(k)=='bt709' for k in ('color_space','color_primaries','color_transfer'))
 def seek_decode(filepath,secs,pix):
  rr=subprocess.run(['ffmpeg','-nostdin','-v','info','-threads','1','-ss',f'{secs:.9f}','-i',str(filepath),'-map','0:v:0','-an','-sn','-dn','-vf','showinfo','-frames:v','3','-pix_fmt',pix,'-f','rawvideo','-'],stdout=subprocess.PIPE,stderr=subprocess.PIPE);assert rr.returncode==0,rr.stderr.decode();colors=re.findall(r'color_range:(\S+) color_space:(\S+) color_primaries:(\S+) color_trc:(\S+)',rr.stderr.decode());assert len(colors)>=3 and all(tuple(x)==('tv','bt709','bt709','bt709') for x in colors[:3]),colors;return rr.stdout,colors[:3]
 seekchecks=[];offset=90
 for file,ns,hs in refs:
  for k in sorted({0,ns//4,ns//2,3*ns//4,ns-3}):
   rr0={'file':file.name,'body_frame_range':[k,k+3],'group_frame_range':[offset+k,offset+k+3],'checks':{}}
   for pix,size in [('yuv420p',1920*1080*3//2),('rgb24',1920*1080*3)]:
    a0,c0=seek_decode(file,k/30,pix);a1,c1=seek_decode(final,(offset+k)/30,pix);assert len(a0)==len(a1)==3*size and a0==a1 and c0==c1,(file,k,pix,'seek equality failed');rr0['checks'][pix]={'sha256':hashlib.sha256(a0).hexdigest(),'color_metadata':c1,'passed':True}
   seekchecks.append(rr0)
  offset+=ns
 print('Targeted BT709 seek equality PASS',len(seekchecks),'windows',flush=True)
 # Independent original-range stream decode; no intermediate 1.8 GB WAV.
 sp=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-threads','1','-f','f32le','-ar','44100','-ac','2','-i','pipe:0','-ac','1','-ar','16000','-f','s16le','-'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE);vp=q.dec_audio(final);status={}
 def feed():
  try:
   h=hashlib.sha256()
   for b in original_chunks(r0,r1,pad,90):h.update(b);sp.stdin.write(b)
   sp.stdin.close();status['sha256']=h.hexdigest()
  except Exception as e:status['error']=str(e)
 thread=threading.Thread(target=feed,daemon=True);thread.start()
 na=nb=0;xx=yy=xy=0.;windows=[];bestlag=None;title_rms=None
 while True:
  x=np.frombuffer(sp.stdout.read(320000),np.int16).astype('float64')/32768;y=np.frombuffer(vp.stdout.read(320000),np.int16).astype('float64')/32768
  if not len(x) and not len(y):break
  start_s=na/16000;na+=len(x);nb+=len(y);n=min(len(x),len(y))
  if not n:continue
  x=x[:n];y=y[:n]
  if start_s==0:
   title_rms=float(np.sqrt(np.mean(y[:48000]**2)));lags=[]
   for l in range(-320,321,4):
    i=x[48000:n-max(l,0):4];j=y[48000+l:n+min(l,0):4]
    if len(i)==len(j) and len(i):lags.append((q.cos(i,j),l))
   bestcorr,bestlag=max(lags)
  xx+=np.dot(x,x);yy+=np.dot(y,y);xy+=np.dot(x,y)
  if np.sqrt(np.mean(x*x))>.003:windows.append(q.cos(x,y))
 thread.join()
 for pr in (sp,vp):
  err=pr.stderr.read().decode();assert pr.wait()==0,err
 assert status.get('sha256')==t['source_f32le_with_title_and_final_pad_sha256'] and not status.get('error')
 corr=float(xy/max(1e-15,np.sqrt(xx*yy)));minimum=min(windows)
 assert abs(na-nb)<=1024 and abs(bestlag)<=320 and corr>=.97 and minimum>=.96 and title_rms<.005
 # exact subtitles and embedded track, all cues from canonical text + source frame boundaries
 for ext,sep in [('srt',','),('vtt','.')]:
  arr=['WEBVTT\n'] if ext=='vtt' else []
  for i,(s,e,ar,en) in enumerate(cues,1):
   if ext=='srt':arr.append(str(i))
   arr.extend([f'{fmt(s,sep)} --> {fmt(e,sep)}',ar,en,''])
  assert stem.with_suffix('.'+ext).read_text()=='\n'.join(arr)+'\n'
 # Each opening frame decoded, compare steady card pixels to actual title still.
 refimg=np.array(Image.open(title/'ident.jpg').convert('RGB').resize((480,270)),dtype=np.float32)
 mask=(refimg[:,:,0]>145)&(refimg[:,:,1]>130)&(refimg[:,:,2]>75);mask[:50]=False;mask[220:]=False;mask[:,:120]=False;mask[:,360:]=False
 dec=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(titlevideo),'-vf','scale=480:270','-f','rawvideo','-pix_fmt','rgb24','-']);assert len(dec)==90*480*270*3
 v=np.frombuffer(dec,np.uint8).reshape(90,270,480,3).astype(np.float32);z=refimg[mask].flatten();metrics=[]
 for i,frame in enumerate(v):
  x=frame[mask].flatten();metrics.append([i,q.cos(x,z),float(x.mean())])
 assert min(z[1] for z in metrics[8:82])>.90 and min(z[2] for z in metrics[8:82])>100
 print('Independent packet/PCM/captions/title PASS',corr,minimum,len(windows),'starting strict decode',flush=True)
 pr=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-xerror','-threads',THREADS,'-i',str(final),'-map','0:v:0','-an','-sn','-threads',THREADS,'-f','null','-','-progress','pipe:1','-nostats'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 last={};reported=-10000
 for line in pr.stdout:
  if '=' in line:
   k,v=line.rstrip().split('=',1);last[k]=v
   if k=='progress' and (v=='end' or int(last.get('frame','0'))-reported>=10000):reported=int(last['frame']);print('Decode',reported,'/',frames,last.get('out_time'),flush=True)
 err=pr.stderr.read();assert pr.wait()==0 and not err and int(last['frame'])==frames,err
 t['status']='assembled-remote-qa-awaiting-independent-review';t['qa_summary']={'decoded_frames':frames,'packet_identity':True,'source_float32_exact':True,'aac_overall_corr':corr,'min_active_10s_corr':minimum,'title_frames':90,'cues':len(cues),'decode_errors':0};timing.write_text(json.dumps(t,ensure_ascii=False,indent=2)+'\n')
 proof=dict(passed=True,surah=4,group=g,ayah_range=t['ayah_range'],master_sha256=sha(final),master_bytes=final.stat().st_size,timing_sha256=sha(timing),srt_sha256=t['artifacts']['srt_sha256'],vtt_sha256=t['artifacts']['vtt_sha256'],frames=frames,decoded_frames=int(last['frame']),source_frames=t['source_frames'],packet_identity_sha256=hashlib.sha256(''.join(h).encode()).hexdigest(),source_f32le_with_title_and_pad_sha256=status['sha256'],source_real_samples=t['source_real_samples'],final_pad_samples=pad,aac={'lag_s':bestlag/16000,'overall_corr':corr,'min_active_10s_corr':minimum,'active_10s_windows':len(windows),'decoded_source_samples_16k':na,'decoded_master_samples_16k':nb,'title_rms':title_rms},title={'frames':90,'min_steady_corr':min(z[1] for z in metrics[8:82]),'min_steady_brightness':min(z[2] for z in metrics[8:82]),'sha256':sha(titlevideo)},caption_cues=len(cues),proof_chain_sha256=sha(chainpath),bt709_seek_checks=seekchecks,proof_scope='Remote automated exact packet/PCM/decoded frame, BT709 seek regression, caption and title check; group awaits independent final review.')
 qa.write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n');print(json.dumps(proof,ensure_ascii=False,indent=2),flush=True)
