"""Audit the exported bytes, including per-triangle checks used by pc_modern_mesh.c."""
import json
from pathlib import Path
import struct
import numpy as np


def inspect(path):
    blob=Path(path).read_bytes()
    magic,ver,total,jsz,jtype=struct.unpack_from('<5I',blob)
    assert (magic,ver,total,jtype)==(0x46546c67,2,len(blob),0x4e4f534a) and total<=16*1024*1024
    g=json.loads(blob[20:20+jsz])
    offset=28+jsz
    assert len(g['scenes'])==len(g['nodes'])==len(g['meshes'])==len(g['materials'])==1
    assert g['nodes'][0]['mesh']==0 and g['scenes'][0]['nodes']==[0] and g.get('scene')==0
    assert not any(g.get(k) for k in ('extensionsRequired','animations','skins'))
    mat=g['materials'][0]
    assert mat.get('alphaMode','OPAQUE')=='OPAQUE' and not mat.get('doubleSided',False)
    assert {'baseColorTexture','metallicRoughnessTexture'}<=mat['pbrMetallicRoughness'].keys() and 'normalTexture' in mat
    for im in g['images']:
        view=g['bufferViews'][im['bufferView']]
        start=offset+view.get('byteOffset',0)
        assert im['mimeType']=='image/png' and blob[start:start+8]==b'\x89PNG\r\n\x1a\n'
        assert max(struct.unpack_from('>II',blob,start+16))<=1024
    def accessor(i):
        a=g['accessors'][i];v=g['bufferViews'][a['bufferView']]
        dtype={5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']]
        n={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']]
        sz=np.dtype(dtype).itemsize
        return np.ndarray((a['count'],n),dtype,buffer=blob,offset=offset+v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',n*sz),sz))
    assert len(g['meshes'][0]['primitives'])==1
    p=g['meshes'][0]['primitives'][0]; at=p['attributes']
    ix=accessor(p['indices']).reshape(-1,3)
    pos=accessor(at['POSITION']);uv=accessor(at['TEXCOORD_0'])
    assert ix.max()<min(8192,len(pos)) and len(ix)<=60000 and p.get('mode',4)==4
    assert np.isfinite(pos).all() and np.isfinite(uv).all() and np.isfinite(accessor(at['NORMAL'])).all()
    assert uv.min()>=0 and uv.max()<=1
    pt=pos[ix].astype(float);st=uv[ix].astype(float)
    cross=np.cross(pt[:,1]-pt[:,0],pt[:,2]-pt[:,0])
    a,b=st[:,1]-st[:,0],st[:,2]-st[:,0]
    assert (np.sum(cross**2,axis=1)>1e-30).all(), 'zero area geometry'
    assert (np.abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])>1e-15).all(), 'zero area UV'
    return dict(triangles=len(ix),vertices=len(pos),bytes=total)
