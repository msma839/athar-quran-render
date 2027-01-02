#!/usr/bin/env python3
"""Validate exact curated stock manifest and one-pass plan (no unrestricted resolver)."""
import math,re,subprocess,json
from urllib.parse import urlsplit
def match(a,b):return a==b
def validate(fixture,allocation):
 bg=fixture['backgrounds'];plan=fixture['background_sequence'];rows=plan['clips'];total=fixture['source_frames'][1]-fixture['source_frames'][0]
 assert plan['policy']=='native-fresh-stock-one-pass-no-loop' and plan['fps']==30 and plan['output_frames']==total
 assert allocation['segment']==fixture['segment'] and allocation['approved_assets']==bg
 ids=[x['id'] for x in bg]
 assert len(ids)==len(set(ids))==len(rows) and ids==[x['id'] for x in rows]
 cursor=0
 for asset,row in zip(bg,rows):
  i=str(asset['id']);u=urlsplit(asset['url']);src=urlsplit(asset['source'])
  assert u.scheme==src.scheme=='https' and not u.query and not u.fragment and not u.username and not u.password and u.port is None
  if asset['licence']=='Mixkit Stock Video Free License':
   assert u.netloc=='assets.mixkit.co' and u.path==f'/videos/{i}/{i}-1080.mp4' and src.netloc=='mixkit.co' and src.path.endswith('-'+i+'/') and asset['licence_url']=='https://mixkit.co/license/modal/videoFree/'
  elif asset['licence']=='Pexels License':
   assert u.netloc=='videos.pexels.com' and re.fullmatch(r'/video-files/'+i+r'/[0-9A-Za-z_-]+[.]mp4',u.path) and src.netloc=='www.pexels.com' and src.path.startswith('/video/') and src.path.endswith('-'+i+'/') and asset['licence_url']=='https://www.pexels.com/license/'
  else:raise ValueError('unknown item-specific licensed stock source')
  assert re.fullmatch(r'[0-9a-f]{64}',asset['sha256']) and re.fullmatch(r'[0-9a-f]{64}',asset['contact_sheet_sha256'])
  assert asset['width']==1920 and asset['height']==1080 and asset['audio_streams']==0 and asset['bytes']>0 and asset['visual_review'] and 'pending' not in asset['visual_review'].lower()
  n=row['frames'];assert type(n) is int and 0<n<=math.floor(asset['duration']*30)-2
  assert row['source_first_frame']==0 and row['speed']==1.0 and row['output_frames']==[cursor,cursor+n]
  cursor+=n
 assert cursor==total
 return True
def verify_actual(path,asset):
 assert path.stat().st_size==asset['bytes']
 x=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height:format=duration','-of','json',str(path)]));v=[s for s in x['streams'] if s['codec_type']=='video']
 assert len(v)==1 and (v[0]['width'],v[0]['height'])==(1920,1080) and not any(s['codec_type']=='audio' for s in x['streams'])
 assert abs(float(x['format']['duration'])-asset['duration'])<0.02
