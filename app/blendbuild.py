"""Blender-only worker. Geometry data never supplies Python code or paths."""
import bpy,bmesh,json,sys,shutil
from mathutils import Vector
from pathlib import Path
def make(i,p):
    kind,x,y,z,cx,cy,cz=p
    bm=bmesh.new()
    try:
        if kind=='box':
            bmesh.ops.create_cube(bm,size=1)
            for v in bm.verts:v.co=(v.co.x*x/1000,v.co.y*y/1000,v.co.z*z/1000)
        elif kind=='cylinder' and x==y:
            bmesh.ops.create_cone(bm,cap_ends=True,segments=64,radius1=x/2000,radius2=y/2000,depth=z/1000)
        else:raise ValueError('shape')
        mesh=bpy.data.meshes.new('Part-%02d'%i)
        bm.normal_update();bm.to_mesh(mesh)
    finally:bm.free()
    if mesh.validate():raise ValueError('damaged mesh')
    obj=bpy.data.objects.new(mesh.name,mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location=(cx/1000,cy/1000,cz/1000);obj['kind']=kind
    mat=bpy.data.materials.get(kind) or bpy.data.materials.new(kind)
    mat.diffuse_color=(.08,.20,.33,1) if kind=='box' else (.63,.72,.79,1)
    mesh.materials.append(mat)
def main():
    if not bpy.app.background or bpy.data.filepath or bpy.context.preferences.filepaths.use_scripts_auto_execute or not {'--factory-startup','--disable-autoexec'}.issubset(sys.argv):raise RuntimeError('factory background only')
    folder=Path(sys.argv[sys.argv.index('--')+1])
    parts=json.loads((folder/'parts.json').read_text(encoding='utf8'))
    if not 1<=len(parts)<=32:raise ValueError('part count')
    out=folder/'out';out.mkdir()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene;scene.unit_settings.system='METRIC';scene.unit_settings.length_unit='MILLIMETERS'
    for i,p in enumerate(parts,1):make(i,p)
    bpy.context.view_layer.update()
    objects=list(scene.objects)
    center=sum((o.location for o in objects),Vector())/len(objects)
    extent=max((o.location-center).length+o.dimensions.length for o in objects)
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            space=area.spaces.active
            space.region_3d.view_location=center;space.region_3d.view_distance=extent*1.65
            space.clip_start=.0001;space.shading.color_type='MATERIAL'
    path=str(out/'assembly.blend')
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path,load_ui=False,use_scripts=False)
    bpy.context.view_layer.update()
    objects=sorted(bpy.context.scene.objects,key=lambda ob:ob.name)
    if len(objects)!=len(parts):raise ValueError('object count')
    graph=bpy.context.evaluated_depsgraph_get()
    result=dict(version=bpy.app.version_string,measurements=[],audit=[],reopened=True)
    for ob in objects:
        ev=ob.evaluated_get(graph)
        axes=list(zip(*[ev.matrix_world@Vector(v) for v in ev.bound_box]))
        dims=[(max(a)-min(a))*1000 for a in axes]
        center=[(max(a)+min(a))*500 for a in axes]
        result['measurements'].append([ob['kind']]+[round(v,6) for v in dims+center])
    scripts=Path.home()/'.codex/skills/blender-expert/scripts'
    if scripts.is_dir():
        sys.path.insert(0,str(scripts))
        import bx_audit,bx_review
        for ob in objects:
            audit=bx_audit.audit(ob)
            if any(audit.get(k) for k in ('non_manifold_edges','loose_verts','zero_area_faces','duplicate_verts','flipped_faces','self_intersections')):raise ValueError('topology')
            result['audit'].append(bx_audit.verdict(audit,deforming=False))
        if '--preview' in sys.argv:
            sheet=bx_review.review(objects,str(folder/'views'),views=('front','threequarter'),modes=('matcap',),res=420)
            shutil.copyfile(sheet,out/'review.png')
    (out/'audit.json').write_text(json.dumps(result,allow_nan=False),encoding='utf8')
    print('RESULT',json.dumps(result))
if __name__=='__main__':main()

