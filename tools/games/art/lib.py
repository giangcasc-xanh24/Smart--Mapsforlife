import bpy, math, random, os, sys
from mathutils import Vector
V=Vector
C=lambda h:tuple(((int(h[i:i+2],16)/255)**2.2) for i in (0,2,4))+(1,)
def reset(w=256,h=256,samples=40,transparent=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene; s.render.engine='CYCLES'; s.cycles.device='CPU'
    s.cycles.samples=samples; s.cycles.use_denoising=True; s.cycles.max_bounces=5
    s.render.resolution_x=w; s.render.resolution_y=h; s.render.film_transparent=transparent
    s.view_settings.view_transform='Standard'; s.view_settings.look='None'
    s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGBA' if transparent else 'RGB'
    s.render.threads_mode='FIXED'; s.render.threads=int(os.environ.get('TH','4'))
    wd=bpy.data.worlds.new('w'); s.world=wd; wd.use_nodes=True
    bg=wd.node_tree.nodes.get('Background') or wd.node_tree.nodes.new('ShaderNodeBackground')
    bg.inputs[0].default_value=(.75,.85,1,1); bg.inputs[1].default_value=.62
    MATS.clear(); return s
MATS={}
def mat(hexc,rough=.38,coat=.25,emit=0,sss=.0,metal=0,alpha=1,bump=0,trans=0):
    k=(hexc,rough,coat,emit,metal,alpha,bump,trans)
    if k in MATS: return MATS[k]
    m=bpy.data.materials.new('m'); m.use_nodes=True; nt=m.node_tree
    b=nt.nodes.get('Principled BSDF')
    if not b:
        b=nt.nodes.new('ShaderNodeBsdfPrincipled'); o=nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(b.outputs[0],o.inputs[0])
    b.inputs['Base Color'].default_value=C(hexc); b.inputs['Roughness'].default_value=rough
    b.inputs['Coat Weight'].default_value=coat; b.inputs['Coat Roughness'].default_value=.2
    b.inputs['Metallic'].default_value=metal; b.inputs['Alpha'].default_value=alpha
    b.inputs['Transmission Weight'].default_value=trans
    if emit: b.inputs['Emission Color'].default_value=C(hexc); b.inputs['Emission Strength'].default_value=emit
    if bump:
        n=nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=60 if bump<1 else 14
        bp=nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value=min(bump,1)*.5; bp.inputs['Distance'].default_value=.02
        tc=nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(tc.outputs['Object'],n.inputs['Vector'])
        nt.links.new(n.outputs[0],bp.inputs['Height']); nt.links.new(bp.outputs[0],b.inputs['Normal'])
    MATS[k]=m; return m
PAR=[None]
def fin(o,m,smooth=True):
    if m is not None:
        o.data.materials.clear(); o.data.materials.append(mat(m) if isinstance(m,str) else m)
    if smooth and hasattr(o.data,'polygons'):
        for p in o.data.polygons: p.use_smooth=True
    if PAR[0]: o.parent=PAR[0]
    return o
def bev(o,w,seg=4):
    b=o.modifiers.new('b','BEVEL'); b.width=w; b.segments=seg; b.limit_method='ANGLE'; b.angle_limit=.6
    try: o.modifiers.new('n','WEIGHTED_NORMAL')
    except Exception: pass
    return o
R=lambda r:tuple(math.radians(a) for a in r)
def box(p,s,m,b=.06,r=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(size=1,location=p,rotation=R(r)); o=bpy.context.object; o.scale=s
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    if b: bev(o,min(b,min(s)*.49))
    return fin(o,m)
def ball(p,s,m,r=(0,0,0),seg=40):
    if isinstance(s,(int,float)): s=(s,s,s)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1,location=p,rotation=R(r),segments=seg,ring_count=seg//2); o=bpy.context.object; o.scale=s
    return fin(o,m)
def cyl(p,r1,h,m,r2=None,b=.04,r=(0,0,0),v=48):
    bpy.ops.mesh.primitive_cone_add(radius1=r1,radius2=r1 if r2 is None else r2,depth=h,location=p,rotation=R(r),vertices=v); o=bpy.context.object
    if b: bev(o,b)
    return fin(o,m)
def tor(p,R1,r2,m,r=(0,0,0),s=(1,1,1)):
    bpy.ops.mesh.primitive_torus_add(major_radius=R1,minor_radius=r2,location=p,rotation=R(r),major_segments=56,minor_segments=18); o=bpy.context.object; o.scale=s
    return fin(o,m)
def tube(pts,rad,m,rads=None,cyc=False):
    cu=bpy.data.curves.new('c','CURVE'); cu.dimensions='3D'; cu.bevel_depth=rad; cu.bevel_resolution=6; cu.use_fill_caps=True
    sp=cu.splines.new('NURBS'); sp.points.add(len(pts)-1)
    for i,p in enumerate(pts):
        sp.points[i].co=(*p,1); sp.points[i].radius=rads[i] if rads else 1
    sp.use_endpoint_u=not cyc; sp.use_cyclic_u=cyc; sp.order_u=min(4,len(pts)); sp.resolution_u=12
    o=bpy.data.objects.new('c',cu); bpy.context.collection.objects.link(o)
    o.data.materials.append(mat(m) if isinstance(m,str) else m)
    if PAR[0]: o.parent=PAR[0]
    return o
def limb(a,b,r,m,r2=None):
    "ống bo tròn hai đầu"
    a,b=V(a),V(b); tube([a,a.lerp(b,.33),a.lerp(b,.66),b],r,m,[1,1,(r2 or r)/r,(r2 or r)/r]); ball(a,r,m,seg=24); ball(b,r2 or r,m,seg=24)
def shape(pts,depth,m,b=.05,p=(0,0,0),r=(90,0,0),s=1):
    "đa giác phẳng đùn dày"
    cu=bpy.data.curves.new('s','CURVE'); cu.dimensions='2D'; cu.fill_mode='BOTH'; cu.extrude=depth/2; cu.bevel_depth=b; cu.bevel_resolution=5
    sp=cu.splines.new('POLY'); sp.points.add(len(pts)-1); sp.use_cyclic_u=True
    for i,q in enumerate(pts): sp.points[i].co=(q[0]*s,q[1]*s,0,1)
    o=bpy.data.objects.new('s',cu); bpy.context.collection.objects.link(o); o.location=p; o.rotation_euler=R(r)
    o.data.materials.append(mat(m) if isinstance(m,str) else m)
    if PAR[0]: o.parent=PAR[0]
    return o
def star(n=5,a=1,b=.52,rnd=3):
    P=[]
    for i in range(n*2):
        t=math.pi/2+i*math.pi/n; q=a if i%2==0 else b; P.append((q*math.cos(t),q*math.sin(t)))
    for _ in range(rnd):
        Q=[]
        for i in range(len(P)):
            x,y=P[i],P[(i+1)%len(P)]; Q+=[(x[0]*.8+y[0]*.2,x[1]*.8+y[1]*.2),(x[0]*.2+y[0]*.8,x[1]*.2+y[1]*.8)]
        P=Q
    return P
def text(t,p,size,m,depth=.1,b=.02,r=(90,0,0),off=0,al='CENTER',space=1):
    cu=bpy.data.curves.new('t','FONT'); cu.body=t; cu.font=font(); cu.size=size; cu.extrude=depth; cu.bevel_depth=b; cu.bevel_resolution=5; cu.offset=off
    cu.align_x=al; cu.align_y='CENTER'; cu.space_character=space
    o=bpy.data.objects.new('t',cu); bpy.context.collection.objects.link(o); o.location=p; o.rotation_euler=R(r)
    o.data.materials.append(mat(m) if isinstance(m,str) else m)
    if PAR[0]: o.parent=PAR[0]
    return o
_F={}
def font():
    f=bpy.data.fonts.load(os.path.join(os.path.dirname(os.path.abspath(__file__)),'fonts','Baloo2-ExtraBold.ttf'),check_existing=True); return f
def light(p,to,size,power,col=(1,.95,.88)):
    d=bpy.data.lights.new('l','AREA'); d.size=size; d.energy=power; d.color=col; o=bpy.data.objects.new('l',d); bpy.context.collection.objects.link(o)
    o.location=p; o.rotation_euler=(V(to)-V(p)).to_track_quat('-Z','Y').to_euler(); return o
def studio(k=1.0):
    "đèn chính ấm từ trái trên, đèn viền sau lưng làm mép vật sáng lên, đèn mát lấp bóng"
    bg=bpy.context.scene.world.node_tree.nodes.get('Background'); bg.inputs[1].default_value=.5
    light((-3,-4,6),(0,0,.5),2.2,480*k,(1,.95,.86)); light((5,-3,3),(0,0,.5),4,110*k,(.75,.86,1)); light((2.5,5,4.5),(0,0,.8),2,380*k,(1,.94,.84)); light((-5,2,2),(0,0,.6),2,120*k,(.8,.9,1))
def cam(p,to,scale=None,lens=50):
    d=bpy.data.cameras.new('c'); o=bpy.data.objects.new('c',d); bpy.context.collection.objects.link(o); o.location=p
    o.rotation_euler=(V(to)-V(p)).to_track_quat('-Z','Y').to_euler()
    if scale: d.type='ORTHO'; d.ortho_scale=scale
    else: d.lens=lens
    bpy.context.scene.camera=o; return o
def shoot(name):
    bpy.context.scene.render.filepath=os.path.abspath(name); bpy.ops.render.render(write_still=True)
def group(p=(0,0,0),r=(0,0,0),s=1):
    e=bpy.data.objects.new('g',None); bpy.context.collection.objects.link(e); e.location=p; e.rotation_euler=R(r); e.scale=(s,s,s) if isinstance(s,(int,float)) else s
    if PAR[0]: e.parent=PAR[0]
    return e
class G:
    def __init__(s,*a,**k): s.a=(a,k)
    def __enter__(s): s.old=PAR[0]; s.e=group(*s.a[0],**s.a[1]); PAR[0]=s.e; return s.e
    def __exit__(s,*a): PAR[0]=s.old

def fit(k=1.03):
    "căn máy quay ortho vừa khít mọi vật"
    bpy.context.view_layer.update(); cm=bpy.context.scene.camera; M=cm.matrix_world.inverted(); xs=[];ys=[]; dg=bpy.context.evaluated_depsgraph_get()
    for ob in bpy.context.scene.objects:
        if ob.type in('MESH','CURVE','FONT'):
            e=ob.evaluated_get(dg); me=e.to_mesh(); W=M@e.matrix_world
            for v in me.vertices: p=W@v.co; xs.append(p.x); ys.append(p.y)
            e.to_mesh_clear()
    cm.data.ortho_scale=max(max(xs)-min(xs),max(ys)-min(ys))*k; cm.location=cm.matrix_world@V(((max(xs)+min(xs))/2,(max(ys)+min(ys))/2,0))
    return min(xs),max(xs),min(ys),max(ys)
def par(cmds):
    import subprocess
    ps=[subprocess.Popen(c,env=dict(os.environ,TH='1'),stdout=subprocess.DEVNULL,stderr=subprocess.PIPE) for c in cmds]
    for p in ps:
        e=p.communicate()[1]
        if p.returncode: print(e.decode()[-1500:])
