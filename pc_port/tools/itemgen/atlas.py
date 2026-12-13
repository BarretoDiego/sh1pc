"""Create original colour, microsurface normal and metallic/roughness PNG atlases."""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageColor
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from catalog import QA, entries
from finishes import FINISH

FONTS = Path('/System/Library/Fonts/Supplemental')
LABELS = {
 '20':('FIRST AID','EMERGENCY DRESSING','STERILE SUPPLIES'),
 '21':('HEALTH DRINK','NUTRITIONAL TONIC','ORAL SOLUTION'),
 '22':('AMPOULE','ANALGESIC','SINGLE DOSE'),
 '60':('HCl','HYDROCHLORIC ACID','HANDLE WITH CARE'),
 '65':('MINERAL','SPRING WATER','PURE WATER'), '66':('MINERAL','SPRING WATER','PURE WATER'),
 '6B':('BLOOD','ALCHEMILLA HOSPITAL','200 mL'), '6C':('ALCOHOL','DISINFECTING SOLUTION','EXTERNAL USE'),
 'C0':('HANDGUN','PISTOL AMMUNITION','15 CARTRIDGES'),
 'C1':('HUNTING RIFLE','SPORTING AMMUNITION','6 CARTRIDGES'),
 'C2':('SHOT SHELLS','FIELD LOAD','6 SHELLS'),
 '46':('CLASSROOM','',''), '47':('K. GORDON','',''), '4C':('GREEN LION','ANTIQUES',''),
 '70':('3','',''), 'E0':('FLASHLIGHT','POCKET LIGHT',''), 'E1':('FM • AM','POCKET RADIO',''),
 'E2':('GASOLINE','FLAMMABLE','KEEP CLOSED'),
}
PLATES={'67':('HATTER','turquoise'),'68':('CAT','ochre'),'69':('QUEEN','cherry'),'6A':('TURTLE','blue')}


def lettering(d, text, y, size, color, font='Arial Narrow Bold.ttf', width=430):
    if not text: return
    path = FONTS/font
    while size>9:
        f=ImageFont.truetype(str(path),size)
        if d.textlength(text,font=f)<width: break
        size-=2
    d.text((256,y),text,font=f,anchor='mm',fill=color)


def artwork(code):
    bg,ink = ('#ddd1af','#4b4332')
    if code in ('C0','C1','C2'):
        bg,ink={'C0':('#963c36','#eee1b7'),'C1':('#596433','#e4ddb0'),'C2':('#9f7c9e','#453747')}[code]
    if code in ('4C','70','47','46'):
        bg,ink={'4C':('#356657','#dfd4ad'),'70':('#77a6a1','#2c433f'),'47':('#979991','#363833'),'46':('#c4a14f','#332a20')}[code]
    if code in PLATES: bg,ink=FINISH[PLATES[code][1]][0],'#ead69b'
    if code in ('61','62','7A','7F'):
        bg,ink={'61':('#ac7d3b','#65502e'),'62':('#a7aaa3','#535d5b'),'7A':('#66715f','#384237'),'7F':('#954836','#542f27')}[code]
    im=Image.new('RGB',(512,512),bg); d=ImageDraw.Draw(im)
    line=lambda pts,w=6: d.line(pts,fill=ink,width=w,joint='curve')
    if code in ('53','54','71','MAP'):
        if code=='MAP':
            d.rectangle((28,28,484,484),outline=ink,width=3)
            for x in range(12,520,56):
                for y in range(98,500,43):
                    d.rectangle((x,y,x+39,y+27),fill='#b4b9a1',outline='#92977d',width=2)
            for j in range(3):
                pts=[(0,155+96*j),(165,175+96*j),(345,153+96*j),(511,192+96*j)]
                d.line(pts,fill='#887c61',width=12); d.line(pts,fill='#f4e8bb',width=7)
            d.line([(430,110),(370,190),(421,252),(388,344),(405,511)],fill='#96afaf',width=16)
            lettering(d,'SILENT HILL',55,51,ink,'Times New Roman Bold.ttf')
            lettering(d,'STREET MAP',88,20,ink)
        elif code=='71':
            lettering(d,'INDIAN RUNNER',92,53,ink,'Courier New Bold.ttf')
            lettering(d,'CASH RECEIPT',153,31,ink,'Courier New.ttf')
            line([(64,191),(448,191)],2)
            for i,t in enumerate(('08 / 20','SALE         1','TOTAL      PAID','THANK YOU')):
                lettering(d,t,230+i*52,28,ink,'Courier New.ttf')
        else:
            for i in range(7): d.line([(15,116+52*i),(499,110+52*i)],fill='#b9b9ad',width=2)
            for x in range(31,500,42): d.ellipse((x,12,x+12,26),fill='#736b61')
            lettering(d,'To school' if code=='53' else 'Doghouse',215,78,'#5e5353','Bradley Hand Bold.ttf')
            if code=='54': lettering(d,'Levin St.',318,61,'#58556c','Bradley Hand Bold.ttf')
        return im
    if code=='55':
        d.rectangle((0,0,512,512),fill='#c6b756')
        d.ellipse((316,174,422,330),outline='#322e21',width=18); line([(80,248),(324,248)],17)
        line([(94,247),(94,279),(113,279),(113,247),(135,247),(135,271)],12)
    elif code in PLATES:
        d.rounded_rectangle((18,18,494,494),18,outline=ink,width=5)
        if code=='67':
            d.polygon([(128,175),(350,144),(321,302),(186,320)],fill=ink)
            line([(110,328),(169,323),(338,292),(383,281)],18)
            line([(179,275),(326,251)],12)
        if code=='68':
            d.polygon([(121,269),(124,135),(199,189),(301,186),(385,129),(379,272),(319,343),(191,343)],fill=ink)
            for x in (195,305): d.ellipse((x-14,216,x+13,235),fill=bg)
            d.arc((168,218,345,318),0,180,fill=bg,width=8)
        if code=='69':
            d.polygon([(110,153),(197,223),(257,126),(315,224),(400,156),(358,322),(156,322)],fill=ink)
            line([(156,339),(359,339)],10)
            d.polygon([(256,283),(224,252),(235,235),(256,242),(277,235),(289,252)],fill=bg)
        if code=='6A':
            d.ellipse((137,185,335,311),fill=ink); d.ellipse((318,199,382,255),fill=ink)
            for x in (166,290):
                for y in (173,284): d.ellipse((x,y,x+30,y+42),fill=ink)
            for x in (193,244,290): d.arc((x-40,204,x+36,297),260,92,fill=bg,width=5)
        lettering(d,PLATES[code][0],397,35,ink,'Times New Roman Bold.ttf')
    elif code in ('61','62','7A','7F'):
        for rad in (218,201,179): d.ellipse((256-rad,256-rad,256+rad,256+rad),outline=ink,width=4)
        if code=='7F':
            d.arc((94,90,417,419),18,355,fill=ink,width=31)
            d.polygon([(413,247),(442,270),(408,301),(396,275)],fill=ink)
            d.ellipse((411,259,418,266),fill=bg)
        else:
            for i in range(12):
                a=i*math.pi/6; line([(256+151*math.sin(a),256+151*math.cos(a)),(256+172*math.sin(a),256+172*math.cos(a))],7)
            if code!='7A':
                line([(177,369),(177,216),(256,124),(335,216),(335,369),(177,369)],9)
                d.ellipse((207,209,305,307),outline=ink,width=6)
            line([(209,232),(256,258),(283,207)],7)
    else:
        title,sub,small=LABELS.get(code,(code,'',''))
        d.rounded_rectangle((18,19,494,493),14,outline=ink,width=5)
        d.rectangle((31,33,481,479),outline=ink,width=2)
        if code in ('20','6B'):
            d.rectangle((236,66,276,170),fill='#8d3b32');d.rectangle((205,98,307,137),fill='#8d3b32')
        elif code in ('C0','C1','C2'):
            d.polygon([(170,120),(256,61),(342,120),(256,174)],outline=ink,width=6)
            for j in range(3): line([(219+j*25,126),(236+j*25,102)],5)
        elif sub:
            d.ellipse((230,75,282,128),outline=ink,width=4)
            line([(242,101),(270,101)],3)
        lettering(d,title,251,120 if not sub else 77,ink,'Times New Roman Bold.ttf',width=300 if code in ('21','22','60','65','66','6C') else 430)
        lettering(d,sub,332,31,ink)
        if small:
            line([(90,380),(422,380)],3)
            lettering(d,small,421,22,ink,'Courier New Bold.ttf')
    return im


def generate(code):
    target=QA/'atlases'/code
    target.mkdir(parents=True,exist_ok=True)
    rng=np.random.default_rng(sum(map(ord,code)))
    color=Image.new('RGB',(1024,1024)); orm=Image.new('RGB',color.size,(255,165,0))
    normal=Image.new('RGB',color.size,(128,128,255))
    def grain(w,h,kind):
        y,x=np.mgrid[:h,:w]
        cloud=np.array(Image.fromarray(rng.integers(0,256,(max(3,h//20),max(3,w//20)),dtype='u1')).resize((w,h), Image.Resampling.BICUBIC),float)/255-.5
        noise=rng.normal(0,1,(h,w))
        if kind=='wood': return 8*np.sin(x*.13+3*cloud+np.sin(y*.014))+15*cloud+noise*2
        if kind=='metal': return 5*cloud+noise*2+rng.normal(0,2,(h,1))
        return (21 if kind in ('stone','oxide') else 9)*cloud+(3.5 if kind in ('paper','oxide') else 2)*noise
    def region(rgb, x,y,metal,rough,kind):
        base=np.asarray(rgb,dtype=float)
        h,w=base.shape[:2]; n=grain(w,h,kind)
        tile=np.uint8((base+n[:,:,None]).clip(0,255)); color.paste(Image.fromarray(tile),(x,y))
        dy,dx=np.gradient(n)
        norm=np.stack([128-dx*.65,128+dy*.65,np.full_like(dx,254)],axis=-1)
        normal.paste(Image.fromarray(norm.clip(0,255).astype('u1')),(x,y))
        channels=np.stack([np.full_like(n,255),rough*255+n,np.full_like(n,metal*255)],axis=-1)
        orm.paste(Image.fromarray(channels.clip(0,255).astype('u1')),(x,y))
    for i,(hexcolor,metal,rough,kind) in enumerate(FINISH.values()):
        region(Image.new('RGB',(128,128),hexcolor),(i%8)*128,(i//8)*128,metal,rough,kind)
    metal=.65 if code in ('61','62','7F') else .02
    region(artwork(code),0,512,metal,.50 if metal else .68,'paper' if not metal else 'metal')
    for fname,img in [('color',color),('normal',normal),('orm',orm)]:
        img.save(target/(fname+'.png'),compress_level=2)


if __name__=='__main__':
    for code in sys.argv[1:] or sorted({row[3][3:] for row in entries()}|{'MAP'}): generate(code)
