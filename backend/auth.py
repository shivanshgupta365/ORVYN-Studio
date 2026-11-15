"""Official optional Sign in with ChatGPT. No browser/Codex credentials are read."""
import base64
import hashlib
import json
import os
import secrets
import threading
import time
import uuid
import webbrowser
from urllib.parse import urlencode
import requests
from .core import DATA,Scene

ISSUER='https://auth.openai.com'
TOKEN_URL=ISSUER+'/api/accounts/oauth/token'
RESOURCE='https://api.openai.com/v1'
PLAN_SCOPE='chatgpt.tokens.use.direct'

class ChatGPT:
    def __init__(self):
        self.pending=None;self.lock=threading.RLock();self.catalog=[];self.last_error=None;self.requests_working=False
        self.path=DATA/'chatgpt.dpapi'
        host=DATA/'host-id.json'
        if not host.exists():host.write_text(json.dumps({'id':'urn:uuid:'+str(uuid.uuid4())}))
        self.host=json.loads(host.read_text())['id']
    def read(self):
        if not self.path.exists():return {'accounts':{},'active':None}
        import win32crypt
        return json.loads(win32crypt.CryptUnprotectData(self.path.read_bytes(),None,None,None,0)[1])
    def write(self,data):
        import win32crypt
        encrypted=win32crypt.CryptProtectData(json.dumps(data).encode(),'ORVYN ChatGPT credentials',None,None,None,0)
        temporary=self.path.with_suffix('.tmp');temporary.write_bytes(encrypted);os.replace(temporary,self.path)
    def status(self):
        with self.lock:
            store=self.read();a=store['accounts'].get(store['active'],{})
            return dict(signed_in=bool(a.get('access_token')),plan_usage_authorized=PLAN_SCOPE in a.get('scopes',[]),eligible_model_available=bool(self.catalog),requests_working=self.requests_working,active=store['active'],accounts=[{'id':k,'label':v.get('email','Account')+' · '+k[-8:]} for k,v in store['accounts'].items()],models=self.catalog,error=self.last_error,pending=bool(self.pending))
    def start(self,callback,account=None):
        with self.lock:
            store=self.read();a=store['accounts'].get(account,{}) if account else {}
            verifier=secrets.token_urlsafe(64);state=secrets.token_urlsafe(32);nonce=secrets.token_urlsafe(32)
            client=a.get('client_id','dynamic_agent_client')
            self.pending=dict(state=state,nonce=nonce,verifier=verifier,callback=callback,client=client,subject=a.get('subject'),created=time.time())
            params=dict(client_id=client,ext_agent_host_id=self.host,response_type='code',redirect_uri=callback,scope='openid profile email offline_access resource.invoke chatgpt.tokens.use.direct',resource=RESOURCE,state=state,nonce=nonce,code_challenge_method='S256',code_challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode())
            if client=='dynamic_agent_client':params['agent_name_hint']='ORVYN Studio'
            elif a.get('id_token'):params['id_token_hint']=a['id_token']
            self.last_error=None
            # This runs only after the user explicitly chooses browser sign-in.
            webbrowser.open(ISSUER+'/api/accounts/authorize?'+urlencode(params))
            return {'status':'waiting_for_browser'}
    def callback(self,params):
        with self.lock:
            p=self.pending
            if not p or time.time()-p['created']>600 or not secrets.compare_digest(params.get('state',''),p['state']):raise ValueError('Invalid or expired authorization state')
            self.pending=None
            if params.get('error'):raise ValueError('Authorization was not granted. You can continue offline.')
            client=params.get('client_id',p['client'])
            if not client or client=='dynamic_agent_client' or (p['client']!='dynamic_agent_client' and client!=p['client']):raise ValueError('Registration did not return the expected client identifier')
            if not params.get('code'):raise ValueError('Authorization code missing')
            r=requests.post(TOKEN_URL,data={'grant_type':'authorization_code','client_id':client,'code':params['code'],'code_verifier':p['verifier'],'redirect_uri':p['callback'],'resource':RESOURCE},timeout=30)
            if not r.ok:raise ValueError(f'Authorization exchange failed ({r.status_code}). Start sign-in again.')
            tokens=r.json()
            import jwt
            discovery=requests.get(ISSUER+'/.well-known/openid-configuration',timeout=20);discovery.raise_for_status();doc=discovery.json()
            if doc['issuer']!=ISSUER or not doc['jwks_uri'].startswith(ISSUER+'/'):raise ValueError('Unexpected identity provider metadata')
            signing=jwt.PyJWKClient(doc['jwks_uri']).get_signing_key_from_jwt(tokens['id_token'])
            identity=jwt.decode(tokens['id_token'],signing.key,algorithms=['RS256'],audience=client,issuer=ISSUER,options={'require':['exp','sub','iss','aud','nonce']})
            if not secrets.compare_digest(identity['nonce'],p['nonce']):raise ValueError('Identity nonce mismatch')
            if p['subject'] and identity['sub']!=p['subject']:raise ValueError('Account does not match the selected registration')
            store=self.read();store['accounts'][client]={**tokens,'client_id':client,'subject':identity['sub'],'email':identity.get('email','ChatGPT account'),'scopes':tokens.get('scope','').split(),'expires_at':time.time()+tokens.get('expires_in',3600)};store['active']=client;self.write(store)
            self.catalog=[];self.requests_working=False
    def access(self):
        with self.lock:
            store=self.read();a=store['accounts'].get(store['active'])
            if not a or not a.get('access_token'):raise ValueError('Sign in with ChatGPT first')
            if PLAN_SCOPE not in a.get('scopes',[]):raise ValueError('ChatGPT plan usage has not been authorized')
            if time.time()>a['expires_at']-90:
                r=requests.post(TOKEN_URL,data={'grant_type':'refresh_token','client_id':a['client_id'],'refresh_token':a.get('refresh_token',''),'resource':RESOURCE},timeout=30)
                if not r.ok:raise ValueError('Session refresh failed; sign in again')
                t=r.json();a.update(t);a['expires_at']=time.time()+t.get('expires_in',3600)
                if 'scope' in t:a['scopes']=t['scope'].split()
                self.write(store)
            return a['access_token']
    def models(self):
        r=requests.get(RESOURCE+'/models',headers={'Authorization':'Bearer '+self.access()},timeout=30)
        if not r.ok:raise ValueError(f'Model discovery unavailable ({r.status_code})')
        self.catalog=[{'slug':m['slug'],'display_name':m['display_name']} for m in r.json().get('models',[]) if m.get('visibility')=='list']
        return self.catalog
    def plan(self,script,style,model,consent):
        if not consent:raise ValueError('Explicit consent to send the script is required')
        if model not in [m['slug'] for m in self.models()]:raise ValueError('Selected model is not available for this account')
        instruction='Return only a JSON object with a scenes array. Preserve all story details. Each scene must have id (scene_1 etc), prompt (visual detail), motion, narration, duration (4-10 seconds), seed (integer). Split longer actions into connected shots rather than exceeding ten seconds. Budget narration at about 2.5 words per second. Plan 3-8 scenes. Do not use markdown. Style: '+style
        with requests.post(RESOURCE+'/responses',headers={'Authorization':'Bearer '+self.access()},json={'model':model,'input':[{'role':'developer','content':instruction},{'role':'user','content':script}],'store':False,'stream':True},stream=True,timeout=(20,180)) as r:
            if not r.ok:raise ValueError(f'ChatGPT request failed ({r.status_code}); no local scenes were changed')
            output='';completed=False
            for line in r.iter_lines():
                if not line.startswith(b'data: '):continue
                raw=line[6:]
                if raw==b'[DONE]':continue
                event=json.loads(raw);kind=event.get('type')
                if kind=='response.output_text.delta':output+=event.get('delta','')
                elif kind=='response.completed':completed=True
                elif kind in ('response.failed','response.incomplete','error'):
                    code=event.get('response',{}).get('error',{}).get('code','request_incomplete');self.last_error=code;raise ValueError('ChatGPT: '+code)
            if not completed:raise ValueError('ChatGPT stream ended before completion')
        data=json.loads(output);scenes=[Scene.model_validate(s).model_dump() for s in data['scenes']]
        if not 1<=len(scenes)<=30:raise ValueError('Invalid scene count')
        if any(not 4<=s['duration']<=10 for s in scenes):raise ValueError('The plan contains a shot outside the supported 4–10 second animation range. Request a revised plan; no scenes were changed.')
        self.requests_working=True;return {'scenes':scenes}
    def signout(self):
        with self.lock:
            store=self.read();a=store['accounts'].get(store['active']);revoked=False
            if a:
                if a.get('refresh_token'):
                    try:
                        doc=requests.get(ISSUER+'/.well-known/openid-configuration',timeout=15).json();url=doc['revocation_endpoint']
                        if not url.startswith(ISSUER+'/'):raise ValueError('Unexpected revocation endpoint')
                        r=requests.post(url,data={'token':a['refresh_token'],'token_type_hint':'refresh_token','client_id':a['client_id']},timeout=15);revoked=r.status_code==200
                    except requests.RequestException:pass
                for k in ('access_token','refresh_token','id_token'):a.pop(k,None)
                a['scopes']=[];self.write(store)
            self.catalog=[];self.requests_working=False
            return {'remote_revocation_confirmed':revoked}

chatgpt=ChatGPT()
