"""Bounded, volatile screen-change sampling while Basalt is deciding a desktop action."""
import threading
import numpy as np
from PIL import Image,ImageChops
import desktop as d
import watchview
def thumbnail(image):
    return image.convert('RGB').resize((320,192),Image.Resampling.BOX)
def changed(a,b):
    # Broad visual changes, including canvas updates with identical UIA nodes.
    diff=ImageChops.difference(a,b)
    hot=np.any(np.asarray(diff)>=34,axis=-1)
    count=int(hot.sum())
    if count>=115:return True
    if count<20:return False
    # Local updates can be much smaller than 0.2% of the full view.
    # Count changed pixels in overlapping 16px tiles, excluding thin caret lines.
    for shift in (0,8):
        tiles=hot[shift:hot.shape[0]-shift,shift:hot.shape[1]-shift]
        blocks=tiles.reshape(tiles.shape[0]//16,16,tiles.shape[1]//16,16)
        if np.any((blocks.sum(axis=(1,3))>=20)&(blocks.any(axis=1).sum(axis=2)>=4)&(blocks.any(axis=3).sum(axis=1)>=3)):return True
    return False
class DuringPlan:
    def __init__(self,engine,j,image):
        self.engine=engine;self.j=j;self.base=thumbnail(image)
        self.box=d.rect(j.hwnd);self.title=d.caption(j.hwnd)
        self.exit=threading.Event();self.dirty=False;self.error=None
        self.thread=threading.Thread(target=self.sample,daemon=True)
    def sample(self):
        try:
            ticks=0
            while not self.exit.wait(.093 if ticks<4 else .18 if ticks<12 else .32):
                ticks+=1
                img,box=watchview.frame(self.engine,self.j)
                self.j.sample_count=getattr(self.j,'sample_count',0)+1
                if self.check(img,box):
                    self.dirty=True
                    return
        except Exception as ex:self.error=ex
    def check(self,img,box):
        return (self.dirty or box!=self.box or d.caption(self.j.hwnd)!=self.title or
                changed(self.base,thumbnail(img)))
    def __enter__(self):
        self.thread.start()
        return self
    def __exit__(self,kind,exc,tb):
        self.exit.set();self.thread.join()
        if kind is None and self.error:raise self.error

