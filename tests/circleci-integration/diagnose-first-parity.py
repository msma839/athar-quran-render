#!/usr/bin/env python3
import os,json,urllib.request,urllib.error,urllib.parse,re
token=os.environ.get("CIRCLECI_ATHAR_TOKEN"); assert token
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(NoRedirect())
def get(path):
 req=urllib.request.Request("https://circleci.com"+path,headers={"Authorization":"Bearer "+token,"Circle-Token":token,"Accept":"application/json","User-Agent":"Athar project CI diagnostics"})
 try:
  with opener.open(req,timeout=25) as x:return x.status,json.load(x)
 except urllib.error.HTTPError as e:return e.code,{}
 except (OSError,ValueError):return 0,{}
status,me=get("/api/v2/me");assert status==200 and me.get("login")=="msma8399@gmail.com"
p="085e017b-b869-4a64-a74b-743f845d2fd1"
slug="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
status,d=get("/api/v2/pipeline/"+p);assert status==200 and d.get("id")==p
status,jobs=get("/api/v2/workflow/8fbc24a2-0576-4543-9b00-e2ff2f67aa29/job")
print("STATUS",json.dumps([{k:x.get(k) for k in ("id","job_number","name","status","started_at","stopped_at")} for x in jobs.get("items",[])]))
status,detail=get("/api/v2/project/"+slug+"/job/1")
print("DETAIL_HTTP",status,"DETAIL",json.dumps({k:detail.get(k) for k in ("status","duration","queued_at","started_at","stopped_at","messages","executor")},ensure_ascii=False).replace(token,"[REDACTED]"))
for path in ["/api/v1.1/project/"+slug+"/1","/api/v1.1/project/github/msma839/athar-quran-render/1"]:
 status,detail=get(path)
 print("STEP_API_HTTP",status)
 if status!=200: continue
 for step in detail.get("steps",[]):
  for a in step.get("actions",[]):
   row={k:a.get(k) for k in ("name","status","exit_code","failed","run_time_millis")}
   print("STEP",json.dumps(row,ensure_ascii=False))
   if a.get("status") not in ("failed","timedout","infrastructure_fail") and not a.get("failed"):continue
   url=a.get("output_url","");u=urllib.parse.urlsplit(url)
   if u.scheme!="https" or not (u.hostname or "").endswith((".amazonaws.com",".circleci.com",".circle-artifacts.com")):continue
   # Presigned URL used without token; never print it.
   try:
    with opener.open(urllib.request.Request(url),timeout=30) as response:raw=response.read(2000000)
    try:
     data=json.loads(raw); log="\n".join(str(x.get("message","")) for x in data if isinstance(x,dict)) if isinstance(data,list) else str(data)
    except Exception: log=raw.decode("utf-8","replace")
    log=log.replace(token,"[REDACTED]")
    log=re.sub(r"https?://[^\s]+\?[^\s]+","[URL REDACTED]",log)
    log=re.sub(r"(?i)(authorization|circle-token|token|password|secret)\s*[:=]\s*\S+","\\1=[REDACTED]",log)
    print("FAILURE_TAIL",log[-5000:])
   except Exception:print("Failure output unavailable through allowed presigned endpoint")
 break
