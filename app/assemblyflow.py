"""Excel assembly project. Fixed deliverables, learned column mapping, replayable checks."""
import io,json,math,shutil,time
from PIL import Image
import desktop as d,flows,blenddesk,sheetview,projectstate,fieldmemory,officebom,drawpack
from projectstate import Rebuild
MODEL=['assembly.blend','audit.json','review.png']
def verify_model(data,parts):
    try:
        r=json.loads(data['audit.json'])
        if r['reopened'] is not True or len(r['measurements'])!=len(parts) or len(r['audit'])!=len(parts):raise Rebuild('几何检查不完整')
        for old,new in zip(parts,r['measurements']):
            if len(new)!=7 or old[0]!=new[0] or not all(math.isclose(x,y,abs_tol=.002) for x,y in zip(old[1:],new[1:])):raise Rebuild('几何偏差')
        with Image.open(io.BytesIO(data['review.png'])) as im:im.verify()
    except (KeyError,IndexError,ValueError,TypeError,OSError) as ex:raise Rebuild('模型核验记录不可读') from ex
def run(engine,j,s):
    resume='继续' in s
    if flows.exe(j.hwnd)!='excel.exe':raise d.Halt('请先在 Excel 中选中带表头的七列零件数据。')
    if not blenddesk.BLENDER.is_file():raise d.Halt('本机未找到 Blender。')
    j.strict_visual=True;j.preview_model=True
    src=sheetview.snapshot(j);data=src[2]
    if not 2<=len(data)<=33 or len(data[0])!=7:raise d.Halt('请选中七列，包含表头和 1 至 32 个零件。')
    image,box=engine.screen(j)
    parts,fields=blenddesk.interpret(engine,j,data,image)
    if d.rect(j.hwnd)!=box or sheetview.snapshot(j)!=src:raise d.Halt('原选区已变化，未执行。')
    ps=projectstate.Stages(engine,j,[src,parts],d.ROOT/'装配交付',resume)
    def build(folder):
        (folder/'parts.json').write_text(json.dumps(parts,allow_nan=False),encoding='utf8')
        blenddesk.process(j,folder)
        for name in MODEL:
            f=folder/'out'/name
            if not f.is_file():raise Rebuild('模型文件缺失')
            shutil.copyfile(f,folder/name)
    files={};steps={}
    for name,names,make,check in (
        ('Blender',MODEL,build,verify_model),
        ('Excel',['零件明细.xlsx'],lambda folder:officebom.export(j,folder,parts),officebom.verify),
        ('PDF',['装配核对图.pdf'],lambda folder:drawpack.export(j,folder,parts),drawpack.verify)):
        engine.ui.status(j,'装配项目 · '+name,f'第 {len(steps)+1} / 3 项 · 按开始时选区生成并核对')
        start=time.monotonic()
        files.update(ps.stage(name,names,make,lambda content:check(content,parts)))
        steps[name]=round(time.monotonic()-start,3)
    csv=['形状,长度(mm),宽度(mm),高度(mm),中心X(mm),中心Y(mm),中心Z(mm)']
    for k,*dims in parts:csv.append(('长方体' if k=='box' else '圆柱')+','+','.join(map(str,dims)))
    files['项目输入.csv']='\r\n'.join(csv).encode('utf-8-sig')
    info={'零件数':len(parts),'规格数':len(officebom.rows(parts)),'理想体积_cm3':officebom.volume(parts),'阶段秒数':steps,
          '复用列定义':getattr(j,'reused_fields',False),'恢复阶段':ps.hits,'重建阶段':ps.fixes,
          '范围':'按开始时的选区生成，仅核对概念外形和位置。未检验碰撞、连接、强度和公差。','SHA256':{n:projectstate.digest(x) for n,x in files.items()}}
    files['项目清单.json']=json.dumps(info,ensure_ascii=False,indent=2).encode()
    j.project_dir=ps.deliver(files)
    fieldmemory.commit(engine,j,fields)
    return f'已核对 {len(parts)} 件，生成模型、明细和装配核对图。\n{j.project_dir}'

