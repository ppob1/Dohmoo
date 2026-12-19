"""Optional model import. Never fetch during normal application startup."""
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
import tarfile, hashlib, shutil, os
from dohmoo_config import MINI, ROOT
NAME='sherpa-onnx-paraformer-zh-small-2024-03-09'
BASE='https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/'
VAD='silero_vad.onnx'
HASH={VAD:'9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6',
 NAME+'.tar.bz2':'da92b3db5218c5be53aad53e57d1b6e63e7fc98a0e054fbdd6dbe18e9c6b1450'.lower(),
 NAME+'/model.int8.onnx':'3ef6c19369b912f7caf3cef8e545c5ccd1a33d9d7ec792a46668dc41c4b229ec',
 NAME+'/tokens.txt':'4b2d964e18b9cf139b473003b6698fb2ed9a2a5ec55b93daa677b28f578897aa'}
def verify(p,key):
    with p.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=HASH[key]:raise ValueError('SHA256 不符，停止导入 '+key)
def install(archive,vad,folder):
    verify(archive,NAME+'.tar.bz2');verify(vad,VAD)
    folder.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=folder) as t:
        tmp=Path(t)
        shutil.copyfile(vad,tmp/VAD)
        with tarfile.open(archive,'r:bz2') as data:
            (tmp/NAME).mkdir()
            for key in (NAME+'/model.int8.onnx',NAME+'/tokens.txt'):
                member=data.getmember(key)
                if not member.isfile():raise ValueError(key)
                with data.extractfile(member) as f,(tmp/key).open('wb') as target:shutil.copyfileobj(f,target)
                verify(tmp/key,key)
        files=[VAD,NAME+'/model.int8.onnx',NAME+'/tokens.txt']
        for key in files:
            if (folder/key).exists():verify(folder/key,key)
        (folder/NAME).mkdir(exist_ok=True)
        for key in files:
            if not (folder/key).exists():(tmp/key).rename(folder/key)
def main():
    archive=NAME+'.tar.bz2'
    if all((MINI/k).is_file() for k in (VAD,NAME+'/model.int8.onnx',NAME+'/tokens.txt')):
        print('已检测到语音模型。如需更换，请修改 local.json 的 voice。');return
    with TemporaryDirectory() as t:
        paths=[]
        for file in [archive,VAD]:
            p=ROOT/file
            if not p.is_file():
                print('可从 sherpa-onnx 项目取得以下模型。请先核对上游的使用条款。',BASE+file)
                if input('联网获取此文件？[y/N] ').lower().strip()!='y':raise SystemExit('已取消。也可手动将两个文件放在 Start.cmd 旁。')
                p=Path(t)/file
                with urlopen(BASE+file,timeout=120) as r,p.open('wb') as o:shutil.copyfileobj(r,o)
            paths.append(p)
        install(*paths,MINI)
    print('已校验并导入中文语音模型。退出并重新打开哆沐即可使用。')


