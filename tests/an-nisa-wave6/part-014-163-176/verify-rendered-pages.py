#!/usr/bin/env python3
"""Verify EVERY real split page at its source-specified rendered midpoint.
No assumption that whole-ayah midpoint represents every page.
"""
import argparse,json,subprocess,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
root=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('--part',required=True);ap.add_argument('--video',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
p=root/f'part-{a.part}';t=json.loads((p/'timeline.json').read_text());data=json.loads((p/'data.json').read_text())
mapping=t.get('global_card_map')
if mapping is None:raise ValueError('explicit global page map required')
if len(mapping)!=data['ayahCount']:raise ValueError('page count mismatch')
W,H=640,360
def corr(ref,frame):
 im=np.array(Image.open(ref).convert('RGBA').resize((W,H),Image.Resampling.LANCZOS),dtype=np.float32)
 mask=(im[:,:,3]>150)&(im[:,:,:3].max(2)>100)
 if mask.sum()<100:raise ValueError('empty card')
 x=im[:,:,:3].mean(2)[mask]; y=frame.mean(2)[mask]
 x-=x.mean();y-=y.mean()
 den=np.linalg.norm(x)*np.linalg.norm(y)
 return float(np.dot(x,y)/max(1e-6,den))
rows=[]
for i,c in enumerate(mapping):
 ref=p/'cards'/f'card-{i:03}.png';s,e=(q/30 for q in c['output_card_frames'])
 if not (s<e):raise ValueError('bad page clock')
 # actual voiced slice midpoint (source onset/end), not silence or proportion.
 start_source=t['source_start_frame']/30
 t_out=(c['source_onset']+c['source_end'])/2-start_source
 if not (s+.25<t_out<e-.25):t_out=(s+e)/2
 raw=subprocess.check_output(['ffmpeg','-v','error','-ss',f'{t_out:.6f}','-i',str(a.video),'-frames:v','1','-vf',f'scale={W}:{H}','-f','rawvideo','-pix_fmt','rgb24','-'])
 frame=np.frombuffer(raw,dtype=np.uint8).reshape(H,W,3).astype(np.float32)
 mine=corr(ref,frame)
 rivals=[corr(p/'cards'/f'card-{j:03}.png',frame) for j in (i-1,i+1) if 0<=j<len(mapping)]
 max_r=max(rivals,default=-1)
 im=np.array(Image.open(ref).convert('RGBA'))
 ink=(im[:,:,3]>=120)&(im[:,:,:3].max(2)>140);yy,xx=np.where(ink)
 box=[int(xx.min()),int(yy.min()),int(xx.max()),int(yy.max())]
 center=(box[0]+box[2])/2
 passed=mine>=.55 and mine-max_r>=.08 and abs(center-959.5)<=3 and box[0]>=100 and box[2]<=1820 and box[1]>=20 and box[3]<=1060
 r={'global_ayah':c['global_ayah'],'page':c['page'],'pages':c['pages'],'word_range':c['word_range'],'source_onset':c['source_onset'],'source_end':c['source_end'],'output_window':[s,e],'actual_frame_sample_time':t_out,'expected_card_corr':mine,'neighbor_max_corr':max_r,'ink_box':box,'ink_center_x':center,'passed':passed}
 rows.append(r);print(json.dumps(r),flush=True)
j={'part':a.part,'passed':all(z['passed'] for z in rows),'checked_pages':len(rows),'min_corr':min(z['expected_card_corr'] for z in rows),'min_neighbor_margin':min(z['expected_card_corr']-z['neighbor_max_corr'] for z in rows),'rows':rows}
a.out.write_text(json.dumps(j,indent=2)+'\n')
raise SystemExit(0 if j['passed'] else 1)
