"""Private stdio transport for the installed DSH web service. No secrets in output."""
import sys,json,hashlib,re,uuid,http.client,time
from pathlib import Path
from http.cookies import SimpleCookie
sys.path.insert(0,str(Path(__file__).resolve().parent))
from dohmoo_config import RUNTIME
BASE=RUNTIME/'desktop-qwen'
ORIGIN='http://127.0.0.1:3081'
METHODS={'state','events','projections','wait','prompt','cancel','updateQueue','rename'}
class WebStopped(Exception):pass
class Link:
    def __init__(self):
        if hashlib.sha256((BASE/'controller.py').read_bytes()).hexdigest()!='1058e5583304ed53904a0786dec87ee86908d412e00f3911bb47bf229eb74919':
            raise ValueError()
        sys.path.insert(0,str(BASE))
        import controller
        self.process=controller.web_owner()
        if not self.process:raise WebStopped()
        self.controller=controller
        self.conn=http.client.HTTPConnection('127.0.0.1',3081,timeout=5)
        self.last=time.monotonic()
        self.conn.connect()
        if controller.web_owner()!=self.process:raise ValueError()
        # Use exactly the same local bootstrap as the installed launcher.
        data=(controller.LOG/'qwen-web.out.log').read_text(encoding='utf8',errors='replace')
        uri=re.search(r'http://127\.0\.0\.1:3081/(\?token=[A-Za-z0-9_-]+)',data)
        if not uri:raise ValueError()
        self.conn.request('GET','/'+uri[1])
        res=self.conn.getresponse();res.read()
        if res.status not in (200,302,303):raise ValueError()
        jar=SimpleCookie()
        for k,v in res.getheaders():
            if k.lower()=='set-cookie':jar.load(v)
        self.cookie='; '.join(x.key+'='+x.coded_value for x in jar.values())
        if not self.cookie:raise ValueError()
    def call(self,method,req):
        if method not in METHODS:raise ValueError()
        if not self.process.is_running():
            if not self.controller.web_owner():raise WebStopped()
            raise ConnectionError()
        # Node closes idle HTTP sockets. Reconnect before the next request, including a write.
        now=time.monotonic()
        if now-self.last>2.5:self.conn.close()
        self.last=now
        if self.conn.sock is None:
            self.conn.connect()
            if self.controller.web_owner()!=self.process:raise ConnectionError()
        name='session/'+method
        rid=str(uuid.uuid4())
        envelope=dict(type='client-request',method=name,rpcId=rid,payload={'args':{'request':req}})
        headers={'Cookie':self.cookie,'Origin':ORIGIN,'Content-Type':'application/json'}
        self.conn.request('POST','/api/'+name,json.dumps(envelope).encode(),headers)
        res=self.conn.getresponse()
        if res.status!=200:
            self.conn.close()
            return {'fault':'HTTP-'+str(res.status)}
        obj=json.loads(res.read(8388609))
        if obj['type']!='server-response' or obj['rpcId']!=rid:raise ValueError()
        result=obj['result']
        if not result['ok']:
            code=result['error']['code']
            return {'fault':code if re.fullmatch('[a-z0-9./_-]{1,70}',code) else 'rpc'}
        return {'value':compact(method,result['value'])}

def compact(method,value):
    # Keep internal prompts, tool arguments/results and model replay data out of the UI process.
    if method=='wait':return {k:value[k] for k in ('reason','state')}
    if method=='projections' and value:
        keep={'permissions','modelSelection','goal','subagent','title'}
        return {'values':{k:v for k,v in value['values'].items() if k in keep}}
    if method!='events':return value
    out=[]
    for rec in value['records']:
        if rec.get('type')!='event':continue
        e=rec['event'];d=e['data'];kind=e['type']
        if kind=='user/message':
            if d.get('source',{}).get('kind')!='user':continue
            d=dict(role=d['role'],source=d['source'],content=[dict(type='text',text=p['text']) if p['type']=='text' else dict(type='attachment') for p in d['content']])
        elif kind=='assistant/message':
            msg=d['message'];src=msg.get('source') or {}
            d=dict(turn=d['turn'],message=dict(role=msg['role'],source={k:src.get(k) for k in ('kind','model','provider')},content=[dict(type='text',text=p['text']) for p in msg['content'] if p['type']=='text']))
        elif kind=='tool/call':d=dict(name=d.get('name'),callId=d.get('callId'),skill=(json.loads(d['arguments']).get('name') if d.get('name')=='skill' else None))
        elif kind=='tool/result':d=dict(callId=d['message'].get('toolCallId'),ok=not (d.get('error') or d['message'].get('isError')))
        elif kind not in ('turn/start','turn/end'):continue
        out.append(dict(type='event',event=dict(type=kind,time=e['time'],data=d)))
    return dict(records=out)
def serve():
    link=None
    for raw in sys.stdin.buffer:
        try:
            if not link:link=Link()
            result=link.call(*json.loads(raw))
            if 'fault' in result:link=None
        except Exception as ex:
            result={'fault':type(ex).__name__};link=None
        print(json.dumps(result),flush=True)
if __name__=='__main__':serve()
