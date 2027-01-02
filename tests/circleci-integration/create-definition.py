import os,json,urllib.request,urllib.error,urllib.parse
TOKEN=os.environ.get("CIRCLECI_ATHAR_TOKEN",""); assert TOKEN
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):return None
opener=urllib.request.build_opener(NoRedirect())
def call(path,body=None):
 req=urllib.request.Request("https://circleci.com/api/v2"+path,method="POST" if body else "GET",data=json.dumps(body).encode() if body else None,headers={"Authorization":"Bearer "+TOKEN,"Accept":"application/json","Content-Type":"application/json","User-Agent":"Athar renderer integration"})
 try:
  with opener.open(req,timeout=30) as x:return x.status,json.load(x)
 except urllib.error.HTTPError as e:return e.code,{}
 except (OSError,ValueError):return 0,{}
s,me=call("/me");assert s==200 and me.get("login")=="msma8399@gmail.com"
pid="bc20c693-a448-4dec-889f-e5f05d56f6b2";slug="circleci/9X9WANbkrk3gmUcYKtWbxz/QEPaqUrg54w5kzMxW2xZCm"
s,p=call("/project/"+slug);assert s==200 and p.get("name")=="athar-quran-render"
path="/projects/"+pid+"/pipeline-definitions";s,existing=call(path);assert s==200
name="Athar reviewed manual parity";rows=[p for p in existing.get("items",[]) if p.get("name")==name]
if rows:
 assert len(rows)==1 and str(rows[0].get("config_source",{}).get("repo",{}).get("external_id"))=="1494021875"
 print(json.dumps({"existing_definition":rows[0]["id"]}));raise SystemExit(0)
r={"provider":"github_app","repo":{"external_id":"1494021875"}}
s,p=call(path,{"name":name,"description":"Manual-only 1080p approved-renderer parity of independently reviewed source fixtures; no automatic triggers.","config_source":{**r,"file_path":".circleci/config.yml"},"checkout_source":r})
print(json.dumps({"definition_http_status":s}))
if s not in (200,201):raise SystemExit(1)
print(json.dumps({"definition":{"id":p.get("id"),"name":p.get("name"),"config_source":p.get("config_source"),"checkout_source":p.get("checkout_source")}}))
# No trigger or pipeline execution here.
