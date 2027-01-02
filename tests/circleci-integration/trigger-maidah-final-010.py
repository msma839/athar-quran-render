#!/usr/bin/env python3
"""Trigger exactly one final reviewed Al-Maidah 010 fixture with source cache."""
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
branch="test/al-maidah-circleci-final-one-20270102"
project="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
project_id="bc20c693-a448-4dec-889f-e5f05d56f6b2"
definition="0385ac46-0a68-4337-9ad7-bcb1573a1d8e"
status,me=call("/api/v2/me")
assert status==200 and me.get("login")=="msma8399@gmail.com","Account verification failed"
status,p=call("/api/v2/project/"+project)
assert status==200 and p.get("id")==project_id,"Project verification failed"
# Verify exact prior wave4 by branch, revision, pipeline number and unique successful prepare.
prior_branch="test/al-maidah-circleci-wave4-one-20270102"
status,prior=call("/api/v2/project/"+project+"/pipeline?"+urllib.parse.urlencode({"branch":prior_branch}))
assert status==200 and not prior.get("next_page_token"),"Prior pipeline listing uncertain"
rows=[x for x in prior.get("items",[]) if x.get("number")==9 and x.get("vcs",{}).get("revision")=="35add563c981c2f6706ddf3a9e388d3463cd6a90"]
assert len(rows)==1,"Prior exact pipeline not verified"
status,work=call("/api/v2/pipeline/"+rows[0]["id"]+"/workflow")
assert status==200 and not work.get("next_page_token")
wf=[x for x in work.get("items",[]) if x.get("name")=="reviewed_al_maidah_manual_final_one"]
assert len(wf)==1,"Prior exact workflow not verified"
status,j=call("/api/v2/workflow/"+wf[0]["id"]+"/job")
assert status==200 and not j.get("next_page_token")
prep=[x for x in j.get("items",[]) if x.get("name")=="prepare_inputs"]
assert len(prep)==1 and prep[0].get("status")=="success","Prior exact shared cache prep not successful"
assert not any("010-108-120" in x.get("name","") for x in j.get("items",[])),"Duplicate range claimed"
print("MAIDAH_FOURTH_STATUS",json.dumps({"pipeline":rows[0]["id"],"workflow":wf[0]["id"],"jobs":[{k:x.get(k) for k in ("id","job_number","name","status")} for x in j.get("items",[])]}))
for label,wid in [("MAIDAH_THIRD_STATUS","c7884608-1992-4af5-a4c9-63173b6482de"),("MAIDAH_SECOND_STATUS","db49bb43-326c-41c9-9471-8f1c1d227edb")]:
 status,j=call("/api/v2/workflow/"+wid+"/job")
 assert status==200 and not j.get("next_page_token")
 print(label,json.dumps({"workflow":wid,"jobs":[{k:x.get(k) for k in ("id","job_number","name","status")} for x in j.get("items",[])]}))
# One new locally reviewed fixture.
status,existing=call("/api/v2/project/"+project+"/pipeline?"+urllib.parse.urlencode({"branch":branch}))
assert status==200 and isinstance(existing.get("items"),list),"Could not verify prior pipelines"
if existing["items"]:
 print(json.dumps({"existing_pipelines":[{k:i.get(k) for k in ("id","number","state")} for i in existing["items"]]}));raise SystemExit(0)
assert not existing.get("next_page_token"),"Uncertain prior pipeline list"
status,resp=call("/api/v2/project/"+project+"/pipeline/run",{"definition_id":definition,"config":{"branch":branch},"checkout":{"branch":branch},"parameters":{"render":True,"source_cache":True}})
print(json.dumps({"http_status":status,"pipeline":{k:resp.get(k) for k in ("id","number","state")}}))
assert status in (200,201) and resp.get("id"),"Trigger result uncertain; check existing pipelines before any retry"
