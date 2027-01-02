#!/usr/bin/env python3
"""Relay only exact named project CI artifacts, never log URLs or credentials."""
import os,json,urllib.request,urllib.error,urllib.parse,hashlib,sys,pathlib
token=os.environ.get("CIRCLECI_ATHAR_TOKEN");assert token
slug="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
jobs={"007-052-063":(4,"6d1d7a0d-da4f-4d09-8be0-5f048baeff6f"),"009-075-084":(21,"d33c4cd4-dd5c-46ba-a3e9-d4d896c384de")}
seg=sys.argv[1];num,jid=jobs[seg]
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(NoRedirect())
def api(path):
 req=urllib.request.Request("https://circleci.com"+path,headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
 try:
  with opener.open(req,timeout=40) as x:return json.load(x)
 except urllib.error.HTTPError as e:raise SystemExit(f"CircleCI API HTTP {e.code}") from None
assert api("/api/v2/me").get("login")=="msma8399@gmail.com"
workflow="c755c8df-86db-45e5-8dd9-f114279ee8a4" if num<=12 else "bbe4b1b8-0185-4bad-96ef-2dabf8cfa1ac"
status=api("/api/v2/workflow/"+workflow+"/job")
matches=[x for x in status.get("items",[]) if x.get("id")==jid and x.get("job_number")==num and x.get("name")=="render_reviewed_segment-"+seg]
assert len(matches)==1 and matches[0].get("status")=="failed","Diagnostic job not terminal failed"
items=api("/api/v2/project/"+slug+"/"+str(num)+"/artifacts")
assert not items.get("next_page_token"),"Uncertain paginated artifact list"
urls={}
for x in items.get("items",[]):
 path=x.get("path","")
 if not path.startswith("diagnostic-only/"):continue
 name=path.split("/")[-1]
 assert name and name not in urls and "/" not in name and "\\" not in name and name not in (".","..")
 urls[name]=x["url"]
assert "NOT-APPROVED.txt" in urls,"Failure-only evidence missing"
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
out=pathlib.Path("/tmp/athar-relay");out.mkdir(exist_ok=False)
files=[];total=0
for name,url in sorted(urls.items()):
 assert pathlib.Path(name).name==name and name not in (".","..")
 if not (name.endswith((".json",".srt",".vtt",".mp4")) or name=="NOT-APPROVED.txt"):continue
 h=hashlib.sha256();n=0
 with open_artifact(url) as resp,(out/(name+".part")).open("xb") as f:
  for b in iter(lambda:resp.read(1<<20),b""):
   n+=len(b);total+=len(b);assert total<=650000000;h.update(b);f.write(b)
 (out/(name+".part")).rename(out/name)
 files.append({"name":name,"size":n,"sha256":h.hexdigest()})
assert any(x["name"]=="NOT-APPROVED.txt" for x in files)
(out/"diagnostic-manifest.json").write_text(json.dumps({"segment":seg,"status":"diagnostic-only-never-approved","files":files},indent=2)+"\n")
print(json.dumps({"segment":seg,"diagnostic_files":len(files),"bytes":total}))
