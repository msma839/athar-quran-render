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

# Discover only the authenticated user's organization and exact Athar project/connection.
status,orgs=get('/me/collaborations')
orgs=orgs if isinstance(orgs,list) else []
print(json.dumps({'org_lookup_status':status,'organizations':[ {k:o.get(k) for k in ('id','slug','name','vcs-type')} for o in orgs]},ensure_ascii=False))
def getv3(path,query):
    req=urllib.request.Request('https://circleci.com/api/v3'+path+'?'+urllib.parse.urlencode(query),headers={'Authorization':'Bearer '+TOKEN,'Accept':'application/json','User-Agent':'Athar project CI integration check'})
    try:
        with opener.open(req,timeout=20) as x:return x.status,json.load(x)
    except urllib.error.HTTPError as e:return e.code,{}
    except (OSError,ValueError):return 0,{}
def items(x):
    return x if isinstance(x,list) else x.get('data',x.get('items',[])) if isinstance(x,dict) else []
# Only query a single unambiguous organization or exact previously selected IDs.
matches=[o for o in orgs if '9X9WANbkrk3gmUcYKtWbxz' in (o.get('id',''),o.get('slug','').split('/')[-1])]
if len(matches)!=1 and len(orgs)==1:matches=orgs
if len(matches)==1:
    org=matches[0];oid=org.get('id');print(json.dumps({'selected_org':{k:org.get(k) for k in ('id','slug','name')}}))
    if oid:
        ps,projs=getv3('/projects',{'filter[org_id]':oid})
        pr=items(projs);pr=pr if isinstance(pr,list) else []
        print(json.dumps({'projects_http_status':ps,'project_count_returned':len(pr),'athar_matches':[{k:p.get(k) for k in ('id','name','slug','org_id')} for p in pr if p.get('name')=='athar-quran-render' or str(p.get('slug','')).endswith('/athar-quran-render')]}))
        cs,conn=getv3('/provider/connections',{'filter[org_id]':oid})
        cc=items(conn);cc=cc if isinstance(cc,list) else []
        print(json.dumps({'connections_http_status':cs,'connection_count':len(cc),'connections':[ {k:c.get(k) for k in ('id','provider','type','name','status','owner','connection_error','authorization_error') if k in c} for c in cc]}))
