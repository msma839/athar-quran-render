#!/usr/bin/env python3
import os,json,urllib.request,urllib.error,uuid
token=os.environ.get("CIRCLECI_ATHAR_TOKEN"); assert token
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(NoRedirect())
def get(path):
 req=urllib.request.Request("https://circleci.com"+path,headers={"Authorization":"Bearer "+token,"Accept":"application/json","User-Agent":"Athar project CI parity"})
 try:
  with opener.open(req,timeout=25) as x:return x.status,json.load(x)
 except urllib.error.HTTPError as e:return e.code,{}
 except (OSError,ValueError):return 0,{}
status,me=get("/api/v2/me");assert status==200 and me.get("login")=="msma8399@gmail.com"
for p in ["52d5c652-98fc-414a-90f6-1d5efe93b2f3","4e7b3391-8e41-447b-ae0d-d1aa9c725dd6"]:
 status,d=get("/api/v2/pipeline/"+p);assert status==200 and d.get("id")==p
 print("PIPELINE",json.dumps({k:d.get(k) for k in ("id","number","state","created_at")}))
 status,w=get("/api/v2/pipeline/"+p+"/workflow");assert status==200
 for row in w.get("items",[]):
  i=str(uuid.UUID(row["id"]))
  print("WORKFLOW",json.dumps({k:row.get(k) for k in ("id","name","status","created_at","stopped_at")}))
  status,j=get("/api/v2/workflow/"+i+"/job")
  if status!=200: print("JOB_QUERY_HTTP",status);continue
  for job in j.get("items",[]):
   print("JOB",json.dumps({k:job.get(k) for k in ("id","job_number","name","status","started_at","stopped_at","type")}))
 
# Checkpoint refresh after interrupted session 16:13 Cairo.

# Read-only status refresh after final matrix runtime elapsed.
