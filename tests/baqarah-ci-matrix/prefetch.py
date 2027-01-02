#!/usr/bin/env python3
"""Fetch immutable public, licensed renderer inputs for the test matrix once."""
import hashlib, json, subprocess
from pathlib import Path
manifest=Path(__file__).with_name("assets.json")
expected="41b1decc98e7600b2cca169165532010583c5bd75478da289facd5b50ab432f1"
assert hashlib.sha256(manifest.read_bytes()).hexdigest()==expected
cache=Path(".athar-ci-cache")
cache.mkdir(exist_ok=True)
def digest(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for chunk in iter(lambda:f.read(2**20),b""):h.update(chunk)
 return h.hexdigest()
for a in json.loads(manifest.read_text()):
 assert a["name"]=="source.mp3" or (a["name"].startswith("background-") and a["name"].endswith(".mp4") and a["name"][11:-4].isdigit())
 assert a["url"].startswith(("https://upload.wikimedia.org/","https://assets.mixkit.co/videos/"))
 dst=cache/a["name"]
 if not dst.is_file() or digest(dst)!=a["sha256"]:
  tmp=dst.with_suffix(dst.suffix+".partial")
  subprocess.run(["curl","--fail","--location","--retry","3","--max-time","900","--user-agent","Athar-Quran-Render/1.0 (licensed source verification)",a["url"],"-o",str(tmp)],check=True)
  assert digest(tmp)==a["sha256"],a["name"]
  tmp.replace(dst)
 assert digest(dst)==a["sha256"]
 print("Verified",dst.name,dst.stat().st_size,flush=True)
