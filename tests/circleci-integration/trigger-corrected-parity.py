#!/usr/bin/env python3
"""Trigger exactly one reviewed first CircleCI renderer parity test."""
import os,json,urllib.request,urllib.parse,urllib.error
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
branch="test/ali-imran-circleci-20270102"
project="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
project_id="bc20c693-a448-4dec-889f-e5f05d56f6b2"
definition="0385ac46-0a68-4337-9ad7-bcb1573a1d8e"
status,me=call("/api/v2/me")
assert status==200 and me.get("login")=="msma8399@gmail.com","Account verification failed"
status,p=call("/api/v2/project/"+project)
assert status==200 and p.get("id")==project_id,"Project verification failed"
status,existing=call("/api/v2/project/"+project+"/pipeline?"+urllib.parse.urlencode({"branch":branch}))
assert status==200 and isinstance(existing.get("items"),list),"Could not verify prior pipelines"
old="085e017b-b869-4a64-a74b-743f845d2fd1"
if len(existing["items"])!=1 or existing["items"][0].get("id")!=old:
 print(json.dumps({"existing_pipelines":[{k:i.get(k) for k in ("id","number","state")} for i in existing["items"]]}));raise SystemExit(0)
status,j=call("/api/v2/workflow/8fbc24a2-0576-4543-9b00-e2ff2f67aa29/job")
assert status==200 and len(j.get("items",[]))==1 and j["items"][0].get("id")=="b5d49166-81cf-4100-85c8-ef8b001c75d2" and j["items"][0].get("status")=="failed","Previous job not known failed"
assert not existing.get("next_page_token"),"Uncertain prior pipeline list"
status,resp=call("/api/v2/project/"+project+"/pipeline/run",{"definition_id":definition,"config":{"branch":branch},"checkout":{"branch":branch},"parameters":{"render":True}})
print(json.dumps({"http_status":status,"pipeline":{k:resp.get(k) for k in ("id","number","state")}}))
assert status in (200,201) and resp.get("id"),"Trigger result uncertain; check existing pipelines before any retry"
