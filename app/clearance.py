"""Generic size checks for axis-aligned fronts. Conservative pre-bevel envelopes, in mm."""
import re
N=r'(\d{1,4}(?:\.\d+)?)'
def constraints(text):
 t=re.sub(r'\s','',text)
 if re.search(r'\d(?:厘米|公分|英寸|米|cm|inch|m(?!m))',t,re.I):return {}
 triple=r'宽'+N+r'(?:毫米|mm)?[，,、]?深'+N+r'(?:毫米|mm)?[，,、]?高'+N
 suffix=N+r'宽[、，,]?'+N+r'深[、，,]?'+N+r'高'
 cross=N+r'[xX×*]'+N+r'[xX×*]'+N
 def parse(s,forms):
  for p in forms:
   x=re.search(p,s)
   if x:return list(map(float,x.groups()))
 split=re.split('净空|放入|容纳',t,maxsplit=1)
 outer=parse(split[0],[triple,'(?:外形|外尺寸|外部尺寸|总尺寸)(?:为|是)?'+cross])
 fit=parse(split[1],[triple,suffix,cross]) if len(split)>1 else None
 n=re.search(r'([一二两三四五六123456])(?:个)?(?:上下排列的)?(?:独立)?(?:开放)?(?:格|层)',t)
 levels=dict(zip('一二两三四五六123456',[1,2,2,3,4,5,6,1,2,3,4,5,6]))
 return dict(outer=outer,fit=fit,levels=levels.get(n[1],1) if n else 1)
def verify(feedback,req):
 dims=feedback['外形毫米'];issues=feedback['问题']
 if req.get('outer') and max(abs(a-b) for a,b in zip(dims,req['outer']))>.05:
  issues.append('外形与要求不符，目标为'+str(req['outer']))
 if not req.get('fit'):return
 w,d,h=req['fit'];boxes=list(feedback['包围盒'].values())
 cx=(min(b[0][0] for b in boxes)+max(b[0][1] for b in boxes))/2
 front=min(b[1][0] for b in boxes)
 blocks=sorted(b[2] for b in boxes if min(b[0][1],cx+w/2)-max(b[0][0],cx-w/2)>.01 and b[1][0]<front+d-.01)
 free=[];z=0
 for low,high in blocks+[(dims[2],dims[2])]:
  if low-z>=h-.01:free.append([z,low])
  z=max(z,high)
 feedback['正面居中通行高度区间']=free
 if w>dims[0]+.01 or d>dims[1]+.01 or len(free)<req['levels']:
  issues.append(f"正面居中分层净空不足，需要{req['levels']}处{w}×{d}×{h}毫米")

