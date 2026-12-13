"""Render local retail references only. Run using python3 -I with numpy and Pillow."""
from pathlib import Path
import re
import struct
import sys
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from sh_disc import Disc
from tim2png import decode_tim

DATA = TOOLS.parent / 'build/gamedata'
QA = DATA / 'itemgen-qa'
DISC = Disc(str(DATA / 'Silent Hill (USA).bin'))


def objects(blob):
    ident, flag, count = struct.unpack_from('<3I', blob)
    if ident != 65 or flag or not 0 < count < 512:
        raise ValueError('invalid TMD')
    for i in range(count):
        vo, nv, _, _, po, nf, _ = struct.unpack_from('<7I', blob, 12 + i*28)
        if nv > 8192 or nf > 100000:
            raise ValueError('invalid TMD counts')
        vertices = np.frombuffer(blob, '<i2', nv*4, 12+vo).reshape(-1,4)[:, :3]
        yield vertices, 12+po, nf


@lru_cache(None)
def texture(bank, row):
    data = DISC.read(f'ITEM/TIM{bank:02}.TIM')
    rgba, w, h, _ = decode_tim(data, row)
    return np.frombuffer(rgba, 'u1').reshape(h,w,4)


def render(name, blob, banks):
    verts, p, count = next(objects(blob))
    matches = banks.get(verts.tobytes(), [])
    bank = next((n for n in matches if n), 2)
    dims = np.ptp(verts.astype(float),axis=0)
    # Show the two broadest axes to make a flat key or note legible.
    axes = np.argsort(dims)[::-1]
    xyz = verts[:,axes].astype(float)
    xyz -= (xyz.max(0)+xyz.min(0))/2
    proj = xyz @ np.array([[.98,-.10,.15],[.04,.94,.26],[-.20,-.31,.95]])
    proj[:,:2] *= 180/max(np.ptp(proj,axis=0)[:2])
    proj[:,:2] += 98
    img = np.full((196,196,3),(37,40,44),dtype='u1')
    depth = np.full((196,196),-np.inf)
    for _ in range(count):
        _,length,_,mode = struct.unpack_from('<4B',blob,p)
        n = 4 if mode&8 else 3
        t = p+4
        ids = np.frombuffer(blob,'<u2',n*2,t+(n*4 if mode&4 else 4))[1::2]
        if mode&4:
            uv = np.array([struct.unpack_from('<2B',blob,t+4*i) for i in range(n)])
            row = struct.unpack_from('<H',blob,t+2)[0]>>6
            page = struct.unpack_from('<H',blob,t+6)[0]&15
            tex = texture({15:0,14:bank,13:7}[page],row)
        for ix in ([(0,1,2),(1,3,2)] if n==4 else [(0,1,2)]):
            tri = proj[ids[list(ix)]]
            a,b,c = tri
            lo = np.maximum(np.floor(tri[:,:2].min(0)).astype(int),0)
            hi = np.minimum(np.ceil(tri[:,:2].max(0)).astype(int)+1,196)
            x,y = np.meshgrid(np.arange(lo[0],hi[0])+.5,np.arange(lo[1],hi[1])+.5)
            det = (b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])
            if abs(det)<1e-8: continue
            v = ((x-a[0])*(c[1]-a[1])-(y-a[1])*(c[0]-a[0]))/det
            w = ((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]))/det
            weights = np.stack([1-v-w,v,w],axis=-1)
            z = weights@tri[:,2]
            region = np.s_[lo[1]:hi[1],lo[0]:hi[0]]
            mask = (weights.min(-1)>=0)&(z>=depth[region])
            if mode&4:
                coords = np.rint(weights@uv[list(ix)]).astype(int)
                rgba = tex[coords[:,:,1].clip(0,tex.shape[0]-1), coords[:,:,0].clip(0,tex.shape[1]-1)]
                mask &= rgba[:,:,3]>0
                img[region][mask] = rgba[:,:,:3][mask]
            else:
                img[region][mask] = list(blob[t:t+3])
            depth[region][mask]=z[mask]
        p += 4+length*4
    path = QA/'references'/f'{name}.png'
    Image.fromarray(img).save(path)
    return path


def sheet(paths, output, columns=6):
    size = 196
    canvas = Image.new('RGB',(columns*size,((len(paths)+columns-1)//columns)*(size+20)),(37,40,44))
    draw = ImageDraw.Draw(canvas)
    for i,p in enumerate(paths):
        x,y = i%columns*size,i//columns*(size+20)
        canvas.paste(Image.open(p).resize((size,size)),(x,y))
        draw.text((x+8,y+size),p.stem,fill='white')
    canvas.save(output)


if __name__=='__main__':
    if not sys.flags.isolated:
        raise SystemExit('use python3 -I')
    (QA/'references').mkdir(parents=True,exist_ok=True)
    banks = {}
    for i,bank in enumerate((0,2,1,3,4,5,6)):
        for verts,_,_ in objects(DISC.read(f'ITEM/IT_{i:03}.TMD')):
            banks.setdefault(verts.tobytes(),[]).append(bank)
    files = [render(Path(f).stem,DISC.read(f),banks) for f in DISC.names('ITEM','UNQ*.TMD') if re.fullmatch(r'ITEM/UNQ[0-9A-F]{2}\.TMD',f)]
    for i in range(0,len(files),24):
        sheet(files[i:i+24],QA/'references'/f'sheet-{i//24+1}.jpg')
