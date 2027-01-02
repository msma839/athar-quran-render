#!/usr/bin/env python3
"""Guard actual text ink center; reversible tiny positional correction only."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
p=argparse.ArgumentParser();p.add_argument('--cards',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
rows=[]
for f in sorted(a.cards.glob('card-*.png')):
 pix=np.array(Image.open(f).convert('RGBA'));assert pix.shape==(1080,1920,4)
 def box(im):
  y,x=np.where((im[:,:,3]>=120)&(im[:,:,:3].max(2)>140));assert len(x)>100
  return list(map(int,[x.min(),y.min(),x.max(),y.max()]))
 b=box(pix);dx=round(959.5-(b[0]+b[2])/2);before=hashlib.sha256(pix.tobytes()).hexdigest()
 if abs((b[0]+b[2])/2-959.5)>3:
  # One reviewed exact Al-An'am 6:19 page3 card only. Wider shift is not
  # generally enabled. Its complete raster and alpha-box must match; both
  # 22px edge bands are fully empty, and reversible roll preserves every pixel.
  if f.name=='card-023.png' and before=='b52aef2d02891645adeaf3aa182a86af4145947cc1c493e88c152343f3d0bbc8':
   assert b==[257,35,1617,1048] and dx==22
   yy,xx=np.where(pix[:,:,3]>0);assert [int(xx.min()),int(yy.min()),int(xx.max()),int(yy.max())]==[47,0,1873,1079]
   assert np.max(pix[:,:22,:])==0 and np.max(pix[:,-22:,:])==0
  else:assert 0<abs(dx)<=16
  edge=pix[:,:abs(dx)] if dx<0 else pix[:,-abs(dx):]
  assert edge[:,:,:3].max()<=5 and edge[:,:,3].max()<=20,(f.name,'nontrivial wrapped edge')
  shifted=np.roll(pix,dx,axis=1)
  assert np.array_equal(np.roll(shifted,-dx,axis=1),pix)
  assert box(shifted)==[b[0]+dx,b[1],b[2]+dx,b[3]]
  # Preserve the original reference; no glyph pixels discarded.
  Image.fromarray(pix).save(a.cards/f'original-{f.name}')
  Image.fromarray(shifted).save(f);pix=shifted
 else:dx=0
 z=box(pix);assert abs((z[0]+z[2])/2-959.5)<=3 and z[0]>=100 and z[2]<=1820 and z[1]>=20 and z[3]<=1060,(f.name,z)
 rows.append({'card':f.name,'dx':dx,'before_bbox':b,'after_bbox':z,'before_rgba_sha256':before,'after_rgba_sha256':hashlib.sha256(pix.tobytes()).hexdigest()})
a.out.write_text(json.dumps({'passed':True,'rows':rows},indent=2)+'\n')
