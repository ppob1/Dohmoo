"""Read-only, versioned projection of the assistant's own completed text turns.
Used only on a native writer conflict before DSH accepted the new turn.
No reading from other chats, changes to DSH storage, or lock replacement.
"""
import json,subprocess,re
import dshsession
from desktop import Halt
_BUSY='DSH 网页正在使用此会话，暂时无法安全接续。可稍后重试或说“新建 DSH 会话”。'
_ZSTD="""const z=require('node:zlib'),fs=require('node:fs');
process.stdout.write(z.zstdDecompressSync(fs.readFileSync(0),{maxOutputLength:16*1024*1024}));"""

def _plain(content):
    if not isinstance(content,list):raise ValueError
    return ' '.join(x['text'] for x in content if x.get('type')=='text' and isinstance(x.get('text'),str)).strip()

def _turns(lines,sid):
    from frontdesk import _PRIVATE
    stream=iter(lines)
    h=json.loads(next(stream))
    if (h.get('type'),h.get('version'),h.get('id'),h.get('cwd'))!=('session',4,sid,str(dshsession.CWD)):raise ValueError
    rows=[];turn=None
    for line in stream:
        obj=json.loads(line);kind=obj['type']
        if kind=='turn/start':
            if turn is not None:raise ValueError
            turn=obj['data']['turn'];prompt='';reply=''
        elif kind=='user/message' and turn is not None:
            data=obj['data']
            if data.get('role')!='user' or data.get('source',{}).get('kind')!='user':continue
            prompt=_plain(data['content'])
            if prompt.startswith('【哆沐委派】'):
                # Do not re-export nested histories, file contents, or reference material.
                payload=json.loads(prompt[prompt.index('{'):])
                prompt=payload['用户问题']
        elif kind=='assistant/message' and turn is not None:
            msg=obj['data']['message']
            if msg.get('role')=='assistant':reply=_plain(msg.get('content'))
        elif kind=='turn/end':
            if turn is None or obj['data']['turn']!=turn:raise ValueError
            if prompt and reply and obj['data'].get('reason',{}).get('kind')=='completed':
                rows.append([prompt,reply])
            turn=None
    if turn is not None or not rows:raise ValueError
    safe=[]
    for pair in rows[-4:]:
        both=' '.join(pair)
        if _PRIVATE.search(both) or re.search(r'私密|机密|不共享|不转交|不要同步|password|api[_ -]?key|<system-reminder>|手机号|个人隐私|用户凭据',both,re.I):
            raise Halt('网页端历史可能涉及隐私，没有复制或新建会话。')
        safe.append([pair[0][:160],pair[1][:175]])
    return safe

def recent(j,sid,node,ephemeral):
    j.check(False)
    try:
        if not sid or dshsession.current(ephemeral)!=sid:raise ValueError
        p=dshsession._log(sid)
        stat=p.stat()
        if stat.st_size>4*1024*1024:raise ValueError
        with p.open('rb') as f:compressed=f.read(4*1024*1024+1)
        if len(compressed)!=stat.st_size:raise ValueError
        raw=subprocess.run([node,'-e',_ZSTD],input=compressed,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            check=True,timeout=2,creationflags=subprocess.CREATE_NO_WINDOW).stdout
        rows=_turns(raw.splitlines(),sid)
        j.check(False)
        if stat.st_mtime_ns!=p.stat().st_mtime_ns or dshsession.current(ephemeral)!=sid:raise ValueError
        return rows
    except (StopIteration,ValueError,TypeError,AttributeError,KeyError,OSError,subprocess.SubprocessError,RecursionError) as ex:
        raise Halt(_BUSY) from ex
