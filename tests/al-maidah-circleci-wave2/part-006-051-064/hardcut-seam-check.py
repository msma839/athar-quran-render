"""Actual decoded frame-index seam proof; all sixteen neighboring frames per hard cut.
No timestamp seek ambiguity (select global decoded frame index)."""
import argparse,json,subprocess,hashlib
from pathlib import Path
from PIL import Image
import numpy as np
ap=argparse.ArgumentParser();ap.add_argument('--video',type=Path,required=True);ap.add_argument('--timeline',type=Path,required=True);ap.add_argument('--cards',type=Path,required=True);ap.add_argument('--fixture',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
t=json.loads(a.timeline.read_text());m=json.loads(a.fixture.read_text());cuts=[x['index'] for x in m['continuous_voice_boundaries']];W,H=640,360
refs=[]
for k in range(len(t['global_card_map'])):
 im=np.array(Image.open(a.cards/f'card-{k:03}.png').convert('RGBA').resize((W,H),Image.Resampling.LANCZOS),dtype=np.float32)
 mask=(im[:,:,3]>150)&(im[:,:,:3].max(2)>100);x=im[:,:,:3].mean(2)[mask];x-=x.mean();refs.append((mask,x,np.linalg.norm(x)))
expect={}
for i in cuts:
 n=t['global_card_map'][i]['output_card_frames'][0]
 for frame in range(n-8,n+8):
  k=i-1 if frame<n else i
  assert frame not in expect;expect[frame]=(k,i if k==i-1 else i-1,i)
 for k in (i-1,i):
  s,e=t['global_card_map'][k]['output_card_frames'];expect[(s+e)//2]=(k,None,None)
nums=sorted(expect);expr='+'.join(f'eq(n,{i})' for i in nums)
raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(a.video),'-map','0:v:0','-vf',f"select='{expr}',scale={W}:{H}",'-vsync','0','-f','rawvideo','-pix_fmt','rgb24','-'])
arr=np.frombuffer(raw,dtype=np.uint8).reshape(len(nums),H,W,3).astype(np.float32);frames=dict(zip(nums,arr))
def metric(f,i):
 mask,x,norm=refs[i];y=f.mean(2)[mask];std=float(y.std());y-=y.mean();return float(np.dot(x,y)/max(1e-6,np.linalg.norm(y)*norm)),std
contrast={}
for i in nums:
 k,other,cut=expect[i]
 if other is None:contrast[k]=metric(frames[i],k)[1]
rows=[]
for i in nums:
 k,other,cut=expect[i]
 if other is None:continue
 cs,ct=metric(frames[i],k);rs,_=metric(frames[i],other);ratio=ct/max(1e-6,contrast[k])
 rows.append({'frame':i,'source_sec':(i+t['source_start_frame'])/30,'expected_page_index':k,'transition_card':cut,'correlation':cs,'neighbor_corr':rs,'contrast_ratio':ratio,'passed':cs>.55 and cs-rs>.08 and ratio>=.65})
j={'passed':all(x['passed'] for x in rows) and len(rows)==16*len(cuts),'video_sha256':hashlib.file_digest(open(a.video,'rb'),'sha256').hexdigest(),'continuous_voice_boundaries':m['continuous_voice_boundaries'],'rows':rows};a.out.write_text(json.dumps(j,indent=2)+'\n');print('hardcut seam actual frames:',len(rows),'pass:',j['passed'],flush=True)
raise SystemExit(0 if j['passed'] else 1)
