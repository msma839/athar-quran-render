#!/usr/bin/env python3
"""Independently assert exact serialized MP4 packet PTS clock and no payload alteration."""
import argparse,json,subprocess,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--video',type=Path,required=True);p.add_argument('--frames',type=int,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--compare',type=Path);a=p.parse_args()
def probe(f):
 return json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_packets','-show_streams','-show_data_hash','sha256','-show_entries','packet=pts,dts,duration,data_hash:stream=codec_name,width,height,pix_fmt,time_base,r_frame_rate,avg_frame_rate,extradata_hash','-of','json',str(f)]))
x=probe(a.video);p=x['packets'];s=x['streams'][0]
assert len(p)==a.frames and s['codec_name']=='h264' and (s['width'],s['height'])==(1920,1080) and s['pix_fmt']=='yuv420p'
assert s['time_base']=='1/15360' and s['r_frame_rate']==s['avg_frame_rate']=='30/1'
assert sorted(z['pts'] for z in p)==list(range(0,a.frames*512,512))
assert all(int(z['duration'])==512 for z in p)
d=[z['dts'] for z in p];assert all(y-x==512 for x,y in zip(d,d[1:]))
if a.compare:
 y=probe(a.compare);assert [z['data_hash'] for z in y['packets']]==[z['data_hash'] for z in p]
 assert y['streams'][0].get('extradata_hash')==s.get('extradata_hash')
out={'passed':True,'frames':a.frames,'time_base':s['time_base'],'frame_duration_ticks':512,'pts_first':0,'pts_last':(a.frames-1)*512,'dts_first':d[0],'dts_last':d[-1],'payload_sha_equal_to_pre_remux':bool(a.compare),'sha256':hashlib.file_digest(open(a.video,'rb'),'sha256').hexdigest()}
a.out.write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out),flush=True)
