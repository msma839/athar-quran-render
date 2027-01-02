#!/usr/bin/env python3
"""Read-only status of exact Al-Maidah known workflows after relay005/008 success."""
import os,json,urllib.request,urllib.parse,urllib.error,hashlib
token=os.environ.get("CIRCLECI_ATHAR_TOKEN")
assert token, "Missing token"
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(NoRedirect())
def call(path,body=None):
 req=urllib.request.Request("https://circleci.com"+path,method="POST" if body is not None else "GET",data=json.dumps(body).encode() if body is not None else None,headers={"Authorization":"Bearer "+token,"Accept":"application/json","Content-Type":"application/json","User-Agent":"Athar project CI parity"})
 try:
  with opener.open(req,timeout=30) as x:return x.status,json.load(x)
 except urllib.error.HTTPError as e:return e.code,{}
 except (OSError,ValueError):return 0,{}
project="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
project_id="bc20c693-a448-4dec-889f-e5f05d56f6b2"
status,me=call("/api/v2/me")
assert status==200 and me.get("login")=="msma8399@gmail.com"
status,p=call("/api/v2/project/"+project)
assert status==200 and p.get("id")==project_id
# Read-only verify exactly the four known production workflows.
pid="bd0e5c45-84b7-4ac7-8ddb-884bfa49c83c"
status,p=call("/api/v2/pipeline/"+pid)
assert status==200 and p.get("id")==pid and p.get("number")==10
status,w=call("/api/v2/pipeline/"+pid+"/workflow")
assert status==200 and not w.get("next_page_token")
final=[x for x in w.get("items",[]) if x.get("name")=="reviewed_al_maidah_manual_final_010"]
assert len(final)<=1
workflows=[("MAIDAH_WAVE2","db49bb43-326c-41c9-9471-8f1c1d227edb"),("MAIDAH_WAVE3","c7884608-1992-4af5-a4c9-63173b6482de"),("MAIDAH_WAVE4","e544ab9d-1f19-4719-98fc-79349c44a046")]
if final:workflows.append(("MAIDAH_FINAL",final[0]["id"]))
else:print("MAIDAH_FINAL_PENDING",json.dumps({"pipeline":pid,"state":p.get("state")}))
for label,wid in workflows:
 status,j=call("/api/v2/workflow/"+wid+"/job")
 assert status==200 and not j.get("next_page_token")
 print(label,json.dumps({"workflow":wid,"jobs":[{k:x.get(k) for k in ("id","job_number","name","status")} for x in j.get("items",[])]}))

# Diagnostic-only exact retained metadata, no movie transfer.
status,js=call("/api/v2/workflow/e544ab9d-1f19-4719-98fc-79349c44a046/job")
assert status==200 and len([x for x in js["items"] if x["id"]=="93953d41-b72d-4c2e-9641-0eb625fd51a2" and x["job_number"]==40 and x["status"]=="failed" and x["name"]=="render_reviewed_segment-009-095-107"])==1
status,arts=call("/api/v2/project/"+project+"/40/artifacts")
assert status==200 and not arts.get("next_page_token")
want={"NOT-APPROVED.txt","check-timing-stock-original.json","check-pages.json","verify.json","hardcut-seam-check.json","centering.json","clock-video-only.json","prepared-source-manifest.json","source-range.json"}
urls={}
for x in arts["items"]:
 path=x.get("path","")
 if not path.startswith("diagnostic-only/"):continue
 name=path.rsplit("/",1)[-1]
 if name in want:
  assert name not in urls
  urls[name]=x["url"]
assert set(urls)==want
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

for name in sorted(want):
 with open_artifact(urls[name]) as response:
  raw=response.read(1000001)
 assert 0<len(raw)<=1000000
 sha=hashlib.sha256(raw).hexdigest()
 if name=="NOT-APPROVED.txt":
  assert b"Diagnostic only; no final approval" in raw
  print("DIAGNOSTIC_MARKER",sha)
  continue
 j=json.loads(raw)
 out={"name":name,"sha256":sha,"bytes":len(raw),"keys":list(j) if isinstance(j,dict) else []}
 if isinstance(j,dict):
  for k in ("passed","problems","notes","source_raw_sha256","source_pcm_sha256","decoded_sha256","frames","expected_frames","source_frames","source_samples","body_sha256"):
   if k in j:out[k]=j[k]
  if name=="check-timing-stock-original.json":
   out["rows"]=j["rows"]
  elif "rows" in j and isinstance(j["rows"],list):
   out["rows_count"]=len(j["rows"]);out["failed_rows"]=[r for r in j["rows"] if isinstance(r,dict) and r.get("passed") is False]
  if name=="source-range.json":out["source_range"]=j
 print("DIAGNOSTIC_METADATA",json.dumps(out,ensure_ascii=False))
