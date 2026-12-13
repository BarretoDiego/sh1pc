"""Blender -b -P build_all.py -- [--only 20,21] [--atlas-python /path/to/python3]"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

import bpy
from mathutils import Vector, Matrix
from math import pi
sys.path.insert(0,str(Path(__file__).resolve().parent))
from catalog import QA, DATA, HERE, entries
from mesh import Model
from keys import key
from equipment import blade, long_tool, sidearm, long_arm
from supplies import bottle, carton, first_aid, flashlight, radio, gasoline, blood_pack, lighter, videotape, camera
from relics import paper,coin,flauros,plate,relic
from validate import inspect


def construct(code,name):
    m=Model()
    if code in ('21','22','60','65','66','6C'): bottle(m,code)
    elif code in ('C0','C1','C2'): carton(m,code)
    elif code in ('40','41','42','43','44','45','46','47','48','49','4A','4B','4C','4D','4E','4F','50','51','52','70','72','74','75'):key(m,code)
    elif code in ('53','54','55','71','MAP'):paper(m,code)
    elif code in ('61','62','7F'):coin(m,code)
    elif code in ('67','68','69','6A','7A'):plate(m,code)
    elif code in ('56','63','73','76','77','79','7B','7C','7D'):relic(m,code)
    elif code in ('80','86','7E'):blade(m,code)
    elif code in ('81','82','83','84','85'):long_tool(m,code)
    elif code in ('A0','A3'):sidearm(m,code)
    elif code in ('A1','A2'):long_arm(m,code)
    else:
        {'20':first_aid,'64':flauros,'6B':blood_pack,'6D':lighter,'6E':videotape,'78':camera,
         'E0':flashlight,'E1':radio,'E2':gasoline}[code](m)
    obj=m.finish(name)
    if code=='MAP':obj.data.transform(Matrix.Rotation(-pi/2,4,'X'))
    return obj


def material(code):
    mat=bpy.data.materials.new('Printed and worn surfaces');mat.use_nodes=True;mat.use_backface_culling=True
    nodes=mat.node_tree.nodes; link=mat.node_tree.links.new
    bs=nodes.get('Principled BSDF')
    def image(name,noncolor=False):
        node=nodes.new('ShaderNodeTexImage')
        node.image=bpy.data.images.load(str(QA/'atlases'/code/(name+'.png')))
        if noncolor:node.image.colorspace_settings.name='Non-Color'
        node.extension='EXTEND'
        return node.outputs['Color']
    link(image('color'),bs.inputs['Base Color'])
    normal=nodes.new('ShaderNodeNormalMap')
    link(image('normal',True),normal.inputs['Color']);link(normal.outputs['Normal'],bs.inputs['Normal'])
    split=nodes.new('ShaderNodeSeparateColor')
    link(image('orm',True),split.inputs[0])
    link(split.outputs['Green'],bs.inputs['Roughness']);link(split.outputs['Blue'],bs.inputs['Metallic'])
    return mat


def render_views(obj,name):
    scene=bpy.context.scene
    scene.render.engine='CYCLES';scene.cycles.samples=6;scene.cycles.use_denoising=True
    scene.render.resolution_x=360;scene.render.resolution_y=320;scene.render.resolution_percentage=100
    scene.render.threads_mode='FIXED';scene.render.threads=4
    scene.world=bpy.data.worlds.new('Softbox studio');scene.world.use_nodes=True
    bg=scene.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value=(.29,.30,.32,1);bg.inputs[1].default_value=.75
    scene.view_settings.view_transform='AgX'
    extent=max(obj.dimensions)
    for i,(pos,size,power) in enumerate([((-2,-3,4),3,290),((3,-2,1),2.5,165),((0,3,3),2,270)]):
        light=bpy.data.lights.new(str(i),'AREA');light.energy=power*extent**2;light.shape='DISK';light.size=size*extent
        ob=bpy.data.objects.new(str(i),light);scene.collection.objects.link(ob)
        ob.location=Vector(pos)*extent;ob.rotation_euler=(-ob.location).to_track_quat('-Z','Y').to_euler()
    data=bpy.data.cameras.new('Inspect');cam=bpy.data.objects.new('Inspect',data);scene.collection.objects.link(cam)
    scene.camera=cam;data.type='ORTHO';data.ortho_scale=extent*1.36
    views=[(.34,-1,.20),(-.62,.90,.32)] if name!='MAP_HIDE' else [(.31,-.40,1),(-.42,.56,1)]
    for i,dir in enumerate(views):
        cam.location=Vector(dir)*extent*3;cam.rotation_euler=(-cam.location).to_track_quat('-Z','Y').to_euler()
        scene.render.filepath=str(QA/'renders'/f'{name}-{i+1}.png');bpy.ops.render.render(write_still=True)


def main():
    opts=argparse.ArgumentParser();opts.add_argument('--only');opts.add_argument('--atlas-python',default=str(QA/'venv/bin/python3'))
    opts.add_argument('--repaint',action='store_true')
    args=opts.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    files={f[3:]:f for _,_,_,f in entries()};files['MAP']='MAP_HIDE'
    codes=args.only.split(',') if args.only else list(dict.fromkeys(['21','20','22','C0','C1','C2','E0','E1','MAP',*files]))
    for d in ('renders','staging','metrics'):(QA/d).mkdir(parents=True,exist_ok=True)
    for code in codes:
        name=files[code]
        if args.repaint or not (QA/'atlases'/code/'orm.png').exists():
            subprocess.run([args.atlas_python,'-I',str(HERE/'atlas.py'),code],check=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        obj=construct(code,name);obj.data.materials.append(material(code))
        obj.select_set(True);bpy.context.view_layer.objects.active=obj
        path=QA/'staging'/(name+'.glb')
        bpy.ops.export_scene.gltf(filepath=str(path),export_format='GLB',use_selection=True,export_animations=False,export_yup=True)
        metrics=inspect(path)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(path))
        meshes=[ob for ob in bpy.context.scene.objects if ob.type=='MESH']
        assert len(meshes)==1
        render_views(meshes[0],name)
        (QA/'metrics'/(name+'.json')).write_text(json.dumps(metrics))
        print(name,metrics,flush=True)


if __name__=='__main__':main()
