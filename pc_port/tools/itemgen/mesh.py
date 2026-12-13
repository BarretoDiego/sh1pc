"""Small solid-model vocabulary for exterior inventory props, in Blender Z-up space."""
from math import sin,cos,pi
import bmesh
import bpy
from mathutils import Vector, Matrix
from finishes import TILES

TAU=2*pi


def uv_rect(finish):
    if finish=='label': return (.004,.004,.492,.492)
    i=TILES.index(finish)
    return ((i%8)/8+.003,1-(i//8+1)/8+.003,.119,.119)


class Model:
    def __init__(self):
        self.bm=bmesh.new()
        self.uv=self.bm.loops.layers.uv.new('Surface')
        self.serial=0

    def piece(self, verts, faces, finish, bevel=0, smooth=False, transform=None, face_label=False):
        bm=bmesh.new()
        vs=[bm.verts.new(p) for p in verts]
        for f in faces: bm.faces.new([vs[i] for i in f])
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        if bevel:
            bmesh.ops.bevel(bm,geom=list(bm.edges),offset=bevel,segments=4,affect='EDGES',clamp_overlap=True)
        bm.normal_update()
        xyz=[v.co for v in bm.verts]
        lo=[min(v[k] for v in xyz) for k in range(3)]
        span=[max(v[k] for v in xyz)-lo[k] for k in range(3)]
        # UV seams only on changes of projection, preserving neighbouring tangent frames.
        mapped={v:self.bm.verts.new(transform@v.co if transform is not None else v.co) for v in bm.verts}
        for f in bm.faces:
            n=f.normal
            axis=max(range(3),key=lambda k:abs(n[k]))
            a,b=[(1,2),(0,2),(0,1)][axis]
            label=face_label and n.y<-.96
            u,v,w,h=uv_rect('label' if label else finish)
            df=self.bm.faces.new([mapped[j] for j in f.verts])
            df.smooth=smooth
            for loop,source in zip(df.loops,f.verts):
                sx=(source.co[a]-lo[a])/max(span[a],1e-10)
                sy=(source.co[b]-lo[b])/max(span[b],1e-10)
                loop[self.uv].uv=(u+w*sx,v+h*sy)
        bm.free()

    def box(self,pos,size,finish,r=.03,*,label=False,angle=0):
        x,y,z=[v/2 for v in size]
        verts=[(a*x,b*y,c*z) for c in (-1,1) for b in (-1,1) for a in (-1,1)]
        faces=[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
        transform=Matrix.Translation(pos)@Matrix.Rotation(angle,4,'Y')
        self.piece(verts,faces,finish,min(r,x*.8,y*.8,z*.8),transform=transform,face_label=label)

    def outline(self,points,depth,finish,*,y=0,bevel=.012,label=False):
        # Extrude a closed silhouette in the x/z drawing plane.
        n=len(points)
        verts=[(x,y+off,z) for off in (-depth/2,depth/2) for x,z in points]
        faces=[tuple(range(n)),tuple(range(n,2*n))]
        faces += [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
        self.piece(verts,faces,finish,bevel,face_label=label)

    def lathe(self,profile,finish,*,pos=(0,0,0),axis=(0,0,1),n=48,flutes=0,flute=.0):
        verts=[]
        for z,r in profile:
            for i in range(n):
                t=TAU*i/n
                radius=r*(1+flute*cos(t*flutes))
                verts.append((radius*cos(t),radius*sin(t),z))
        faces=[(i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j)
               for i in range(len(profile)-1) for j in range(n)]
        faces.extend([tuple(range(n)),tuple(range(len(verts)-n,len(verts)))])
        rot=Vector(axis).to_track_quat('Z','Y').to_matrix().to_4x4()
        self.piece(verts,faces,finish,smooth=True,transform=Matrix.Translation(pos)@rot)

    def rod(self,a,b,r,finish,*,r2=None,n=24):
        axis=Vector(b)-Vector(a); length=axis.length; rr=r if r2 is None else r2
        lip=min(.014,length*.09,r*.20,rr*.20)
        self.lathe([(0,r-lip),(lip,r),(length-lip,rr),(length,rr-lip)],finish,pos=a,axis=axis,n=n)

    def tube(self,points,r,finish,*,closed=False,sides=12):
        pts=[Vector(p) for p in points]
        verts=[]; frames=[]
        for i,p in enumerate(pts):
            prev=pts[(i-1)%len(pts)] if i or closed else p
            nxt=pts[(i+1)%len(pts)] if i+1<len(pts) or closed else p
            d=(nxt-prev).normalized()
            ref=frames[-1] if frames else min([Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1))],key=lambda a:abs(a.dot(d)))
            u=(ref-d*ref.dot(d)).normalized(); v=d.cross(u); frames.append(u)
            verts.extend([p+r*(u*cos(TAU*j/sides)+v*sin(TAU*j/sides)) for j in range(sides)])
        faces=[(i*sides+j,i*sides+(j+1)%sides,((i+1)%len(pts))*sides+(j+1)%sides,((i+1)%len(pts))*sides+j)
               for i in range(len(pts) if closed else len(pts)-1) for j in range(sides)]
        if not closed: faces.extend([tuple(range(sides)),tuple(range(len(verts)-sides,len(verts)))])
        self.piece(verts,faces,finish,smooth=True)

    def ring(self,x,y,z,rx,rz,r,finish,n=48):
        self.tube([(x+rx*cos(TAU*i/n),y,z+rz*sin(TAU*i/n)) for i in range(n)],r,finish,closed=True)

    def rivet(self,x,y,z,r,finish):
        self.lathe([(0,r*.85),(.01,r),(.02,r*.85),(.025,r*.5)],finish,pos=(x,y,z),axis=(0,-1,0),n=24)

    def wrap(self,r,z1,z2,angle=1.25):
        # A printed curved patch, with dedicated UVs; no glass transparency required.
        n=48; points=[]
        for z in (z1,z2):
            for i in range(n+1):
                a=-angle+2*angle*i/n
                points.append(self.bm.verts.new((r*sin(a),-r*cos(a),z)))
        u,v,w,h=uv_rect('label')
        for i in range(n):
            f=self.bm.faces.new([points[i],points[i+1],points[n+i+2],points[n+i+1]])
            f.smooth=True
            for loop,(s,t) in zip(f.loops,[(i/n,0),((i+1)/n,0),((i+1)/n,1),(i/n,1)]):
                loop[self.uv].uv=(u+w*s,v+h*t)

    def finish(self,name):
        bm=self.bm
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        # Add a sufficiently fine surface for subtle pressed/hand-worn undulation.
        while len(bm.faces)<5050:
            edges=sorted(bm.edges,key=lambda e:e.calc_length(),reverse=True)
            count=min(max(1,(5200-len(bm.faces))//2),len(edges)//2)
            bmesh.ops.subdivide_edges(bm,edges=edges[:count],cuts=1,use_grid_fill=True)
            bmesh.ops.triangulate(bm,faces=[f for f in bm.faces if len(f.verts)>3])
        bm.normal_update()
        # Keep co-located layers registered and manufactured planar decals legible.
        for v in bm.verts:
            x,y,z=v.co
            v.co.y+=.00075*sin(x*17+z*7)*cos(z*12+y*3)
        bm.normal_update()
        for edge in bm.edges:
            edge.smooth=edge.is_manifold and edge.calc_face_angle(0)<.72
        for f in list(bm.faces):
            f.smooth=True
            if f.calc_area()<1e-11: bm.faces.remove(f);continue
            loops=list(f.loops); a,b,c=[l[self.uv].uv.copy() for l in loops]
            if abs((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x))<1e-12:
                # Tiny bevels can quantize onto one UV line. Use a patch of the same tile.
                for loop,offset in zip(loops,[(0,0),(.00004,0),(0,.00004)]):
                    loop[self.uv].uv=(a.x+offset[0],a.y+offset[1])
        bounds=[(min(v.co[k] for v in bm.verts)+max(v.co[k] for v in bm.verts))/2 for k in range(3)]
        for v in bm.verts:v.co-=Vector(bounds)
        mesh=bpy.data.meshes.new(name); bm.to_mesh(mesh); bm.free(); mesh.update()
        obj=bpy.data.objects.new(name,mesh); bpy.context.collection.objects.link(obj)
        return obj
