#!/usr/bin/env python3
"""Relay only exact named project CI artifacts, never log URLs or credentials."""
import os,json,urllib.request,urllib.error,urllib.parse,hashlib,sys,pathlib
token=os.environ.get("CIRCLECI_ATHAR_TOKEN");assert token
slug="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
jobs={"002-007-012":(11,"374442a4-12ce-4c3d-b8fc-738416239b0d"),"003-013-020":(8,"780bd953-00a3-4bac-a4ca-b7c0a86ee33a"),"004-021-031":(5,"50bfc8d6-5949-4f21-8f59-51295c9f76ca"),"005-032-041":(9,"aaeb852a-7a6a-47a2-b976-74f92eafeb52"),"006-042-051":(3,"26b6e4ad-ecf7-4484-acf7-21048d59901a"),"008-064-074":(7,"332c8543-e99a-4ba8-bc93-47370e878eaa"),"011-093-102":(10,"ac9be1b4-2518-400c-a0ff-119afa0a8319")}
jobs.update({"010-085-092":[20,"a23b3b6e-0d21-4f27-9f2c-bf36117e7a28"],"012-103-112":[16,"b5cdaa6b-680b-46d3-a321-188a5ae322c6"],"013-113-122":[18,"1a7da806-5bbe-404b-9600-e5c0c3e49f50"],"014-123-134":[19,"9bf639bc-4afe-4be7-9469-ef0c20ca3255"],"015-135-143":[17,"8d162dcb-4d3d-42db-86c1-8e6a6cfd1757"],"016-144-151":[15,"de026721-175d-4968-9421-b3e19d15dacb"],"017-152-155":[14,"ddef5038-50af-4f8d-af71-f5fe7b7f7d62"]})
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
assert len(matches)==1 and matches[0].get("status")=="success","Job is not independently terminal successful"
items=api("/api/v2/project/"+slug+"/"+str(num)+"/artifacts")
assert not items.get("next_page_token"),"Uncertain paginated artifact list"
urls={}
for x in items.get("items",[]):
 path=x.get("path","")
 if not path.startswith("verified-ali-imran/"):continue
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
manifest=json.loads(raw);assert manifest["segment"]==seg and isinstance(manifest["frames"],int) and manifest["frames"]>0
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
