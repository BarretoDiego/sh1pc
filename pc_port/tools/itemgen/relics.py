"""Paper goods, the hospital puzzle, devotional objects and hand tools."""
from math import pi,sin,cos
from mesh import TAU


def paper(m,c):
    w,h={'MAP':(1.9,1.29),'71':(.88,1.57),'55':(1.62,.95)}.get(c,(1.60,1.20))
    # Both faces follow the same creases, including the cut/torn perimeter.
    nx,nz=26,19; verts=[]
    for side in (-1,1):
        for j in range(nz+1):
            for i in range(nx+1):
                u,v=i/nx,j/nz
                x=(u-.5)*w;z=(v-.5)*h
                fold=.008 if c=='55' else .035
                y=fold*(abs(u*4%2-1)+.48*cos(v*TAU)+.34*sin((v+u)*5))
                if c in ('53','54','71') and j in (0,nz):z+=.011*sin(i*12.13)
                verts.append((x,y+side*.008,z))
    n=(nx+1)*(nz+1); fs=[]
    for side in (0,1):
        for j in range(nz):
            for i in range(nx):
                k=j*(nx+1)+i+side*n
                fs.append((k,k+1,k+nx+2,k+nx+1))
    perimeter=list(range(nx+1))+[j*(nx+1)+nx for j in range(1,nz+1)]+list(range(n-2,n-nx-2,-1))+[j*(nx+1) for j in range(nz-1,0,-1)]
    for i,a in enumerate(perimeter):
        b=perimeter[(i+1)%len(perimeter)]
        fs.append((a,b,b+n,a+n))
    m.piece(verts,fs,'paper' if c!='55' else 'ochre',face_label=True)


def coin(m,c):
    metal={'61':'gold','62':'bright','7F':'copper'}[c]
    m.lathe([(-.071,.58),(-.058,.64),(-.042,.66),(.041,.66),(.059,.64),(.071,.58)],metal,axis=(0,-1,0),n=96)
    points=[(.58*cos(i*TAU/96),.58*sin(i*TAU/96)) for i in range(96)]
    m.outline(points,.016,metal,y=-.076,bevel=0,label=True)
    m.ring(0,-.076,0,.615,.615,.014,metal,96)
    if c=='7F':
        pts=[(.493*cos(.1+i*5.96/65),-.09,.493*sin(.1+i*5.96/65)) for i in range(66)]
        m.tube(pts,.039,'copper')
        m.outline([(.45,-.13),(.55,-.10),(.52,.045),(.458,.002)],.041,'copper',y=-.104)
    else:
        for i in range(24):
            t=i*TAU/24
            m.lathe([(0,.011),(.016,.008)],metal,pos=(.626*cos(t),-.057,.626*sin(t)),axis=(0,-1,0),n=8)


def flauros(m):
    pts=[(-.71,-.39,-.44),(.71,-.39,-.44),(0,.79,-.44),(0,0,.76)]
    m.piece(pts,[(0,1,2),(0,3,1),(1,3,2),(2,3,0)],'copper',bevel=.035)
    from mathutils import Vector
    for face in [(0,1,3),(1,2,3),(2,0,3),(0,2,1)]:
        a,b,c=[Vector(pts[i]) for i in face]
        center=(a+b+c)/3; norm=center.normalized()
        mids=[(a+b)/2,(b+c)/2,(c+a)/2]
        m.tube([v+norm*.008 for v in mids],.017,'iron',closed=True)
        for point in [a,b,c]:
            v=point.lerp(center,.31)
            m.rod(v+norm*.005,v+norm*.025,.024,'brass',n=16)


def plate(m,c):
    col={'67':'turquoise','68':'ochre','69':'cherry','6A':'blue','7A':'jade'}[c]
    m.box((0,0,0),(1.24,.14,1.23),col,.060)
    m.box((0,-.077,0),(1.115,.043,1.105),col,.020,label=True)
    for sign in (-1,1):
        m.box((sign*.565,-.079,0),(.025,.024,1.07),col,.008)
        m.box((0,-.079,sign*.562),(1.09,.025,.025),col,.008)


def relic(m,c):
    if c=='56':
        m.lathe([(-.10,.38),(-.07,.49),(-.018,.53),(.06,.51),(.15,.46),(.24,.33),(.28,.14)],'stone',axis=(0,-1,0),n=64)
        m.ring(0,0,0,.526,.526,.029,'cap')
        m.ring(0,0,.58,.077,.097,.023,'cap')
        nx,nz=4,40; verts=[]
        for side in (0,1):
            for j in range(nz+1):
                z=-.48+.96*j/nz
                for i in range(nx+1):
                    x=-.08+.16*i/nx; r=(x*x+z*z)**.5
                    t=.28
                    for (r0,t0),(r1,t1) in zip([(.14,.28),(.33,.24),(.46,.15)],[(.33,.24),(.46,.15),(.51,.06)]):
                        if r0<=r<=r1:
                            t=t0+(t1-t0)*(r-r0)/(r1-r0);break
                    y=-t-.007+side*.012
                    verts.append((x,y,z))
        stride=nx+1; layer=(nx+1)*(nz+1); faces=[]
        for side in (0,1):
            for j in range(nz):
                for i in range(nx):
                    k=side*layer+j*stride+i
                    faces.append((k,k+1,k+stride+1,k+stride))
        perimeter=list(range(stride))+[j*stride+nx for j in range(1,nz+1)]+list(range(layer-2,layer-stride-2,-1))+[j*stride for j in range(nz-1,0,-1)]
        for i,a in enumerate(perimeter):
            b=perimeter[(i+1)%len(perimeter)]
            faces.append((a,b,b+layer,a+layer))
        m.piece(verts,faces,'cap',smooth=True)
        for i in range(8):
            a=i*TAU/8;m.rivet(.49*cos(a),-.052,.49*sin(a),.025,'cap')
    elif c=='63':
        m.lathe([(sin(-pi/2+.012+i*(pi-.024)/44)*.56,cos(-pi/2+.012+i*(pi-.024)/44)*.56) for i in range(45)],'pink',n=80)
        m.lathe([(-.010,.561),(.010,.561)],'pink',n=80)
    elif c=='79':
        # Wide closed band with rolled edges and a dark patinated groove.
        for y,r in [(-.115,.048),(.115,.048),(0,.095)]:
            m.ring(0,y,0,.44,.44,r,'iron' if y==0 else 'bright',64)
        m.ring(0,-.056,0,.45,.45,.063,'steel',64)
        m.ring(0,.056,0,.45,.45,.063,'steel',64)
    elif c=='7B':
        for step in (0,1):
            p=[(.65*sin(TAU*i/3+step*pi),-.018*step,.65*cos(TAU*i/3+step*pi)) for i in range(3)]
            m.tube(p,.056,'gunmetal',closed=True,sides=8)
        for i in range(6):
            t=i*pi/3;m.rivet(.369*sin(t),-.051,.369*cos(t),.035,'steel')
    elif c=='7D':
        m.tube([(.25*sin(t*TAU/72)*(1-.35*cos(t*TAU/72)),0,.48-.37*cos(t*TAU/72)) for t in range(72)],.048,'gold',closed=True)
        m.outline([(-.057,.16),(.057,.16),(.10,-.73),(-.10,-.73)],.086,'brass')
        m.outline([(-.40,.145),(.40,.145),(.40,.025),(-.40,.025)],.095,'gold')
        m.ring(0,0,.899,.055,.067,.017,'gold')
    elif c=='7C':
        m.rod((0,0,-.70),(0,0,.54),.045,'teal')
        for s in (-1,1):
            m.tube([(s*.02,0,-.48),(s*.11,0,-.24),(s*.22,0,-.08),(s*.24,0,.09),(s*.07,0,.27),(s*.03,0,.39)],.034,'teal')
            m.outline([(0,.44),(s*.14,.62),(s*.46,.76),(s*.34,.55),(s*.15,.42),(s*.39,.50),(s*.28,.33),(s*.09,.28)],.064,'teal')
        m.rivet(0,-.02,.52,.087,'teal')
    elif c=='73':
        m.box((0,0,0),(1.49,.14,.20),'iron',.020)
        for i in range(6):m.ring(0,i*.014-.042,0,.049,.123,.012,'teal',24)
        m.tube([(.02,-.05,-.09),(.15,-.06,-.20),(.48,-.08,-.31),(.53,-.06,-.40),(.23,-.05,-.48),(-.38,-.03,-.45),(-.53,-.02,-.55),(-.41,0,-.65)],.012,'teal')
    elif c=='76':
        for s in (-1,1):
            pts=[(s*.37,-.70),(s*.29,-.69),(s*.03,-.15),(-s*.09,.054),(-s*.18,.44),(-s*.15,.66),(-s*.09,.54),(s*.023,.26),(s*.10,.072),(s*.10,-.09),(s*.39,-.62)]
            m.outline(pts,.09,'rust',y=s*.037,bevel=.018)
        m.rivet(0,-.093,.035,.077,'copper')
    elif c=='77':
        m.lathe([(-.91,.08),(-.88,.118),(-.74,.15),(-.33,.15),(-.20,.11),(-.12,.12),(-.077,.115),(-.06,.084)],'rust',n=64,flutes=8,flute=.10)
        m.rod((0,0,-.065),(0,0,.71),.037,'iron')
        m.outline([(-.035,.66),(-.055,.79),(-.052,.88),(.052,.88),(.055,.79),(.035,.66)],.032,'steel',bevel=.006)
