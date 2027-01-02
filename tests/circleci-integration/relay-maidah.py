#!/usr/bin/env python3
"""Relay only exact named project CI artifacts, never log URLs or credentials."""
import os,json,urllib.request,urllib.error,urllib.parse,hashlib,sys,pathlib
token=os.environ.get("CIRCLECI_ATHAR_TOKEN");assert token
slug="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
jobs={"007-065-081":[37,"0f5866aa-ee4a-49a6-aca2-0703b79066d2","c7884608-1992-4af5-a4c9-63173b6482de",15194,"9fd805fcfadccaa50453e4d784eded8e7405964f144b774290b6eb5befd11792"],"009-095-107-diagnostic":[40,"93953d41-b72d-4c2e-9641-0eb625fd51a2","e544ab9d-1f19-4719-98fc-79349c44a046",14289,"e56f5dc8280c8d1ca536ced9584946e603f81bb44a617f2e1f6eb363dea797a7"]}
key=sys.argv[1];num,jid,workflow,expected_frames,expected_pcm=jobs[key];diagnostic=key.endswith("-diagnostic");seg=key.removesuffix("-diagnostic")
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
assert len(matches)==1 and matches[0].get("status")==("failed" if diagnostic else "success"),"Unexpected terminal status"
items=api("/api/v2/project/"+slug+"/"+str(num)+"/artifacts")
assert not items.get("next_page_token"),"Uncertain paginated artifact list"
urls={}
for x in items.get("items",[]):
 path=x.get("path","")
 if not path.startswith("diagnostic-only/" if diagnostic else "verified-al-maidah/"):continue
 name=path.split("/")[-1]
 assert name and name not in urls and "/" not in name and "\\" not in name and name not in (".","..")
 urls[name]=x["url"]
assert ("NOT-APPROVED.txt" if diagnostic else "artifact-manifest.json") in urls,"Scoped artifact marker missing"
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
if diagnostic:
 assert 1<=len(urls)<=80
 assert sum(n.endswith(".mp4") for n in urls)<=1
 assert all(n.endswith((".json",".srt",".vtt",".mp4")) or n=="NOT-APPROVED.txt" for n in urls),"Unexpected diagnostic file"
 out=pathlib.Path("/tmp/athar-relay");out.mkdir(exist_ok=False)
 files=[];total=0
 for name,url in sorted(urls.items()):
  n=0;h=hashlib.sha256()
  with open_artifact(url) as response,(out/(name+".part")).open("xb") as dest:
   for b in iter(lambda:response.read(1<<20),b""):
    n+=len(b);total+=len(b)
    assert n<=(650000000 if name.endswith(".mp4") else 10000000) and total<=660000000
    h.update(b);dest.write(b)
  assert n>0
  (out/(name+".part")).rename(out/name)
  files.append({"name":name,"size":n,"sha256":h.hexdigest()})
 assert "Diagnostic only; no final approval" in (out/"NOT-APPROVED.txt").read_text()
 (out/"diagnostic-relay-manifest.json").write_text(json.dumps({"status":"NOT APPROVED diagnostic transport only","segment":seg,"exact_circle_job_id":jid,"exact_workflow_id":workflow,"expected_frames":expected_frames,"expected_pcm_sha256":expected_pcm,"files":files},indent=2))
 print(json.dumps({"segment":seg,"diagnostic_only":True,"files":len(files),"total_bytes":total,"safe_names":[x["name"] for x in files]}))
 sys.exit(0)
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
