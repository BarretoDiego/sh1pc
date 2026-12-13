"""Contact sheets and backup-preserving installation of a visually reviewed manifest."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from datetime import datetime,timezone
from tempfile import NamedTemporaryFile
from PIL import Image,ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parent))
from catalog import DATA,QA,entries
from validate import inspect


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sheets():
    labels={f:n for _,n,_,f in entries()}
    labels['MAP_HIDE']='Paper map'
    dst=QA/'sheets';dst.mkdir(exist_ok=True)
    names=sorted(labels)
    for start in range(0,len(names),8):
        canvas=Image.new('RGB',(1080,4*264),(39,42,44));d=ImageDraw.Draw(canvas)
        for i,name in enumerate(names[start:start+8]):
            x,y=i%2*540,i//2*264
            for j in (1,2):
                path=QA/'renders'/f'{name}-{j}.png'
                if path.exists():canvas.paste(Image.open(path).convert('RGB').resize((270,240),Image.Resampling.LANCZOS),(x+(j-1)*270,y))
            d.text((x+9,y+244),f'{name}    {labels[name]}',fill='white')
        canvas.save(dst/f'items-{start//8+1:02}.jpg',quality=92)


def install(manifest):
    records=json.loads(Path(manifest).read_text())
    dest=DATA/'load/ITEM'
    backup=QA/'backups'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    allowed={f for _,_,_,f in entries()}|{'MAP_HIDE'}
    for name,expected in records.items():
        if name not in allowed:raise ValueError(name)
        src=QA/'staging'/f'{name}.glb'
        if sha(src)!=expected:raise ValueError(f'{name}: changed since review')
        inspect(src)
    for name,expected in records.items():
        src=QA/'staging'/f'{name}.glb';dst=dest/src.name
        if dst.exists():
            if sha(dst)==expected:continue
            backup.mkdir(parents=True,exist_ok=True);shutil.copy2(dst,backup/dst.name)
        with NamedTemporaryFile(dir=dest,delete=False) as tmp:
            with src.open('rb') as source:shutil.copyfileobj(source,tmp)
        os.replace(tmp.name,dst)
        if sha(dst)!=expected:raise IOError(dst)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--install',metavar='REVIEWED_JSON');opt=parser.parse_args()
    if opt.install:install(opt.install)
    else:sheets()
