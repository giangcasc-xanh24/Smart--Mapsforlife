from chars import *
import json
from bpy_extras.object_utils import world_to_camera_view as wcv
def at(f,p,r=0,s=1,*a):
    with G(p,(0,0,r),s): f(*a) if a else f()
def leafy(p,s=1,c=('3E9E4B','56B85C','2F8A44'),h=1.3,seed=1):
    with G(p,(0,0,0),s):
        cyl((0,0,h/2),.17,h,'8A5A38',r2=.12,b=0); random.seed(seed)
        for i in range(9):
            a=i*2.4; q=.0 if i==0 else .5; ball((q*math.cos(a),q*math.sin(a),h+.45+random.uniform(-.15,.45)),random.uniform(.42,.62),c[i%3],seg=20)
def sun(e=3,r=(48,8,-35),c=(1,.93,.8)):
    d=bpy.data.lights.new('s','SUN'); d.energy=e; d.angle=.12; d.color=c; o=bpy.data.objects.new('s',d); bpy.context.collection.objects.link(o); o.rotation_euler=R(r)
def world(c,k=1):
    b=[n for n in bpy.context.scene.world.node_tree.nodes if n.type=='BACKGROUND'][0]; b.inputs[0].default_value=C(c); b.inputs[1].default_value=k
def phong():
    world('BFD8FF',.75)
    box((0,3.2,5.4),(12,.2,12),'5F86DE',0); box((0,0,-.1),(12,8,.2),'D9A877',0)
    for i in range(-6,7): box((i*.9,0,.005),(.03,8,.012),'BE8C5C',0)
    cyl((0,-.9,.03),2.9,.07,mat('A9C4F5',.9,0,bump=.5),b=.03); tor((0,-.9,.06),2.7,.09,'FFFFFF',s=(1,1,.4))
    box((0,3.07,.22),(12,.1,.45),WH,.04)
    # cửa sổ
    box((0,3.05,5.1),(2.5,.14,2.2),WH,.08); box((0,2.98,5.1),(2.15,.1,1.85),mat('9FD4FF',.3,.2,.3),.03); box((0,2.93,5.1),(.1,.08,1.9),WH,.02); box((0,2.93,5.1),(2.2,.08,.1),WH,.02)
    for k in(-1,1):
        for i in range(4): cyl((k*(1.5+i*.17),2.85,5.0),.13,2.75,'FF9FBF' if i%2 else 'FFB6CF',b=.02)
    cyl((0,2.85,6.42),.06,4.6,WD,r=(0,90,0),b=0)
    # dây cờ
    P=[(-3.0+i*.6,2.85,6.95-.35*math.sin(i/10*math.pi)) for i in range(11)]; tube(P,.02,WH)
    for i,p in enumerate(P): shape(star(),.06,mat((YE,RE,TE)[i%3],.3,.4,.25),.02,p=(p[0],2.8,p[2]-.17),s=.17)
    # kệ trái, giường phải
    for z in(.1,1.3,2.5,3.6): box((-2.75,2.5,z),(1.8,.95,.12),WH,.04)
    for x in(-3.62,-1.88): box((x,2.5,1.85),(.12,.95,3.6),WH,.04)
    at(teddy,(-2.75,2.35,3.66),12,.72); at(gift,(-3.2,2.35,.16),0,.62,RE); at(gift,(-2.35,2.35,.16),0,.62,GR); at(books,(-3.15,2.35,1.36),5,.6); at(plant,(-2.3,2.35,1.36),0,.62); at(clock,(-3.15,2.35,2.56),0,.62); at(cube,(-2.3,2.35,2.56),0,.62)
    box((2.75,1.4,.55),(2.3,3.2,.5),WD,.1); box((2.75,1.3,.92),(2.15,3.0,.42),'FF8A8A',.17); box((2.75,.6,1.06),(2.25,1.8,.3),'FFFFFF',.14)
    for i in range(3): box((2.75,-.05+i*.6,1.19),(2.27,.24,.06),RE,.03)
    box((2.75,2.95,1.5),(2.4,.18,1.6),WD,.14); ball((2.75,2.45,1.35),(.8,.32,.35),WH)
    for k in(-1,1): ball((2.75+k*1.15,2.95,2.35),.2,WD)
    at(lamp,(1.15,2.6,0),0,1.25)
    at(car,(.1,-.6,.08),-28,.85); at(cube,(-1.7,-1.2,.08),0,.62); at(duck,(1.65,-1.35,.08),20,.62); at(beachball,(-1.95,.55,.06),0,.62); at(gift,(1.55,.35,.08),14,.52,RE); at(tree,(-.9,.75,.06),0,.7); box((-.6,-2.0,.25),(.4,.4,.4),YE,.07,r=(0,0,30)); box((.75,-2.05,.23),(.36,.36,.36),RE,.07,r=(0,0,-20))
    sun(2.6,(50,-14,-28)); light((0,-5,6),(0,1,1),5,330); cam((0,-11.6,4.7),(0,0,2.75),lens=32)
def house(x,w,h,c,y,sh='2E7D5B'):
    box((x,y,h/2),(w,1.0,h),c,.03); box((x,y,h+.06),(w+.1,1.1,.14),'F2E6CF',.03); 
    shape([(-w/2-.12,0),(w/2+.12,0),(0,.62)],1.1,'B5482F',.03,p=(x,y,h+.12))
    n=int(h//1.25)
    for i in range(1,n+1):
        z=i*1.25+.25
        if z<h-.3:
            for k in(-1,1): box((x+k*w*.23,y-.5,z),(w*.27,.08,.7),sh,.02); 
            box((x,y-.56,z-.45),(w*.86,.2,.07),'F2E6CF',.02)
    box((x,y-.51,.5),(w*.62,.08,.95),'5C3A26',.02); [box((x-w*.475+(j+.5)*w*.95/9,y-.7,1.12),(w*.95/9,.5,.07),(('C8443A','2F7A5B','3B6EA5','D08A2E')[int(abs(x)*3)%4],'F3EBDA')[j%2],.012,r=(18,0,0)) for j in range(9)]
def bush(x,y,s=1,seed=1,fl=None):
    random.seed(seed)
    for i in range(6): a=i*2.4; q=0 if i==0 else .3; ball((x+q*math.cos(a)*s,y+q*math.sin(a)*s,.32*s),.3*s*random.uniform(.85,1.15),('3FA550','57BD63','2F8F46')[i%3],seg=20)
    if fl:
        for i in range(7): a=i*2.1; ball((x+.33*math.cos(a)*s,y+.3*math.sin(a)*s-.08,.55*s),.075*s,fl,seg=12)
def san(c1,c2,scale=9,rough=.85,bump=.25,c3=None):
    "mặt đường, gạch, sỏi: hai tông trộn theo hạt nhỏ và mảng lớn cho khỏi phẳng lì"
    m=bpy.data.materials.new('san'); m.use_nodes=True; nt=m.node_tree; N=nt.nodes; L=nt.links.new; b=N.get('Principled BSDF'); g=N.new('ShaderNodeNewGeometry')
    f=N.new('ShaderNodeTexNoise'); f.inputs['Scale'].default_value=scale*9; f.inputs['Detail'].default_value=3; h=N.new('ShaderNodeTexNoise'); h.inputs['Scale'].default_value=scale*.09; h.inputs['Detail'].default_value=2; [L(g.outputs['Position'],x.inputs['Vector']) for x in(f,h)]
    ad=N.new('ShaderNodeMath'); ad.operation='ADD'; k=N.new('ShaderNodeMath'); k.operation='MULTIPLY'; k.inputs[1].default_value=.5; L(f.outputs[0],ad.inputs[0]); L(h.outputs[0],ad.inputs[1]); L(ad.outputs[0],k.inputs[0])
    r=N.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position=.38; r.color_ramp.elements[0].color=C(c1); r.color_ramp.elements[1].position=.62; r.color_ramp.elements[1].color=C(c2); L(k.outputs[0],r.inputs[0]); L(r.outputs[0],b.inputs['Base Color'])
    bp=N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value=bump; bp.inputs['Distance'].default_value=.02; L(f.outputs[0],bp.inputs['Height']); L(bp.outputs[0],b.inputs['Normal']); b.inputs['Roughness'].default_value=rough; b.inputs['Coat Weight'].default_value=0; return m
_O={}
def o_nhanh(p,s,m,b=0):
    "viên gạch, tà vẹt lặp lại hàng nghìn lần: dùng chung một lưới"
    k=(s,m.name,b)
    if k not in _O or _O[k][0] is not bpy.context.scene:
        o=box((0,0,-9),s,m,b); bpy.context.view_layer.update(); me=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); bpy.data.objects.remove(o); _O[k]=(bpy.context.scene,me)
    o=bpy.data.objects.new('o',_O[k][1]); bpy.context.collection.objects.link(o); o.location=p
def soi_ray(m,n,seed=3):
    "đá dăm hai bên ray: một viên đá nhân bản cho nhẹ"
    random.seed(seed); me=[]
    for q in range(5):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=.05,location=(0,0,-9)); o=bpy.context.object; [setattr(v,'co',v.co*random.uniform(.7,1.25)) for v in o.data.vertices]; o.data.materials.append(m[q%len(m)]); me.append(o.data)
    for i in range(n): o=bpy.data.objects.new('d',me[i%5]); bpy.context.collection.objects.link(o); o.location=(random.uniform(-4.3,4.3),random.uniform(-.43,.43),.035); o.rotation_euler=[random.uniform(0,6) for _ in'abc']; o.scale=[random.uniform(.7,1.25)]*3
def cot_den(x,y,k): cyl((x,y,.9),.035,1.8,DK,b=0); limb((x,y,1.78),(x+k*.55,y,1.9),.026,DK); box((x+k*.6,y,1.89),(.3,.12,.05),DK,.02); box((x+k*.6,y,1.86),(.22,.08,.02),mat('FFF3C9',.3,.3,1.5),.005)
def rao_tau(k):
    "gác chắn: trụ, đèn đỏ đôi, cần chắn sọc đỏ trắng dựng dọc lề"
    x,y=k*3.45,k*-.75; box((x,y,.2),(.3,.26,.4),'E9ECEF',.03); cyl((x,y,.7),.035,.9,'E9ECEF',b=0); box((x,y-.02,1.08),(.46,.08,.2),SM,.05)
    for j in(-1,1): ball((x+j*.115,y-.07,1.08),.07,mat('D92A20',.2,.6,.5)); cyl((x+j*.115,y-.05,1.1),.09,.06,SM,r=(90,0,0),b=.01)
def pho():
    "phố nhìn từ trên: mặt nhựa có vân, bãi đỗ lát đá có vạch kẻ ô, đường tàu rải đá dăm, vỉa hè gạch và bồn cỏ"
    world('D5E3F7',.5); nhua=san('474C55','5B616B',9,.9,.35); da=san('C9C4B8','D9D4C8',7,.75,.15); vach=mat('F3F4F1',.6,.1); be=san('D8D5CC','E6E3DB',6,.8,.1)
    box((0,0,-.1),(16,26,.2),nhua,0)
    for k in(-1,1):
        box((0,k*2.5,.0),(6.44,4.4,.09),be,.04); box((0,k*2.5,.022),(6.16,4.12,.07),mat('A7A294',.9,0),0)      # bó vỉa thấp quanh bãi
        for i in range(12):
            for j in range(8): o_nhanh((-2.75+i*.5,k*2.5-1.75+j*.5,.05),(.488,.488,.022),da,.006)
        for i in range(7):
            for j in range(5): x,y=-3+i,k*2.5-2+j; o_nhanh((x,y,.0625),(.22,.028,.004),vach,0); o_nhanh((x,y,.0625),(.028,.22,.004),vach,0)      # dấu cộng ở góc ô đỗ
    box((0,0,.0),(16,.92,.05),san('7D776F','9A938A',10,.95,.5),.02); soi_ray([mat(c,.9,0) for c in('8E877E','A69E93','78726B','B5ADA1','6B665F')],1500)
    for i in range(-24,25): o_nhanh((i*.33,0,.055),(.15,.78,.07),mat(('8E8B86','99958F')[i%2],.85,0),.015)        # tà vẹt bê tông
    for k in(-.25,.25): box((0,k,.1),(16,.085,.03),mat('6E4B3A',.6,.1),.005); box((0,k,.145),(16,.05,.07),mat('BFC7CF',.22,.4,metal=.9),.015); [o_nhanh((i*.33,k+q*.06,.105),(.06,.04,.03),mat('3A3F4B'),.006) for i in range(-13,14) for q in(-1,1)]
    for i in range(-4,5):
        for k in(-1,1): box((i*.95,k*5.25,.004),(.5,.055,.01),mat('F0EFE6',.7,0),0)
    for k in(-1,1): [box((s*3.28,k*2.5,.004),(.035,4.5,.01),mat('E8B933',.7,0),0) for s in(-1,1)]
    # vỉa hè sau và trước: gạch con sâu hai tông, bó vỉa đá, bồn cỏ
    ga=[san('C98F6E','D9A382',6,.8,.12),san('BE8463','CF9876',6,.8,.12)]
    for y0,y1,q in((6.12,8.4,1),(-8.6,-6.12,-1)):
        box((0,(y0+y1)/2,.05),(16,y1-y0,.2),mat('A98468',.9,0),0); ny=int((y1-y0)/.31)+(q<0)*2
        for i in range(30):
            for j in range(ny): o_nhanh((-4.5+i*.31+(j%2)*.155,y0+.155+j*.31 if q>0 else y1-.155-j*.31,.15),(.298,.298,.03),ga[(i*7+j*3)%5<2],.008)
    for k in(-1,1): [o_nhanh((-4.5+i*.75,k*6.03,.1),(.735,.17,.24),be,.03) for i in range(13)]
    x=-4.5
    for i,(w,h,c) in enumerate(((1.5,2.5,'E9B94E'),(1.35,2.0,'D98C6E'),(1.6,2.8,'EFE3C2'),(1.35,2.2,'86B8A6'),(1.5,2.7,'E3A552'),(1.4,2.1,'E8D7B4'),(1.5,2.5,'CF7F74'))): house(x+w/2,w,h,c,8.0,('1F6B4F','35618F')[i%2]); x+=w+.03
    for i,x in enumerate((-3.0,0,3.0)):
        box((x,6.72,.2),(1.5,.62,.16),be,.04); box((x,6.72,.27),(1.36,.48,.06),san('4E9A46','6BB457',12,.95,.6),.02); bush(x-.32,6.74,.8,i+2,PI); bush(x+.34,6.7,.7,i+9,YE)
    for x,k in((-1.5,1),(1.5,-1)): cot_den(x,6.35,k)
    for x in(-3.1,3.1): box((x,-7.0,.2),(2.0,1.2,.16),be,.05); box((x,-7.0,.27),(1.84,1.04,.06),san('4E9A46','6BB457',12,.95,.6),.02); bush(x-.4,-6.9,1.1,int(x)+20,YE); bush(x+.45,-7.1,.9,int(x)+31,PI)
    for k in(-1,1): rao_tau(k)
    sun(3.2,(36,20,-32),(1,.95,.86)); e=math.radians(68); cam((0,-20*math.cos(e),20*math.sin(e)),(0,0,0),7.4*1600/720)
def towr(p,s):
    with G(p,(0,0,0),s):
        ball((0,0,-.15),(2.6,1.3,.45),'5FA84A'); w='D8CDB4'
        for z,a,b,h in((.75,1.5,1.0,1.0),(1.72,1.15,.8,.75),(2.45,.75,.6,.6)):
            box((0,0,z),(a,b,h),w,.03); n={1.5:3,1.15:3,.75:1}[a]
            for i in range(n): cyl(((i-(n-1)/2)*a/n*.95,-b/2,z-.05),.13,.06,'5A4C3E',r=(90,0,0),b=0); box(((i-(n-1)/2)*a/n*.95,-b/2,z-.22),(.26,.06,.35),'5A4C3E',0)
            box((0,0,z+h/2+.04),(a+.2,b+.2,.12),'9C6B4E',.03)
        cyl((0,0,3.0),.62,.5,'9C6B4E',r2=.08,b=.02,v=4,r=(0,0,45)); ball((0,0,3.3),.1,RE)
        for x,y in((-1.7,.2),(1.8,.1),(1.4,.6)): leafy((x,y,.1),.6,seed=int(x*3)+9)
def ho(ch=0):
    world('8CCBFF',.9)
    # trời có dải mây, hồ, hàng cây
    n=bpy.context.scene.world.node_tree
    box((0,60,-.3),(240,120,.2),mat('3FB3C8',.08,.9),0)
    for i in range(34): leafy((-26+i*1.55,34+math.sin(i*2)*1.6,-.1),1.9+.35*math.sin(i*1.7),('4DB45A','69C96B','36984C') if i%4 else ('FF9BB8','FFB3C9','F47FA2'),seed=i)
    box((0,37,-.1),(80,5,.6),'7CC960',0)
    for i,(x,w,h,c) in enumerate(((-15,3.4,6.5,'FFE1A8'),(-11.5,3,5.2,'FFC4A3'),(11,3.2,6.2,'BFE3D6'),(14.6,3.4,5.4,'FFE9C4'),(18.4,3,6.8,'F9C784'),(-19,3.3,5.6,'D8E6F5'))): box((x,42,h/2),(w,3,h),c,.08); box((x,42,h+.15),(w+.3,3.3,.35),'C75B3B',.05)
    for x,y,z,q in((-10,52,17,2.0),(9,54,21,2.7),(-3,57,28,2.1),(15,57,30,1.8),(-15,57,34,2.2)):
        for j,(a,b,c) in enumerate(((0,0,1),(-1.3,-.2,.75),(1.3,-.15,.8),(.4,.5,.8),(-.5,.4,.7))): ball((x+a*q,y,z+b*q),(c*q*1.1,1,c*q*.8),mat('FFFFFF',.9,0,.55))
    towr((-.2,19,-.05),1.25)
    for i in range(13):
        x=3.6+i*.62; z=.35+.75*math.sin(math.pi*(i+2)/16); box((x,16,z),(.66,.8,.1),'F0402F',.02,r=(0,-math.degrees(math.cos(math.pi*(i+2)/16))*.24*.8,0)); 
        for y in(-.36,.36): box((x,16+y,z+.27),(.07,.06,.45),'F0402F',0); 
        box((x,15.62,z+.48),(.68,.06,.06),'C62A20',0)
        if i%2: box((x,16,z-.6),(.09,.5,1.2),'C62A20',0)
    if ch:
        box((0,-2,-.3),(80,30,.4),'7CC960',0); sun(3.0,(52,-16,-30)); cam((0,-6.4,3.1),(0,8,2.55),lens=26.4); return
    box((0,4,-.12),(7.4,24,.3),'E2CFAF',.05)
    for y in range(-7,17):
        for x in range(-3,4): box((x*1.0+(y%2)*.0,y*1.0,.035),(.94,.94,.03),('EBDCC0','E0CDA9','E6D5B5')[(x*3+y*5)%3],.02)
    for k in(-1,1):
        box((k*3.75,4,.06),(.3,24,.3),'F5EEDF',.05); box((k*6.9,4,-.05),(6,24,.25),'6DB35A',.05)
    for i,(x,y,s) in enumerate(((-5.0,1.5,1.5),(5.2,3,1.6),(-5.4,7.5,1.7),(5.6,9.5,1.6),(-5.6,13.5,1.5),(6.0,15,1.3))): leafy((x,y,0),s,seed=i+3,h=1.7)
    for y in(4.5,10.5):
        for k in(-1,1): cyl((k*4.0,y,1.2),.06,2.4,DK,b=0); ball((k*4.0,y,2.5),.2,mat('FFF3C4',.3,.3,1.0))
    at(bench,(-4.35,4.5,.05),70,.8)
    sun(3.0,(52,-16,-30)); cam((0,-6.4,3.1),(0,8,2.55),lens=26.4)
def go():
    "gỗ mật ong có vân; lòng ô càng sâu càng sáng ngà, mép ô bo mềm bằng nút Bevel nên không còn đường kẻ"
    m=bpy.data.materials.new('go'); m.use_nodes=True; nt=m.node_tree; N=nt.nodes; L=nt.links.new; b=N.get('Principled BSDF')
    ge=N.new('ShaderNodeNewGeometry'); mp=N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value=(.5,3.4,1.2); L(ge.outputs['Position'],mp.inputs['Vector'])
    no=N.new('ShaderNodeTexNoise'); no.inputs['Scale'].default_value=1.7; no.inputs['Detail'].default_value=5; no.inputs['Distortion'].default_value=1.1; L(mp.outputs[0],no.inputs['Vector'])
    r=N.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position=.32; r.color_ramp.elements[0].color=C('CB8848'); r.color_ramp.elements[1].position=.7; r.color_ramp.elements[1].color=C('E6AE6C'); L(no.outputs[0],r.inputs[0])
    r2=N.new('ShaderNodeValToRGB'); r2.color_ramp.elements[0].position=.32; r2.color_ramp.elements[0].color=C('F1D3A2'); r2.color_ramp.elements[1].position=.7; r2.color_ramp.elements[1].color=C('FAE6C2'); L(no.outputs[0],r2.inputs[0])
    sp=N.new('ShaderNodeSeparateXYZ'); L(ge.outputs['Position'],sp.inputs[0]); mr=N.new('ShaderNodeMapRange'); mr.interpolation_type='SMOOTHSTEP'; mr.inputs[1].default_value=.27; mr.inputs[2].default_value=.12; L(sp.outputs[2],mr.inputs[0])
    up=N.new('ShaderNodeSeparateXYZ'); L(ge.outputs['Normal'],up.inputs[0]); gt=N.new('ShaderNodeMath'); gt.operation='GREATER_THAN'; gt.inputs[1].default_value=-.5
    mx=N.new('ShaderNodeMix'); mx.data_type='RGBA'; L(mr.outputs[0],mx.inputs[0]); L(r.outputs[0],mx.inputs[6]); L(r2.outputs[0],mx.inputs[7]); L(mx.outputs[2],b.inputs['Base Color'])
    be=N.new('ShaderNodeBevel'); be.samples=8; be.inputs[0].default_value=.055; L(be.outputs[0],b.inputs['Normal'])
    b.inputs['Roughness'].default_value=.42; b.inputs['Coat Weight'].default_value=.3; b.inputs['Coat Roughness'].default_value=.25; return m
def da_mai():
    "mặt đá mài lốm đốm như ghế đá công viên"
    m=bpy.data.materials.new('da'); m.use_nodes=True; nt=m.node_tree; N=nt.nodes; L=nt.links.new; b=N.get('Principled BSDF'); tc=N.new('ShaderNodeTexCoord'); v=N.new('ShaderNodeTexVoronoi'); v.inputs['Scale'].default_value=11; L(tc.outputs['Object'],v.inputs['Vector'])
    r=N.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position=.17; r.color_ramp.elements[0].color=(1,1,1,1); r.color_ramp.elements[1].position=.24; r.color_ramp.elements[1].color=(0,0,0,1); L(v.outputs['Distance'],r.inputs[0])
    h=N.new('ShaderNodeValToRGB'); h.color_ramp.interpolation='CONSTANT'; e=h.color_ramp.elements; e[0].color=C('B9C3C9'); e[1].position=.35; e[1].color=C('F7F4EC'); q=e.new(.7); q.color=C('D9B79A'); L(v.outputs['Color'],h.inputs[0])
    mx=N.new('ShaderNodeMix'); mx.data_type='RGBA'; L(r.outputs[0],mx.inputs[0]); mx.inputs[6].default_value=C('DAD8CF'); L(h.outputs[0],mx.inputs[7]); L(mx.outputs[2],b.inputs['Base Color']); b.inputs['Roughness'].default_value=.4; b.inputs['Coat Weight'].default_value=.3; return m
def ban():
    "bàn ô ăn quan khoét từ một khúc gỗ liền: hai đầu tròn, mười ô lòng chảo, hai ô quan nửa bầu dục"
    def dat(P,d,z,bv,m): o=shape(P,d,m,bv,p=(0,0,z),r=(0,0,0)); return o
    def hoa(cu):
        import bmesh
        bpy.context.view_layer.update(); me=bpy.data.meshes.new_from_object(cu.evaluated_get(bpy.context.evaluated_depsgraph_get())); o=bpy.data.objects.new('b',me); bpy.context.collection.objects.link(o); o.matrix_world=cu.matrix_world.copy(); bpy.data.objects.remove(cu)
        bm=bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=1e-4); bmesh.ops.recalc_face_normals(bm,faces=bm.faces); bm.to_mesh(me); return o
    def tron(cx,cy,w,h,r,n=10): return [(cx+sx*(w/2-r)+r*math.cos(a+k*math.pi/2/n),cy+sy*(h/2-r)+r*math.sin(a+k*math.pi/2/n)) for sx,sy,a in((1,1,0),(-1,1,math.pi/2),(-1,-1,math.pi),(1,-1,1.5*math.pi)) for k in range(n+1)]
    g=go(); E=lambda k,x0,a,b,n=40:[(k*(x0+a*math.sin(t)),b*math.cos(t)) for t in[i*math.pi/n for i in range(n+1)]]
    vien=E(1,2.6,.86,1.86)+E(-1,2.6,.86,1.86)[::-1]
    o=hoa(dat(vien,.16,.14,.08,g)); cs=[]
    for i in range(5):
        for j in(-1,1): cs.append(hoa(dat(tron(-2+i,j*.83,.62,1.24,.2),.12,.27,.13,g)))
    for k in(-1,1): P=E(k,2.74,.42,1.3); cs.append(hoa(dat(P if k<0 else P[::-1],.12,.27,.13,g)))
    for c in cs: m=o.modifiers.new('k','BOOLEAN'); m.object=c; m.operation='DIFFERENCE'; m.solver='EXACT'; c.hide_render=True
    fin(o,g)
    try: bpy.context.view_layer.objects.active=o; o.select_set(True); bpy.ops.object.shade_auto_smooth(angle=.6)
    except Exception: pass
def do_trang():
    "cốc trà đá, vài bông hoa rụng cho mặt bàn đỡ trống"
    at(trada,(-2.62,-3.3,-.1),0,.62); at(lambda:shape(tron5(),.05,'FF9BB8',.05,p=(0,0,.05),r=(0,0,0),s=.26),(2.45,-2.95,-.1)); at(lambda:shape(tron5(),.05,'FFC1D3',.05,p=(0,0,.05),r=(0,0,30),s=.2),(2.9,-3.6,-.1)); [ball(p,.06,YE,seg=16) for p in((2.45,-2.95,.03),(2.9,-3.6,.03))]
def tron5(): return [((.62+.38*abs(math.cos(2.5*t)))*math.cos(t),(.62+.38*abs(math.cos(2.5*t)))*math.sin(t)) for t in[i*math.pi/40 for i in range(80)]]
BW=[]
def ghe_da(cv=0):
    "bàn đá nhìn chéo từ trên: ô cao rộng, viền đồng, sỏi to dễ đếm"
    world('CDE6FF',.55); box((0,9,-1.6),(50,40,.2),mat('7CC662',.8,0),0)
    for i in range(12): leafy((-10+i*1.9,12.5+(i%3)*1.2,-1.5),2.2,seed=i,h=1.5)
    box((0,6.6,-1.45),(40,2.6,.08),mat('F0DDB9',.8,0),.02)
    for x in(-3.6,3.6): cyl((x,8.4,.6),.07,4.0,DK,b=0); ball((x,8.4,2.7),.3,mat('FFF3C4',.3,.3,1.2))
    for i,x in enumerate((-4.6,4.7)): bush(x,5.2,2.0,i+4,(PI,YE)[i%2])
    box((0,-.9,-.35),(9.4,8.2,.5),da_mai(),.24)
    ban(); do_trang()
    sun(2.7,(40,14,-30),(1,.95,.85)); light((0,-7,8),(0,0,0),6,160)
    cam((0,-7.2,13.2),(0,1.02,.0),lens=34)
    bpy.context.view_layer.update()
    if cv:
        at(lambda:person(**P['ong_cu'],mood=2),(-1.5,3.4,-1.0),-8,1.5); at(lambda:person(**P['ba_cu'],mood=2),(1.6,3.4,-1.0),8,1.5)
        random.seed(8)
        for x in range(5):
            for y in(-.83,.83):
                for j in range(5): ball((-2+x+random.uniform(-.25,.25),y+random.uniform(-.5,.5),.28),(.17,.15,.12),('E5383B','2F7DE1','FFC928','3DAA4C','F5F5F5')[random.randrange(5)],seg=20)
        for k in(-1,1): ball((k*3.1,0,.36),(.36,.44,.28),'E8A317')
    else:
        sc=bpy.context.scene; pr=lambda x,y,z=.2:[round(v,1) for v in (lambda c:(c.x*720,(1-c.y)*1600))(wcv(sc,sc.camera,V((x,y,z))))]
        json.dump(dict(o=[pr(-2+i,-.83) for i in range(5)]+[pr(2.96,0)]+[pr(2-i,.83) for i in range(5)]+[pr(-2.96,0)],goc=[pr(-2.6,-1.75),pr(2.6,-1.75),pr(2.6,1.75),pr(-2.6,1.75)]),open('out/board.json','w'))
def phong_choi():
    "tường phòng êm, để kệ và đồ chơi phía trước nổi hẳn lên"
    world('DCE8FF',.7); box((0,3.2,6),(16,.2,18),'8FB6F2',0)
    for i in range(-7,8): box((i*.9,3.09,6),(.42,.02,18),mat('9BC0F6',.8,0),0)
    box((0,3.02,1.5),(16,.12,.34),WH,.04); box((0,3.05,.7),(16,.08,1.5),'F4F7FF',.02); box((0,0,-.1),(16,8,.2),mat('E3B381',.45,.4),0)
    for i in range(-8,9): box((i*.9,0,.005),(.03,8,.012),'C99461',0)
    P=[(-3.6+i*.6,2.85,8.6-.5*math.sin(i/12*math.pi)) for i in range(13)]; tube(P,.025,WH)
    for i,p in enumerate(P): shape([(-.2,.0),(.2,0),(0,-.42)],.03,(YE,'FF8A8A',TE,'B892FF')[i%4],.015,p=(p[0],2.8,p[2]))
    at(plant,(-2.9,1.2,0),0,1.0); at(teddy,(2.8,1.0,0),-12,.85)
    sun(2.4,(46,-14,-28)); light((0,-5,8),(0,2,4),6,300); cam((0,-11.6,4.7),(0,0,3.75),lens=34)
def quan():
    world('FFE9C9',.7); box((0,4,2.5),(16,.3,19),mat('F2BE55',.8,0,bump=1.2),0); box((0,0,-.1),(16,12,.2),'C9B79A',0)
    box((0,3.8,.35),(16,.1,.8),'C98E35',.02)
    for x in(-2.9,2.9):
        box((x,3.8,3.5),(1.75,.15,2.4),'2E7D5B',.03); box((x,3.72,3.5),(.05,.1,2.4),'1F5B41',0)
        for i in range(8):
            for k in(-.43,.43): box((x+k,3.7,2.55+i*.27),(.7,.08,.16),'3C9A72',.02,r=(25,0,0))
    # mái bạt
    for i in range(10): box((-4.05+i*.9,2.6,5.75),(.9,2.6,.1),(RE if i%2 else 'FFF6E8'),.02,r=(22,0,0))
    for i in range(10): cyl((-4.05+i*.9,1.42,5.22),.45,.09,(RE if i%2 else 'FFF6E8'),r=(90,0,0),b=.02)
    box((0,1.75,6.55),(5.2,.2,1.05),'2B5D3F',.12); text('TRÀ ĐÁ CÔ BA',(0,1.6,6.52),.72,mat('FFF3C9',.4,.2,.35),.04,.01)
    for x,z in((-3.6,4.5),(3.6,4.5),(-1.3,4.75),(1.3,4.75)): at(lantern,(x,1.6,z-.6),0,.55)
    leafy((-4.3,2.2,0),1.6,h=2.6,seed=2); at(plant,(4.0,2.8,0),0,1.4); at(plant,(-3.7,2.6,0),0,1.1)
    sun(2.3,(50,-18,-24)); light((0,-6,6),(0,2,2),5,420,(1,.9,.75)); cam((0,-12.5,4.0),(0,0,3.05),lens=34.4)
def ke():
    w='F7F9FC'
    box((0,.45,.62),(3.3,.08,1.3),'BFD3F2',.02)
    for z in(0,): box((0,0,z),(3.5,1.0,.13),w,.05)
    box((0,0,1.3),(3.5,1.0,.13),w,.05)
    for x in(-1.7,1.7): box((x,0,.65),(.12,1.0,1.4),w,.04)
    studio(.9); cam((0,-8,2.2),(0,0,.65),3.6); 
def quay():
    m=mat('B9743C',.45,.4)
    for i in range(9): box((0,-2.3+i*.62,0),(9,.6,.2),('B9743C','C27E45','AF6B34')[i%3],.04)
    box((0,3.05,.05),(9.2,.26,.34),'8E5527',.06)
    sun(2.6,(40,14,-20)); cam((0,-3.8,9),(0,.35,0),6.4)
def soi():
    pass
SC=dict(ho_chay=(lambda:ho(1),720,1600,0),phong_choi=(phong_choi,720,1600,0),phong=(phong,720,1600,0),pho=(pho,720,1600,0),ho=(ho,720,1600,0),ghe_da=(ghe_da,720,1600,0),ghe_da_bia=(lambda:ghe_da(1),720,1600,0),quan=(quan,720,1600,0),ke=(ke,520,270,1),quay=(quay,720,600,1))
ITEMS=SC
if __name__=='__main__':
    os.makedirs('out/s',exist_ok=True)
    k=float(os.environ.get('K','1'))
    for n in sys.argv[2:] or list(SC):
        f,w,h,t=SC[n]; reset(int(w*k),int(h*k),int(sys.argv[1]),bool(t)); f(); shoot(f'out/s/{n}.png')
