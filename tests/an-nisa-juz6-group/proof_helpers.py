#!/usr/bin/env python3
"""Independent assembled group packet/header/source-audio proof. Read existing master only."""
import argparse,collections,hashlib,json,math,os,subprocess,time,wave
from pathlib import Path
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
import numpy as np
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[1];BASE=ROOT/'work/baqarah-segments'
def load(p):return json.loads(p.read_text())
def sha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ffprobe(path,opts):return json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',*opts,'-of','json',str(path)]))
def packet_config(path):
 j=ffprobe(path,['-show_packets','-show_streams','-show_data_hash','sha256','-show_entries','packet=pts,dts,duration,data_hash:stream=extradata_hash,profile,pix_fmt,width,height,color_range,color_space,color_transfer,color_primaries,sample_aspect_ratio,time_base,avg_frame_rate,r_frame_rate'])
 c={k:v for k,v in j['streams'][0].items() if k not in ('disposition','tags')}
 return j['packets'],c
def byteshex(s):return bytes.fromhex(''.join(x.split(':')[1].split('  ')[0].replace(' ','') for x in s.strip().splitlines()))
def body_nal_proof(path):
 s=ffprobe(path,['-show_streams','-show_data','-show_entries','stream=extradata'])['streams'][0]
 e=byteshex(s['extradata']); n=byteshex(ffprobe(path,['-read_intervals','%+#1','-show_packets','-show_data','-show_entries','packet=data'])['packets'][0]['data'])
 i=6;expected=[]
 for _ in range(e[5]&31):z=int.from_bytes(e[i:i+2],'big');i+=2;expected.append(e[i:i+z]);i+=z
 cnt=e[i];i+=1
 for _ in range(cnt):z=int.from_bytes(e[i:i+2],'big');i+=2;expected.append(e[i:i+z]);i+=z
 z=(e[4]&3)+1;i=0;actual=[]
 while i<len(n):
  l=int.from_bytes(n[i:i+z],'big');i+=z
  if l<=0 or i+l>len(n):raise ValueError('invalid NAL size')
  actual.append(n[i:i+l]);i+=l
 return dict(expected_parameter_sets_sha256=[hashlib.sha256(x).hexdigest() for x in expected],first_access_unit_nal_types=[x[0]&31 for x in actual],inband_sps_pps_exact=all(x in actual for x in expected),first_access_unit_idr=any(x[0]&31==5 for x in actual))
def source_wav_check(wav,start,end, intro,pad):
 source=BASE/'source-stereo-44100.pcm'
 with wave.open(str(wav),'rb') as w,source.open('rb') as f:
  assert (w.getnchannels(),w.getsampwidth(),w.getframerate())==(2,2,44100)
  n=intro*1470;z=w.readframes(n);assert len(z)==n*4 and not any(z)
  f.seek(start*4);remain=end-start;h1=hashlib.sha256();h2=hashlib.sha256()
  while remain:
   n=min(remain,44100*30);a=f.read(n*4);b=w.readframes(n);assert len(a)==len(b)==n*4;h1.update(a);h2.update(b);remain-=n
  z=w.readframes(pad);assert len(z)==pad*4 and not any(z)
  assert not w.readframes(1)
  return dict(source_slice_sha256=h1.hexdigest(),wav_body_sha256=h2.hexdigest(),exact_original_source_pcm=h1.hexdigest()==h2.hexdigest(),silent_intro_samples_44100=intro*1470,silent_final_pad_samples_44100=pad,wav_total_frames=w.getnframes())
def dec_audio(p):
 return subprocess.Popen(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(p),'-map','0:a:0','-ac','1','-ar','16000','-f','s16le','-'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
def cos(x,y):
 return float(np.dot(x,y)/max(1e-15,np.linalg.norm(x)*np.linalg.norm(y)))
def audio_compare(wav,video):
 a,b=dec_audio(wav),dec_audio(video)
 windows=[];sx=sy=dot=0.;na=nb=0;title_rms=None;first_lag=None;first_corr=None
 while True:
  x=np.frombuffer(a.stdout.read(160000*2),dtype=np.int16).astype('float64')/32768
  y=np.frombuffer(b.stdout.read(160000*2),dtype=np.int16).astype('float64')/32768
  if not len(x) and not len(y):break
  n=min(len(x),len(y));start=na/16000;na+=len(x);nb+=len(y)
  if not n:continue
  x=x[:n];y=y[:n];rms=float(np.sqrt(np.mean(x*x)))
  if start==0:
   title_rms=float(np.sqrt(np.mean(y[:48000]**2)))
   # first active 7 seconds after ident; selected exact zero-lag stream check
   l=[]
   for lag in range(-320,321,4):
    i=x[48000: n-max(lag,0):4]
    k=y[48000+lag:n+min(lag,0):4]
    if len(i)==len(k) and len(i):l.append((cos(i,k),lag))
   if l:first_corr,off=max(l);first_lag=off/16000
  sx+=np.dot(x,x);sy+=np.dot(y,y);dot+=np.dot(x,y)
  if rms>.003:windows.append(dict(start_s=start,end_s=start+n/16000,zero_lag_correlation=cos(x,y),source_rms=rms))
 for p in (a,b):
  err=p.stderr.read().decode();assert p.wait()==0,err
 overall=float(dot/max(1e-15,np.sqrt(sx*sy)));mn=min(r['zero_lag_correlation'] for r in windows)
 return dict(decoded_source_samples_16k=na,decoded_master_samples_16k=nb,duration_difference_s=(nb-na)/16000,first_active_best_lag_s=first_lag,first_active_best_corr=first_corr,zero_lag_overall_corr=overall,min_active_10s_corr=mn,active_10s_windows=len(windows),title_first_3s_rms=title_rms,windows=windows,passed=abs(nb-na)<=1024 and first_lag is not None and abs(first_lag)<=.02 and overall>=.97 and mn>=.96 and title_rms<.005)
