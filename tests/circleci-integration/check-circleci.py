#!/usr/bin/env python3
"""Read-only CircleCI identity and exact project lookup; never echo auth token."""
import os, json, urllib.request, urllib.error, urllib.parse
TOKEN=os.environ.get('CIRCLECI_ATHAR_TOKEN','')
if not TOKEN: print('circleci_token: missing'); raise SystemExit(2)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl): return None
opener=urllib.request.build_opener(NoRedirect())
def get(path):
    req=urllib.request.Request('https://circleci.com/api/v2'+path,headers={'Authorization':'Bearer '+TOKEN,'Accept':'application/json','User-Agent':'Athar project CI integration check'})
    try:
        with opener.open(req,timeout=20) as x:
            return x.status, json.load(x)
    except urllib.error.HTTPError as e:
        return e.code, {}
    except (OSError,ValueError):
        return 0, {}
status, me=get('/me')
print(json.dumps({'identity_http_status': status, 'authenticated':status==200, 'login':me.get('login') if status==200 else None, 'name':me.get('name') if status==200 else None},ensure_ascii=False))
if status!=200: raise SystemExit(1)
status,p=get('/project/gh/msma839/athar-quran-render')
print(json.dumps({'exact_project_http_status':status,'linked':status==200,'project':{k:p.get(k) for k in ['slug','name','organization_name','id'] if k in p} if status==200 else None},ensure_ascii=False))
# Only fixed GET requests. No token ever emitted, no setup, pipeline or billing writes.

oid="44fea993-9260-479b-b1dc-729081dea1af"
def getv3(path,query):
    req=urllib.request.Request("https://circleci.com/api/v3"+path+"?"+urllib.parse.urlencode(query),headers={"Authorization":"Bearer "+TOKEN,"Accept":"application/json","User-Agent":"Athar project connection verification"})
    try:
        with opener.open(req,timeout=20) as x: return x.status,json.load(x)
    except urllib.error.HTTPError as e:return e.code,{}
    except (OSError,ValueError):return 0,{}
def entities(x):
    xs=x if isinstance(x,list) else x.get("data",x.get("items",[])) if isinstance(x,dict) else []
    if not isinstance(xs,list):return []
    return [{"id":v.get("id"),**(v.get("attributes",{}) if isinstance(v.get("attributes"),dict) else v)} for v in xs if isinstance(v,dict)]
if me.get("login")!="msma8399@gmail.com":raise SystemExit("Unexpected CircleCI identity")
s,c=getv3("/provider/connections",{"filter[org_id]":oid})
conns=entities(c)
print(json.dumps({"connections_http":s,"connection_count":len(conns),"github_connection":[{k:v.get(k) for k in ("id","provider","login","repository_selection","authorized_username","connection_error","authorization_error","external_id","owner") if k in v} for v in conns if v.get("provider")=="github_app"]}))
s,r=getv3("/provider/repositories",{"filter[org_id]":oid,"filter[provider]":"github_app","page[limit]":100})
repos=entities(r); target=[v for v in repos if v.get("full_name")== "msma839/athar-quran-render" or v.get("repo_full_name")=="msma839/athar-quran-render" or str(v.get("id"))=="1494021875"]
print(json.dumps({"repos_http":s,"visible_repositories_count":len(repos),"exact_target":[{k:v.get(k) for k in ("id","name","full_name","repo_full_name","owner","default_branch","is_private","private","html_url") if k in v} for v in target]}))
s,p=getv3("/projects",{"filter[org_id]":oid})
pp=entities(p)
print(json.dumps({"projects_http":s,"target_projects":[{k:v.get(k) for k in ("id","name","slug","org_id") if k in v} for v in pp if v.get("name")=="athar-quran-render"]}))
