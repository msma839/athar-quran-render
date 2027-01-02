#!/usr/bin/env python3
"""Relay only exact named project CI artifacts, never log URLs or credentials."""
import os,json,urllib.request,urllib.error,urllib.parse,hashlib,sys,pathlib
token=os.environ.get("CIRCLECI_ATHAR_TOKEN");assert token
slug="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
jobs={"005-041-050":[35,"669ce979-aecc-43b4-a9f0-4b21afd55ee5","db49bb43-326c-41c9-9471-8f1c1d227edb",13823,"9156dc880338469ade1074f1a62bc2851893a39bc94c4735b8844f1797d6a314"],"008-082-094":[38,"e3d3caed-0f04-4804-ae4a-18b8c97958f7","c7884608-1992-4af5-a4c9-63173b6482de",11899,"875f711ae00f5ac6ff5f8132224129dba377cd8a4a0692770e1f1dbb50a39a24"]}
seg=sys.argv[1];num,jid,workflow,expected_frames,expected_pcm=jobs[seg]
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(NoRedirect())
def api(path):
 req=urllib.request.Request("https://circleci.com"+path,headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
 try:
  with opener.open(req,timeout=40) as x:return json.load(x)
 except urllib.error.HTTPError as e:raise SystemExit(f"CircleCI API HTTP {e.code}") from None
assert api("/api/v2/me").get("login")=="msma8399@gmail.com"
status=api("/api/v2/workflow/"+workflow+"/job")
matches=[x for x in status.get("items",[]) if x.get("id")==jid and x.get("job_number")==num and x.get("name")=="render_reviewed_segment-"+seg]
assert len(matches)==1 and matches[0].get("status")=="success","Job is not independently terminal successful"
items=api("/api/v2/project/"+slug+"/"+str(num)+"/artifacts")
assert not items.get("next_page_token"),"Uncertain paginated artifact list"
urls={}
for x in items.get("items",[]):
 path=x.get("path","")
 if not path.startswith("verified-al-maidah/"):continue
 name=path.split("/")[-1]
 assert name and name not in urls and "/" not in name and "\\" not in name and name not in (".","..")
 urls[name]=x["url"]
assert "artifact-manifest.json" in urls,"Verified artifact manifest missing"
def circle_host(h):return h=="circleci.com" or h.endswith(".circleci.com") or h.endswith(".circle-artifacts.com") or h=="circle-artifacts.com"
def external_signed(h):return h.endswith(".amazonaws.com") or h=="storage.googleapis.com"
def open_artifact(url):
 for i in range(4):
  u=urllib.parse.urlsplit(url)
  assert u.scheme=="https" and not u.username and not u.password and u.hostname
  h=u.hostname.lower()
  assert circle_host(h) or (i>0 and external_signed(h)),"Unapproved artifact host"
  headers={"Accept":"application/octet-stream"}
  if circle_host(h):headers["Circle-Token"]=token
  try:return opener.open(urllib.request.Request(url,headers=headers),timeout=180)
  except urllib.error.HTTPError as e:
   if e.code in (301,302,303,307,308) and e.headers.get("Location"):
    url=urllib.parse.urljoin(url,e.headers["Location"]);continue
   raise SystemExit(f"Artifact download HTTP {e.code}") from None
 raise SystemExit("Artifact redirects exhausted")
with open_artifact(urls["artifact-manifest.json"]) as response:raw=response.read(250000)
manifest=json.loads(raw);assert manifest["segment"]==seg and manifest["frames"]==expected_frames and manifest["source_pcm_sha256"]==expected_pcm
files=manifest["files"];assert len(files)<=25 and len({x["name"] for x in files})==len(files)
assert sum(x["size"] for x in files)<=650000000,"Bounded transfer exceeded"
out=pathlib.Path("/tmp/athar-relay");out.mkdir(exist_ok=False)
(out/"artifact-manifest.json").write_bytes(raw)
for x in files:
 name=x["name"];assert name in urls and pathlib.Path(name).name==name and name not in (".","..","artifact-manifest.json") and 0<x["size"]<=650000000
 h=hashlib.sha256();n=0
 with open_artifact(urls[name]) as resp,(out/(name+".part")).open("xb") as f:
  for b in iter(lambda:resp.read(1<<20),b""):
   n+=len(b);assert n<=x["size"];h.update(b);f.write(b)
 assert n==x["size"] and h.hexdigest()==x["sha256"],f"Artifact hash/size mismatch: {name}"
 (out/(name+".part")).rename(out/name)
print(json.dumps({"segment":seg,"verified_files":len(files),"bytes":sum(x["size"] for x in files),"frames":manifest["frames"],"source_pcm_sha256":manifest["source_pcm_sha256"]}))
