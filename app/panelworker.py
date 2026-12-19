"""Blender 5.2, isolated factory scene. Consumes validated panel data only."""
import bpy,sys,json,math
from pathlib import Path
from mathutils import Vector
folder=Path(sys.argv[sys.argv.index('--')+1])
parts=json.loads((folder/'scene.json').read_bytes())
assert bpy.app.version[:2]>=(5,0) and 1<=len(parts)<=22
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.unit_settings.system='METRIC';scene.unit_settings.length_unit='MILLIMETERS'
scene.render.engine='BLENDER_WORKBENCH'
scene.render.resolution_x=1080;scene.render.resolution_y=720;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.view_settings.view_transform='Standard'
scene.display.render_aa='16'
shade=scene.display.shading;shade.light='STUDIO';shade.color_type='MATERIAL'
shade.show_cavity=True;shade.cavity_type='BOTH';shade.show_specular_highlight=True
shade.show_object_outline=False
world=bpy.data.worlds.new('Studio');world.color=(.84,.87,.91);scene.world=world
shade.background_type='WORLD'
def linear(c):
 x=c/255
 return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
for name,w,h,z,cx,cy,cz,b,col in parts:
 bpy.ops.mesh.primitive_cube_add(size=1,location=(cx/1000,cy/1000,cz/1000))
 ob=bpy.context.object;ob.name=name
 ob.dimensions=Vector((w,h,z))*.001
 bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
 m=bpy.data.materials.new(name);m.diffuse_color=tuple(linear(int(col[k:k+2],16)) for k in (0,2,4))+(1,)
 m.roughness=.44;m.use_nodes=True
 m.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=m.diffuse_color
 ob.data.materials.append(m)
 if b:
  bevel=ob.modifiers.new('Edge radius','BEVEL');bevel.width=b/1000;bevel.segments=5;bevel.limit_method='ANGLE';bevel.harden_normals=True
  normal=ob.modifiers.new('Weighted normals','WEIGHTED_NORMAL');normal.keep_sharp=True
bpy.context.view_layer.update()
corners=[obj.matrix_world@Vector(c) for obj in scene.objects for c in obj.bound_box]
center=Vector([(min(v[i] for v in corners)+max(v[i] for v in corners))/2 for i in range(3)])
camera=bpy.data.cameras.new('Overview');camera.type='ORTHO'
cam=bpy.data.objects.new('Overview',camera);scene.collection.objects.link(cam);scene.camera=cam
cam.location=center+Vector((.76,-1.6,.86)).normalized()*6
cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
bpy.context.view_layer.update()
local=[cam.matrix_world.inverted()@v for v in corners]
camera.ortho_scale=2.44*max(max(abs(v.x),abs(v.y)*1.5) for v in local)
scene.render.filepath='//preview.png'
for area in bpy.context.screen.areas if bpy.context.screen else []:
 if area.type=='VIEW_3D':
  region=area.spaces.active.region_3d
  region.view_location=center;region.view_distance=camera.ortho_scale*1.2;region.view_rotation=cam.rotation_euler.to_quaternion()
  area.spaces.active.shading.color_type='MATERIAL'
bpy.ops.object.select_all(action='DESELECT')
bpy.ops.wm.save_as_mainfile(filepath=str(folder/'model.blend'))
bpy.ops.wm.open_mainfile(filepath=str(folder/'model.blend'),load_ui=False,use_scripts=False)
scene=bpy.context.scene
objects=[o for o in scene.objects if o.type=='MESH']
assert len(objects)==len(parts)
audit={}
skills=Path.home()/'.codex/skills/blender-expert/scripts'
if (skills/'bx_audit.py').is_file():
 sys.path.insert(0,str(skills));import bx_audit,bx_review
for p in parts:
 o=scene.objects[p[0]]
 dims=[round(x*1000,3) for x in [*o.dimensions,*o.location]]
 if max(abs(a-b) for a,b in zip(dims,p[1:7]))>.05:raise ValueError('verification')
 mesh=o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
 mesh.calc_loop_triangles()
 row={'dimensions_center_mm':dims,'triangles':len(mesh.loop_triangles)}
 if 'bx_audit' in sys.modules:
  report=bx_audit.audit(o,evaluated=True)
  for k in ('non_manifold_edges','loose_verts','loose_edges','zero_area_faces'):
   row[k]=report[k];assert not report[k]
 audit[o.name]=row
scene.render.filepath=str(folder/'preview.png');bpy.ops.render.render(write_still=True)
if 'bx_review' in sys.modules:
 bx_review.review(objects,str(folder/'review'),views=('front','right','threequarter','low'),modes=('silhouette','matcap','wire'),res=246)
(folder/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=1),encoding='utf8')
print('CHECKED',json.dumps(audit))

