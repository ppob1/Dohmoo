"""Dedicated CPU worker for two installed Mandarin voices. stdin/out only, no audio files."""
import os,sys,time,json,struct
os.environ.update(CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false')
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from dohmoo_config import path as config_path
sys.path.insert(0,str(config_path('tts_packages','runtime/kokoro')))
def main():
    channel=sys.stdout.buffer
    sys.stdout=sys.stderr
    import torch,jieba
    from kokoro import KModel,KPipeline
    torch.set_num_threads(8)
    torch.set_num_interop_threads(1)
    root=str(config_path('tts_model','models/Kokoro-82M-v1.1-zh'))+'/'
    repo='hexgrad/Kokoro-82M-v1.1-zh'
    model=KModel(repo_id=repo,config=root+'config.json',model=root+'kokoro-v1_1-zh.pth').eval()
    pipe=KPipeline(lang_code='z',repo_id=repo,model=model,device='cpu')
    jieba.initialize()
    pack={k:pipe.load_voice(root+'voices/'+k+'.pt') for k in ('zm_009','zm_010')}
    channel.write(b'RDY1');channel.flush()
    for line in sys.stdin.buffer:
        try:
            name,text,speed=json.loads(line)
            if name not in pack or len(text)>250:raise ValueError
            with torch.inference_mode():
                pieces=[part.audio for part in pipe(text,voice=pack[name],speed=speed) if part.audio is not None]
                payload=torch.cat(pieces).float().contiguous().numpy().tobytes()
        except Exception:payload=b''
        channel.write(struct.pack('<I',len(payload)));channel.write(payload);channel.flush()
if __name__=='__main__':main()
