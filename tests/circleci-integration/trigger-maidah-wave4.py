#!/usr/bin/env python3
"""Trigger exactly one newly reviewed Al-Maidah wave4 fixture with source cache."""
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
branch="test/al-maidah-circleci-wave4-one-20270102"
project="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
project_id="bc20c693-a448-4dec-889f-e5f05d56f6b2"
definition="0385ac46-0a68-4337-9ad7-bcb1573a1d8e"
status,me=call("/api/v2/me")
assert status==200 and me.get("login")=="msma8399@gmail.com","Account verification failed"
status,p=call("/api/v2/project/"+project)
assert status==200 and p.get("id")==project_id,"Project verification failed"
status,j=call("/api/v2/workflow/c7884608-1992-4af5-a4c9-63173b6482de/job")
assert status==200 and any(x.get("id")=="7e037e5b-5c26-43ef-b59c-85ab543be87e" and x.get("status")=="success" for x in j.get("items",[])), "Prior shared cache prep not verified"
assert not any(x.get("name","").split("-")[1:2] in [["009"]] for x in j.get("items",[])), "Duplicate ranges claimed"
print("MAIDAH_THIRD_STATUS",json.dumps([{k:x.get(k) for k in ("id","job_number","name","status")} for x in j.get("items",[])]))
status,j=call("/api/v2/workflow/db49bb43-326c-41c9-9471-8f1c1d227edb/job")
assert status==200
print("MAIDAH_SECOND_STATUS",json.dumps([{k:x.get(k) for k in ("id","job_number","name","status")} for x in j.get("items",[])]))
# One new locally reviewed fixture.
status,existing=call("/api/v2/project/"+project+"/pipeline?"+urllib.parse.urlencode({"branch":branch}))
assert status==200 and isinstance(existing.get("items"),list),"Could not verify prior pipelines"
if existing["items"]:
 print(json.dumps({"existing_pipelines":[{k:i.get(k) for k in ("id","number","state")} for i in existing["items"]]}));raise SystemExit(0)
assert not existing.get("next_page_token"),"Uncertain prior pipeline list"
status,resp=call("/api/v2/project/"+project+"/pipeline/run",{"definition_id":definition,"config":{"branch":branch},"checkout":{"branch":branch},"parameters":{"render":True,"source_cache":True}})
print(json.dumps({"http_status":status,"pipeline":{k:resp.get(k) for k in ("id","number","state")}}))
assert status in (200,201) and resp.get("id"),"Trigger result uncertain; check existing pipelines before any retry"
