#!/usr/bin/env python3
"""Create one CircleCI Github App authorization redirect; encrypt private state URL."""
import os,json,urllib.request,urllib.parse,urllib.error,subprocess,pathlib
TOKEN=os.environ.get('CIRCLECI_ATHAR_TOKEN','')
if not TOKEN: raise SystemExit('Missing token')
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):return None
opener=urllib.request.build_opener(NoRedirect())
def call(path,body=None):
    req=urllib.request.Request('https://circleci.com'+path,method='POST' if body else 'GET',data=json.dumps(body).encode() if body else None,headers={'Authorization':'Bearer '+TOKEN,'Accept':'application/json','Content-Type':'application/json','User-Agent':'Athar project CI integration'})
    try:
        with opener.open(req,timeout=25) as x:return x.status,json.load(x)
    except urllib.error.HTTPError as e:return e.code,{}
    except (OSError,ValueError):return 0,{}
status,me=call('/api/v2/me'); assert status==200 and me.get('login')=='msma8399@gmail.com','Unexpected account'
org='44fea993-9260-479b-b1dc-729081dea1af'
qs=urllib.parse.urlencode({'filter[org_id]':org})
status,conns=call('/api/v3/provider/connections?'+qs); assert status==200,'Cannot verify existing connections'
items=conns.get('data',conns.get('items',[])) if isinstance(conns,dict) else conns
if items: print('Existing connection found; no new setup requested');raise SystemExit(0)
status,resp=call('/api/v3/provider/connections/setup?'+qs,{'type':'vcs','vcs':{'provider':'github_app'},'return_url':'https://app.circleci.com/home'})
print(json.dumps({'setup_http_status':status}))
if status not in (200,201):raise SystemExit(1)
a=resp.get('data',{}).get('attributes',{})
if a.get('next_step')!='redirect':print('Setup requires a different authorized step; no public output');raise SystemExit(1)
url=a.get('url','');u=urllib.parse.urlsplit(url)
if u.scheme!='https' or u.hostname not in ('github.com','api.github.com','app.circleci.com','circleci.com') or not url:raise SystemExit('Unexpected authorization host')
p=pathlib.Path('/tmp/circleci-handoff');p.mkdir(mode=0o700,exist_ok=True)
cert=pathlib.Path(__file__).with_name('handoff-public.crt')
subprocess.run(['openssl','cms','-encrypt','-aes256','-binary','-outform','DER','-out',str(p/'authorize.cms'),str(cert)],input=url.encode(),check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print('Encrypted one-time authorization handoff saved; URL not logged.')
