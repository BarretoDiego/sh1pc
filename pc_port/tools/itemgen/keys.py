"""Distinct cast bows, escutcheons, stamped grooves, painted fobs and ward silhouettes."""
from math import cos,sin,pi
from mesh import TAU


def key(m,c):
    modern={
        '41':('steel',.37,1.04),'47':('steel',.32,.93),'48':('iron',.28,1.28),
        '49':('teal',.35,.97),'4A':('brass',.35,.97),'4D':('rust',.37,.95),
        '70':('copper',.29,.94),'72':('bright',.30,1.18),'74':('iron',.29,.99)}
    tags={'46':('ochre',.48),'47':('steel',.52),'4C':('green',.49),'70':('teal',.53)}
    if c in modern:
        metal,width,length=modern[c]
        bow=.33; left=-length
        cuts=[.07,.04,.105,.05,.074]
        pts=[(left,0),(left+.07,.105),(-.31,.105),(-.25,.16),(.1,.16),(.10,-.13),(-.26,-.13),(-.31,-.07)]
        for i in range(5):
            x=-.32+(left+.06+.32)*(i+1)/5
            pts.extend([(x+.035,-.07),(x+.014,-.07-cuts[(i+int(c,16))%5]),(x,-.07)])
        m.outline(pts,.092,metal,bevel=.008)
        m.rod((left+.10,-.049,.048),(-.11,-.049,.048),.015,metal,n=12)
        # A punched slot goes through the bow between the two rounded rails.
        x0=-.17;x1=bow+.19
        m.outline([(x0,-width*.42),(x0+.14,-width),(x1-.10,-width),(x1-.10,width),(x0+.14,width),(x0,width*.48)],.128,metal,bevel=.023)
        for z in (-width*.72,width*.72):
            m.box((x1-.028,0,z),(.19,.126,width*.55),metal,.025)
        m.box((x1+.048,0,0),(.064,.126,width*1.50),metal,.024)
        m.outline([(x0+.12,-width*.39),(x0+.20,-width*.68),(x1-.16,-width*.68),(x1-.16,width*.68),(x0+.19,width*.68),(x0+.12,width*.40)],.018,metal,y=-.064,bevel=.006)
    else:
        metal={'42':'bright','43':'copper','44':'brass','4B':'brass','4C':'teal','75':'brass'}.get(c,'gold')
        m.rod((-1.03,0,0),(.40,0,0),.039,metal)
        m.outline([(-1.04,0),(-1.04,.16),(-.98,.16),(-.98,.087),(-.93,.087),(-.93,.134),(-.86,.134),(-.86,.069),(-.81,.069),(-.81,.163),(-.75,.163),(-.75,0)],.087,metal,bevel=.008)
        for x in (.23,.30):
            m.rod((x,0,0),(x+.039,0,0),.067,metal)
        if c in ('40','45','46','75'):
            m.ring(.54,0,0,.181,.235,.038,metal)
            if c=='75':
                for off in (-.075,0,.075):
                    m.tube([(.45+off,0,-.16),(.50+off,0,0),(.60+off,0,.15)],.014,metal)
        else:
            points=[(.54+.24*cos(i*TAU/8),.245*sin(i*TAU/8)) for i in range(8)]
            m.outline(points,.107,metal,bevel=.022)
            m.tube([(x,-.063,z) for x,z in points],.014,metal,closed=True)
            if c in ('42','43','44','4B','4C'):
                glyph={'42':[(0,.11),(.10,.046),(.073,-.08),(0,-.13),(-.07,-.078),(-.09,.05),(0,.11)],
                       '43':[(-.10,-.11),(.08,.13),(.13,.09),(.06,.03),(.01,.07)],
                       '44':[(-.10,-.077),(-.037,.027),(0,.112),(.05,.032),(.113,-.07),(0,-.04),(-.10,-.077)],
                       '4B':[(0,-.16),(-.09,0),(0,.16),(.09,0),(0,-.16)],
                       '4C':[(-.09,-.08),(.09,.08),(.03,.12),(-.05,.05),(.08,-.08)]}[c]
                m.tube([(.54+x,-.068,z) for x,z in glyph],.013,metal)
            else:
                m.lathe([(0,.069),(.058,.078),(.60,.081),(.66,.071)],metal,pos=(-.37,0,0),axis=(1,0,0))
                # A different stamped seal on each planetary key.
                j=int(c,16)-0x4e
                m.ring(.54,-.063,.03,.063,.067,.009,'copper')
                m.tube([(.54,-.064,-.035),(.54,-.064,-.115),(.59+.012*j,-.064,-.09+.018*j)],.01,'copper')
    if c in tags:
        col,w=tags[c]; anchor=.60 if c in modern else .74
        m.ring(anchor+.08,0,-.01,.107,.092,.013,'bright',32)
        m.outline([(anchor+.13,0),(anchor+.23,.101),(anchor+w+.12,.077),(anchor+w+.16,-.06),(anchor+w+.10,-.15),(anchor+.23,-.14)],.038,col,bevel=.014,label=True)
