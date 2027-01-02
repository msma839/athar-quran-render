#!/usr/bin/env python3
"""Fixture-specific Al-Maidah opening correction; preserve authentic source glyph and unmodified ink."""
import argparse,json,hashlib,importlib.util,sys,shutil
from pathlib import Path
import numpy as np
from PIL import Image
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--data',type=Path,required=True);p.add_argument('--cards',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--report',type=Path,required=True);a=p.parse_args()
r=a.repo.resolve();data=json.loads(a.data.read_text());assert data['surah']==5 and data['ayahCount']==13 and data['basmala']['text']=='\uFCAA\uFCAB\uFCAE\uFCB4'
assert hashlib.sha256((r/'bin/cards.py').read_bytes()).hexdigest()=='111e34a6dacbbe9765d0c52d05714508d36f65bbe3f9c6915a2301a314bd3b5e'
card=a.cards/'card-basmala.png';before=a.cards/'historical-aligned-basmala.png';native=a.cards/'native-standalone-basmala.png'
assert card.is_file() and not before.exists() and not native.exists()
shutil.copy2(card,before)
def read(f):return np.array(Image.open(f).convert('RGBA'))
def box(z,ink):
 if ink:m=(z[:,:,3]>=120)&(z[:,:,:3].max(axis=2)>140)
 else:m=z[:,:,3]>0
 yy,xx=np.where(m);assert len(xx)>100
 return [int(xx.min()),int(yy.min()),int(xx.max()),int(yy.max())]
def digest(z):return hashlib.sha256(z.tobytes()).hexdigest()
old=read(before);ob=box(old,True)
# Preserve the exact historical renderer-aligned reference. Re-render native
# standalone Basmala using the same canonical glyph and approved renderer; no
# shifting a potentially clipped image and no touching other cards.
spec=importlib.util.spec_from_file_location('cards',r/'bin/cards.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
sys.argv=['cards.py','--data',str(a.data),'--size','16x9','--out',str(a.cards),'--font-dir',str(r/'node_modules/@tlawat/mushaf-fonts-qpc-v4-tajweed/fonts'),'--assets',str(r/'assets'),'--reciter-label','عاقب عزيز','--work',str(a.work),'--tajweed']
args=c.parse_args();c.render_basmala_card(data['basmala'],args,'16x9',str(native))
pix=read(native);ib=box(pix,True);ab=box(pix,False)
assert pix.shape==(1080,1920,4) and ib[0]>=100 and ib[2]<=1820 and ib[1]>=100 and ib[3]<=980,(ib,ab)
# Center native standalone Basmala horizontally if needed with exact pixel-preserving shift.
dx=round(959.5-(ib[0]+ib[2])/2) if abs((ib[0]+ib[2])/2-959.5)>3 else 0
assert abs(dx)<=16
if dx:
 assert 0<=ab[0]+dx and ab[2]+dx<1920
 zz=np.roll(pix,dx,axis=1)
 assert np.array_equal(np.roll(zz,-dx,axis=1),pix)
 # All nonzero-alpha pixels retained, not just bright ink.
 assert box(zz,False)==[ab[0]+dx,ab[1],ab[2]+dx,ab[3]]
else:zz=pix.copy()
z=box(zz,True);za=box(zz,False)
assert abs((z[0]+z[2])/2-959.5)<=3 and z[1]>=100 and z[3]<=980 and za[1]>0 and za[3]<1079,(z,za)
Image.fromarray(zz).save(card)
assert np.array_equal(read(card),zz)
a.report.write_text(json.dumps({'passed':True,'method':'Restore original standalone Basmala using the approved renderer and exact canonical glyph; fixture-only safe vertical layout; preserve historical aligned card and native source; no glyph or timing change','historical_aligned_ink_bbox':ob,'historical_aligned_alpha_bbox':box(old,False),'historical_aligned_rgba_sha256':digest(old),'native_ink_bbox':ib,'native_alpha_bbox':ab,'native_rgba_sha256':digest(pix),'horizontal_shift':dx,'final_ink_bbox':z,'final_alpha_bbox':za,'final_rgba_sha256':digest(zz),'all_native_nonzero_alpha_pixels_preserved':True},indent=2)+'\n')
print('Basmala standalone safe ink',z,'alpha',za,'original aligned',ob)
