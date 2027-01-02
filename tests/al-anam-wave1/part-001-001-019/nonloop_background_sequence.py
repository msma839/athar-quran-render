#!/usr/bin/env python3
"""Exact one-pass fresh stock sequence, no modulo/loop and no Quran retiming.
All source IDs/bytes fixed in reviewed fixture; native footage trimmed once
from beginning. Speed is 1.0 only in this implementation, fail if insufficient.
"""
import hashlib,json,subprocess,math
from pathlib import Path
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def run(*a):subprocess.run(list(map(str,a)),check=True)
def probe(p):
 return json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,width,height,pix_fmt,nb_frames,r_frame_rate,time_base','-of','json',str(p)]))['streams'][0]
def check(p,n):
 q=probe(p);assert q['codec_name']=='h264' and q['width']==1920 and q['height']==1080 and q['pix_fmt']=='yuv420p' and q['r_frame_rate']=='30/1' and int(q['nb_frames'])==n,q
def packet_hashes(p):
 d=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_packets','-show_data_hash','sha256','-show_entries','packet=data_hash','-of','json',str(p)]))
 return [x['data_hash'] for x in d['packets']]
def frame_hashes(p):
 d=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(p),'-map','0:v:0','-f','framemd5','-'],text=True)
 return [line.split(',')[-1].strip() for line in d.splitlines() if line and not line.startswith('#')]
def make_sequence(backgrounds, fixture, work, lut, threads, report):
 work=Path(work);work.mkdir(exist_ok=False);plan=fixture['background_sequence'];total=fixture['source_frames'][1]-fixture['source_frames'][0]
 assert plan['policy']=='native-fresh-stock-one-pass-no-loop' and plan['output_frames']==total and plan['fps']==30
 assets={x['id']:x for x in backgrounds};rows=plan['clips'];ids=[x['id'] for x in rows]
 assert len(ids)==len(set(ids)) and set(ids)==set(assets) and len(ids)>0
 outputs=[];expected_decoded=[];receipts=[];cursor=0
 for i,row in enumerate(rows):
  bg=assets[row['id']];n=row['frames'];assert isinstance(n,int) and n>0 and row['source_first_frame']==0 and row['speed']==1.0
  assert row['output_frames']==[cursor,cursor+n] and n<=math.floor(bg['duration']*30)-2
  src=Path(bg['file']);assert sha(src)==bg['sha256'] and src.stat().st_size==bg['bytes'] and bg['audio_streams']==0
  out=work/f'fresh-{i:03}.mp4'
  vf='scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1,fps=30,eq=contrast=1.03:saturation=1.02'
  if lut:vf+=f',lut3d=file={lut}'
  vf+=',format=yuv420p'
  run('ffmpeg','-v','error','-nostdin','-n','-i',src,'-map','0:v:0','-an','-sn','-dn','-vf',vf,'-frames:v',n,'-r','30','-c:v','libx264','-preset','veryfast','-crf','14','-pix_fmt','yuv420p','-video_track_timescale','15360','-threads',threads,out)
  check(out,n);pk=packet_hashes(out);fh=frame_hashes(out);assert len(pk)==len(fh)==n;expected_decoded.extend(fh)
  receipts.append({'id':row['id'],'source_sha256':bg['sha256'],'native_duration_seconds':bg['duration'],'source_first_frame':0,'used_frames':n,'output_frames':[cursor,cursor+n],'speed':1.0,'normalized_clip_sha256':sha(out),'payload_sequence_sha256':hashlib.sha256('\n'.join(pk).encode()).hexdigest(),'decoded_frame_sequence_sha256':hashlib.sha256('\n'.join(fh).encode()).hexdigest()})
  outputs.append(out);cursor+=n
 assert cursor==total
 lst=work/'concat.txt';lst.write_text(''.join(f"file '{x.resolve()}'\n" for x in outputs))
 raw=work/'one-pass-raw.mp4';joined=work/'one-pass-background.mp4'
 run('ffmpeg','-v','error','-nostdin','-n','-f','concat','-safe','0','-i',lst,'-map','0:v:0','-an','-c:v','copy','-video_track_timescale','15360',raw)
 # MP4 concat may normalize SPS/PPS packet bytes; compare *decoded pixels*
 # against exact ordered individual normalized clip frames instead.
 check(raw,total);rawpk=packet_hashes(raw);assert len(rawpk)==total and frame_hashes(raw)==expected_decoded
 run('ffmpeg','-v','error','-nostdin','-n','-i',raw,'-map','0:v:0','-an','-c:v','copy','-bsf:v','setts=pts=round(PTS/512)*512:dts=round(DTS/512)*512:duration=512','-video_track_timescale','15360',joined)
 check(joined,total);assert packet_hashes(joined)==rawpk and frame_hashes(joined)==expected_decoded
 report.write_text(json.dumps({'passed':True,'policy':plan['policy'],'frames':total,'fps':30,'unique_assets':ids,'used_source_clip_instances':len(ids),'loop_instances':0,'repeated_source_duration_seconds':0.0,'source_footage_speed':1.0,'note':'Native frame-rate conversion can naturally repeat a cadence frame, but no source asset is replayed or looped. Exact decoded ordered stock frame chain and pre/post final remux packet payload checked; Quran timing unchanged. Every render chunk must trim the single sequence at exact output-frame indices, no looping.','sequence_sha256':sha(joined),'payload_sequence_sha256':hashlib.sha256('\n'.join(rawpk).encode()).hexdigest(),'decoded_frame_sequence_sha256':hashlib.sha256('\n'.join(expected_decoded).encode()).hexdigest(),'clips':receipts},indent=2)+'\n')
 # Normalized intermediates are reconstructible; remove them only after exact
 # final sequence packet validation to keep runner disk bounded.
 for x in [*outputs,raw]:x.unlink()
 return joined
def patch_build_chunk_source(src):
 a="    if plate is not None and not is_image(bg):\n        plate_seek = start % max(0.1, probe_duration(plate))"
 b="    if plate is not None and not is_image(bg) and not getattr(args,'exact_nonloop_sequence',False):\n        plate_seek = start % max(0.1, probe_duration(plate))"
 assert src.count(a)==1;src=src.replace(a,b)
 a="    last = 'bg'";b="""    if getattr(args,'exact_nonloop_sequence',False):
        assert plate is not None and plate_seek is None and not is_image(bg)
        first_frame=int(round(start*fps));end_frame=int(round(end*fps))
        assert 0<=first_frame<end_frame<=args.sequence_frames
        fc[0]='[0:v]trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS,setsar=1[bg0]' % (first_frame,end_frame)
    last = 'bg'"""
 assert src.count(a)==1;return src.replace(a,b)
