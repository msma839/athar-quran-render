#!/usr/bin/env python3
import os,json,urllib.request,urllib.parse,urllib.error
TOKEN=os.environ.get('CIRCLECI_ATHAR_TOKEN','')
if not TOKEN: raise SystemExit('Missing token')
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):return None
opener=urllib.request.build_opener(NoRedirect())
def call(path,query=None,body=None):
    req=urllib.request.Request('https://circleci.com'+path+('?'+urllib.parse.urlencode(query) if query else ''),method='POST' if body else 'GET',data=json.dumps(body).encode() if body else None,headers={'Authorization':'Bearer '+TOKEN,'Accept':'application/json','Content-Type':'application/json','User-Agent':'Athar project CI integration'})
    try:
        with opener.open(req,timeout=25) as x:return x.status,json.load(x)
    except urllib.error.HTTPError as e:return e.code,{}
    except (OSError,ValueError):return 0,{}
def entities(x):
    xs=x if isinstance(x,list) else x.get('data',x.get('items',[])) if isinstance(x,dict) else []
    if not isinstance(xs,list):return []
    return [{'id':v.get('id'),**(v.get('attributes',{}) if isinstance(v.get('attributes'),dict) else v)} for v in xs if isinstance(v,dict)]
s,me=call('/api/v2/me');assert s==200 and me.get('login')=='msma8399@gmail.com'
oid='44fea993-9260-479b-b1dc-729081dea1af'
s,c=call('/api/v3/provider/connections',{'filter[org_id]':oid})
cs=entities(c);assert s==200 and len(cs)==1 and cs[0].get('provider')=='github_app' and cs[0].get('repository_selection')=='selected' and cs[0].get('login')=='msma839','Unexpected repo authorization'
s,repos=call('/api/v3/provider/repositories',{'filter[org_id]':oid,'filter[provider]':'github_app','page[limit]':100})
rr=entities(repos);assert s==200 and len(rr)==1 and rr[0].get('repo_full_name')=='msma839/athar-quran-render' and rr[0].get('is_private') is False,'Exact public repo not visible'
s,p=call('/api/v3/projects',{'filter[org_id]':oid})
assert s==200,'Cannot verify existing projects'
matches=[x for x in entities(p) if x.get('name')=='athar-quran-render']
if matches:
    assert len(matches)==1
    print(json.dumps({'already_exists':True,'project':{k:matches[0].get(k) for k in ['id','name','slug','org_id']}}));raise SystemExit(0)
s,p=call('/api/v2/organization/'+oid+'/project',body={'name':'athar-quran-render'})
print(json.dumps({'create_http_status':s}))
if s not in (200,201):raise SystemExit(1)
print(json.dumps({'created_project':{k:p.get(k) for k in ['id','name','slug','organization_name']}}))
# No definition, triggers, builds, plan or billing change.
