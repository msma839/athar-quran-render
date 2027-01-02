#!/usr/bin/env python3
import argparse, subprocess, json
import numpy as np
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--video',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--expected-frames',type=int,required=True);a=p.parse_args()
def dec(p):
 b=subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-map','0:a:0','-ac','1','-ar','16000','-f','s16le','-'])
 return np.frombuffer(b,dtype=np.int16).astype(float)/32768
x=dec(a.source); y=dec(a.video)
# 16k decoded clock; detect encoder timing offset independently using correlation of first spoken 10 seconds.
n=min(len(x),len(y),160000); corr=[]
for lag in range(-400,401,4):
 if lag>=0: i=x[:n-lag:4]; j=y[lag:n:4]
 else: i=x[-lag:n:4]; j=y[:n+lag:4]
 c=float(np.dot(i,j)/max(1e-15,np.linalg.norm(i)*np.linalg.norm(j)))
 corr.append((c,lag))
c,lag=max(corr)
left=x[:len(x)-lag] if lag>=0 else x[-lag:]
right=y[lag:] if lag>=0 else y
n=min(len(left),len(right));left=left[:n];right=right[:n]
def cos(x,y):return float(np.dot(x,y)/max(1e-15,np.linalg.norm(x)*np.linalg.norm(y)))
# Every 10s active section, plus last voiced interval. Silence alone isn't signal evidence.
windows=[]
for s in range(0,n,160000):
 xx=left[s:s+160000]; yy=right[s:s+160000]
 if len(xx) and np.sqrt(np.mean(xx*xx))>.003: windows.append({'start':s/16000,'end':(s+len(xx))/16000,'correlation':cos(xx,yy)})
info=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,r_frame_rate,pix_fmt,nb_read_frames,duration','-of','json',str(a.video)]))['streams'][0]
result={'video':str(a.video),'source':str(a.source),'source_samples_16k':len(x),'video_samples_16k':len(y),'duration_difference_s':(len(y)-len(x))/16000,'best_first_correlation':c,'lag_s':lag/16000,'overall_correlation':cos(left,right),'windows':windows,'video_stream':info,'expected_frames':a.expected_frames}
result['passed']=abs(lag)<=320 and abs(len(y)-len(x))<=1024 and result['overall_correlation']>=.97 and min(w['correlation'] for w in windows)>=.96 and int(info['nb_read_frames'])==a.expected_frames and (info['width'],info['height'])==(1920,1080) and info['r_frame_rate']=='30/1'
a.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
raise SystemExit(0 if result['passed'] else 1)
