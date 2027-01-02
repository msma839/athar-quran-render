#!/usr/bin/env python3
import os,json,urllib.request,urllib.error,urllib.parse,re
token=os.environ.get("CIRCLECI_ATHAR_TOKEN");assert token
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k): return None
opener=urllib.request.build_opener(NoRedirect())
def fetch(path):
 req=urllib.request.Request("https://circleci.com"+path,headers={"Authorization":"Bearer "+token,"Accept":"application/json","User-Agent":"Athar project diagnostics"})
 try:
  with opener.open(req,timeout=25) as x:return x.status,x.read(3000000)
 except urllib.error.HTTPError as e:return e.code,b""
 except OSError:return 0,b""
status,b=fetch("/api/v2/me");assert status==200 and json.loads(b).get("login")=="msma8399@gmail.com"
for job in ["d67fd0c6-5ce9-4183-b695-d3461885b016","ed1612c0-46b9-440c-9349-2d68dcf62102"]:
 print("JOB_ID",job)
 status,b=fetch("/api/v3/jobs/"+job);assert status==200
 d=json.loads(b).get("data",{});assert d.get("id")==job
 steps=[]
 def find(v):
  if isinstance(v,dict):
   if "name" in v and ("exit_code" in v or "step_num" in v or "step_number" in v):
    s={k:v.get(k) for k in ("name","status","exit_code","step_num","step_number","number","index","step") if k in v}
    s["keys"]=sorted(v.keys()); s["numeric_fields"]={k:x for k,x in v.items() if isinstance(x,int) and not isinstance(x,bool)}; steps.append(s)
   for x in v.values():find(x)
  elif isinstance(v,list):
   for x in v:find(x)
 find(d.get("attributes",{}))
 print("V3_STATUS",json.dumps({k:d.get("attributes",{}).get(k) for k in ("phase","outcome","started_at","stopped_at","name")}))
 print("V3_STEPS",json.dumps(steps,ensure_ascii=False))
 for s in steps:
  if not isinstance(s.get("exit_code"),int) or s.get("exit_code")==0:continue
  n=next((s[k] for k in ("step_num","step_number","number","index","step") if isinstance(s.get(k),int)),None)
  if n is None:n=s.get("numeric_fields",{}).get("num")
  if not isinstance(n,int):continue
  for kind in ("stdout","stderr","stdout/condensed"):
   path="/api/v3/jobs/"+job+"/"+kind+"?"+urllib.parse.urlencode({"filter[execution]":0,"filter[step_num]":n})
   status,b=fetch(path)
   print("OUTPUT_STATUS",kind,n,status)
   if status==200:
    log=b.decode("utf-8","replace").replace(token,"[REDACTED]")
    log=re.sub(r"https?://[^\s\"]+\?[^\s\"]+","[URL REDACTED]",log)
    log=re.sub(r"(?i)(authorization|circle-token|token|password|secret)\s*[:=]\s*\S+","\\1=[REDACTED]",log)
    print("OUTPUT_TAIL",log[-11000:])
 