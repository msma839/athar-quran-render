#!/usr/bin/env python3
"""Read-only final Maida010 check after verified diagnostic 009 source isolation."""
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

