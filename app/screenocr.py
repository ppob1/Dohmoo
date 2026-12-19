"""Local Windows OCR helper. PNG pixels go through anonymous pipes, never a file."""
import subprocess,threading,io,base64,json,queue,time,re
from PIL import Image, ImageOps
import desktop as d,decide
SCRIPT=r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$method=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.IsGenericMethod -and $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'} | Select-Object -First 1
function Resolve-Operation($op,$kind){
    $task=$method.MakeGenericMethod($kind).Invoke($null,@($op))
    $task.GetAwaiter().GetResult()
}
$lang=[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Where-Object {$_.LanguageTag -match '^zh'} | Select-Object -First 1
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
while($line=[Console]::ReadLine()){
    try{
        $mem=[IO.MemoryStream]::new([Convert]::FromBase64String($line))
        $stream=[System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($mem)
        $decoder=Resolve-Operation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap=Resolve-Operation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $res=Resolve-Operation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        $all=foreach($row in $res.Lines){$w=foreach($word in $row.Words){$b=$word.BoundingRect;[object[]]$a=@($word.Text,$b.X,$b.Y,$b.Width,$b.Height);,$a};[pscustomobject]@{words=@($w)}}
        $js=ConvertTo-Json -Compress -Depth 6 -InputObject @($all)
        [Console]::WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($js)))
    }catch{[Console]::WriteLine('!')}
    finally{if($bitmap){$bitmap.Dispose()};if($stream){$stream.Dispose()};if($mem){$mem.Dispose()}}
}
"""
_lock=threading.Lock()
_proc=None
def close():
    global _proc
    p=_proc;_proc=None
    if p and p.poll() is None:
        try:p.kill();p.wait(timeout=.5)
        except OSError:pass
def read(j,image):
    global _proc
    j.check()
    with _lock:
        if not _proc or _proc.poll() is not None:
            import os
            ps=os.path.join(os.environ['SystemRoot'],'System32','WindowsPowerShell','v1.0','powershell.exe')
            _proc=subprocess.Popen([ps,'-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(SCRIPT.encode('utf-16-le')).decode()],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        q=queue.Queue()
        def task(p):
            try:
                buf=io.BytesIO();image.save(buf,'PNG',compress_level=1)
                p.stdin.write(base64.b64encode(buf.getvalue())+b'\n');p.stdin.flush()
                q.put(json.loads(base64.b64decode(p.stdout.readline())))
            except Exception:q.put(None)
        threading.Thread(target=task,args=(_proc,),daemon=True).start()
        end=time.monotonic()+3.2
        try:
            while time.monotonic()<end:
                j.check()
                try:return q.get(timeout=.03) or []
                except queue.Empty:pass
            close();return []
        except Exception:close();raise
import atexit
atexit.register(close)
def labels(data):
    for line in data:
        seq=line['words'];groups=[]
        if seq and isinstance(seq[0],str):seq=[seq]
        if not all(isinstance(w,list) and len(w)==5 for w in seq):continue
        for w in seq:
            if not groups or w[1]-(groups[-1][-1][1]+groups[-1][-1][3])>max(w[4]*1.3,22):
                groups.append([])
            groups[-1].append(w)
        for g in groups:
            text=''.join(w[0] for w in g)
            x=min(w[1] for w in g);y=min(w[2] for w in g)
            r=max(w[1]+w[3] for w in g);b=max(w[2]+w[4] for w in g)
            yield decide.clean(text),(x,y,r,b)
def allowed(goal):
    return bool(2<=len(goal)<=16 and decide.panel(dict(name=goal,role='Button')) and not decide.risky(goal))
def locate(j,img,box,goal):
    if not allowed(goal):return
    scale=min(1,2900/max(img.size))
    view=img.resize((int(img.width*scale),int(img.height*scale))) if scale<1 else img
    hits=[r for text,r in labels(read(j,view)) if text==decide.clean(goal)]
    if not hits:
        scale*=2/3
        view=img.resize((int(img.width*scale),int(img.height*scale)))
        hits=[r for text,r in labels(read(j,view)) if text==decide.clean(goal)]
    if len(hits)!=1:return
    x,y,r,b=[round(z/scale) for z in hits[0]]
    if x<2 or y<2 or r>=img.width-2 or b>=img.height-2 or not 10<=b-y<=110:return
    left,top=max(0,x-36),max(0,y-18)
    crop=img.crop((left,top,min(img.width,r+36),min(img.height,b+18)))
    for factor in (1,1.4,2):
        scaled=crop.resize((round(crop.width*factor),round(crop.height*factor)))
        local=[q for text,q in labels(read(j,scaled)) if text==decide.clean(goal)]
        if len(local)>1:return
        if local:break
    if not local:return
    a,c,u,v=local[0]
    if abs((a+u)/(2*factor)+left-(x+r)/2)>6 or abs((c+v)/(2*factor)+top-(y+b)/2)>6:return
    return dict(cx=box[0]+(x+r)//2,cy=box[1]+(y+b)//2,role='OCR',name=goal,id=0)

