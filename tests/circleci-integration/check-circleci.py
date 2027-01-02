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
