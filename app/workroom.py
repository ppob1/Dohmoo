"""Project inputs are the explicitly named local folder, never a desktop crawl."""
import csv,io,json,re,hashlib,math,os,stat
from pathlib import Path
import desktop as d
from desktop import Halt
BASE=d.ROOT/'自主项目'
def regular(p):
    return not (p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
def scope(name):
    if not re.fullmatch(r'[\w-]{1,28}',name) or Path(name).is_reserved():raise Halt('项目名请只用中英文、数字或短横线。')
    for p in (BASE,BASE/'输入',BASE/'输入'/name):
        if not p.is_dir() or not regular(p):raise Halt('请把项目素材放进 自主项目/输入/'+name+' 文件夹。')
    return p
def sha(b):return hashlib.sha256(b).hexdigest()
def atom(x):
    if x is None or type(x) in (str,int,bool):return x
    if type(x)==float and math.isfinite(x):return x
    if isinstance(x,(dict,list)):return json.dumps(x,ensure_ascii=False)
    raise ValueError('无效数字')
def table(raw,ext):
    text=raw.decode('utf-8-sig')
    if ext=='.jsonl':
        records=[json.loads(r) for r in text.splitlines() if r.strip()]
        if not records or any(not isinstance(r,dict) for r in records):raise ValueError('需逐行对象')
        names=list(dict.fromkeys(k for r in records for k in r))
        if len(names)>48 or len(records)>3000:raise ValueError('超过表格范围')
        values=[[atom(r.get(n)) for n in names] for r in records]
    else:
        it=csv.reader(io.StringIO(text),delimiter='\t' if ext=='.tsv' else ',')
        names=next(it,[]);values=[]
        for row in it:
            if not row:continue
            if len(row)!=len(names) or len(values)>=3000:raise ValueError('数据行长度不一致或行数超限')
            values.append(row)
    if not 1<=len(names)<=48 or len(set(k.casefold() for k in names))!=len(names) or any(not k.strip() or len(k)>90 or '\x00' in k for k in names):raise ValueError('表头重复、空缺或过长')
    if not values:raise ValueError('表内无数据')
    return [names,*values]
class Room:
    def __init__(self,name):
        self.name=name;self.folder=scope(name)
        fs=sorted(p for p in self.folder.iterdir() if p.suffix.lower() in ('.txt','.md','.csv','.tsv','.jsonl','.png','.jpg','.jpeg') and regular(p) and p.is_file())
        if not 1<=len(fs)<=16 or any(p.stat().st_size>4_000_000 for p in fs) or sum(p.stat().st_size for p in fs)>12_000_000:raise Halt('请放入 1 到 16 份输入，每份不超过 4 MB，合计不超过 12 MB。')
        self.files={f'f{n}':p for n,p in enumerate(fs,1)}
        self.index={k:[p.name,sha(p.read_bytes())] for k,p in self.files.items()}
    def check(self):
        if scope(self.name)!=self.folder or Room(self.name).index!=self.index:raise Halt('项目输入已变，原结果未交付。')
    def raw(self,key):
        if key not in self.files:raise ValueError('没有该文件编号')
        p=self.files[key]
        if not regular(p) or scope(self.name)!=self.folder or p.stat().st_size>4_000_000:raise Halt('输入已变')
        b=p.read_bytes()
        if sha(b)!=self.index[key][1]:raise Halt('输入已变')
        return b,p.suffix.lower()
    def read(self,key):
        b,ext=self.raw(key)
        if ext in ('.csv','.tsv','.jsonl'):return table(b,ext)
        if ext in ('.txt','.md'):return b.decode('utf-8-sig')
        from PIL import Image
        im=Image.open(io.BytesIO(b))
        if im.width*im.height>12_000_000 or im.format not in ('PNG','JPEG'):raise ValueError('图片过大或格式错误')
        return im.convert('RGB')
