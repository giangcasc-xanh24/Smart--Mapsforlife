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
    box((x,y-.51,.5),(w*.62,.08,.95),'5C3A26',.02); box((x,y-.7,1.12),(w*.95,.5,.07),(RE,YE,BL,GR)[int(abs(x)*3)%4],.02,r=(18,0,0))
def pho():
    world('CFE4FF',.7)
    box((0,0,-.1),(16,22,.2),mat('7C838E',.85,0),0); box((0,0,.0),(6.12,8.12,.03),mat('8F97A3',.85,0),.01)
    for i in range(7): box((-3+i,0,.02),(.035,8,.012),'E9EDF2',0)
    for i in range(9): box((0,-4+i,.02),(6,.035,.012),'E9EDF2',0)
    for i in range(-4,5): box((i*1.0,5.05,.005),(.5,.09,.012),'FFFFFF',0); box((i*1.0,-5.05,.005),(.5,.09,.012),'FFFFFF',0)
    box((0,7.0,.08),(16,2.2,.24),'D7C9B4',.04); box((0,-7.2,.08),(16,2.2,.24),'D7C9B4',.04)
    x=-4.4
    for w,h,c in((1.5,3.9,'F3C24F'),(1.3,3.0,'EFA98A'),(1.55,4.4,'F6E3B2'),(1.3,3.4,'8FC7B5'),(1.5,4.1,'F3B13F'),(1.35,3.1,'E8D5B5'),(1.5,3.7,'F09E7A')): house(x+w/2,w,h*.92,c,7.6); x+=w+.03
    for i,x in enumerate((-3.4,-1.2,1.2,3.4)): leafy((x,6.35,.2),.5,h=.9,seed=i)
    for i,x in enumerate((-3.6,-1.9,2.1,3.7)): leafy((x,-6.7,.2),.62,h=.8,seed=i+7)
    at(bench,(.1,-6.5,.2),0,.75); at(flower,(1.05,-6.6,.2),0,.7); at(flower,(-.9,-6.6,.2),0,.7)
    sun(3.0,(38,14,-30)); e=math.radians(58); cam((0,1.0-20*math.cos(e),20*math.sin(e)),(0,1.0,0),7.83*1600/720)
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
    world('A5D8FF',1.0); 
    box((0,60,-.3),(200,120,.2),mat('58B7C9',.12,.8),0)
    for i in range(26): leafy((-19+i*1.55,30+math.sin(i*2)*1.5,-.1),1.7,seed=i)
    box((0,33,-.1),(60,5,.5),'6DB35A',0)
    for x,y,z,q in((-9,50,17,2.2),(8,52,21,2.6),(-2,55,27,2.0)):
        for j,(a,b,c) in enumerate(((0,0,1),(-1.3,-.2,.75),(1.3,-.15,.8),(.4,.5,.8))): ball((x+a*q,y,z+b*q),(c*q*1.1,1,c*q*.8),mat('FFFFFF',.9,0,.5))
    towr((-.6,19,-.05),1.18)
    # cầu Thê Húc
    for i in range(13):
        x=3.4+i*.62; z=.35+.75*math.sin(math.pi*(i+2)/16); box((x,16,z),(.66,.8,.1),'E5382B',.02,r=(0,-math.degrees(math.cos(math.pi*(i+2)/16))*.24*.8,0)); 
        for y in(-.36,.36): box((x,16+y,z+.27),(.07,.06,.45),'E5382B',0); 
        box((x,15.62,z+.48),(.68,.06,.06),'C62A20',0)
        if i%2: box((x,16,z-.6),(.09,.5,1.2),'C62A20',0)
    if ch:
        box((0,-2,-.3),(60,62,.4),'6DB35A',0); sun(3.0,(52,-16,-30)); cam((0,-6.4,3.1),(0,8,2.55),lens=26.4); return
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
BW=[]
def ghe_da(cv=0):
    world('CDEBFF',.75); box((0,8,-1.3),(40,40,.2),'76BE5F',0)
    for i in range(9): leafy((-8+i*2.0,9.5+(i%3),-1.3),1.9,seed=i,h=1.6)
    leafy((-3.6,4.4,-1.3),1.6,h=2.2,seed=4); leafy((3.8,5.0,-1.3),1.5,h=2.2,seed=6)
    box((0,4.6,-1.18),(30,2.2,.06),'E6D3B0',.02)
    for x in(-2.3,2.4): cyl((x,6.3,.3),.06,3.2,DK,b=0); ball((x,6.3,2.0),.24,mat('FFF3C4',.3,.3,1))
    st=mat('B9C0C6',.75,.05,bump=.6); 
    box((0,0,-.15),(7.6,3.9,.3),st,.13); box((0,0,-.8),(4,2,1.2),'98A1A9',.1); box((0,-2.2,-1.17),(30,2.6,.1),'E6D3B0',.02)
    ln='6B747C'; c0='CFD5DA'
    box((0,0,.01),(5.0,2.7,.03),c0,.02)
    for k in(-1,1): 
        o=cyl((k*2.5,0,.008),1.35,.03,'F1C27A' ,b=0); o.scale=(.72,1,1)
    box((0,0,.04),(5.0,2.7,.05),c0,.01)
    for i in range(6): box((-2.5+i,0,.06),(.05,2.7,.03),ln,.01)
    for y in(-1.35,0,1.35): box((0,y,.06),(5.05,.05,.03),ln,.01)
    for k in(-1,1): 
        o=tor((k*2.5,0,.02),1.35,.03,ln); o.scale=(.72,1,1)
    if cv:
        at(lambda:person(**P['ong_cu'],mood=2),(-1.3,2.6,-1.0),-8,1.35); at(lambda:person(**P['ba_cu'],mood=2),(1.4,2.6,-1.0),8,1.35)
        random.seed(8)
        for x in range(5):
            for y in(-.67,.67):
                for j in range(4): ball((-2+x+random.uniform(-.25,.25),y+random.uniform(-.4,.4),.12),(.15,.13,.1),('E5383B','2F7DE1','FFC928','3DAA4C','F5F5F5')[random.randrange(5)],seg=16)
        for k in(-1,1): ball((k*2.95,0,.25),(.32,.36,.24),'E8A317')
    sun(2.7,(46,12,-30)); light((0,-6,7),(0,0,0),5,260)
    cam((0,-7.6,8.9),(0,.95,.35),lens=28.8)
    bpy.context.view_layer.update()
    if not cv:
        sc=bpy.context.scene; pr=lambda x,y,z=.05:[round(v,1) for v in (lambda c:(c.x*720,(1-c.y)*1600))(wcv(sc,sc.camera,V((x,y,z))))]
        json.dump(dict(o=[pr(-2+i,-.67) for i in range(5)]+[pr(2.95,0)]+[pr(2-i,.67) for i in range(5)]+[pr(-2.95,0)],goc=[pr(-2.5,-1.35),pr(2.5,-1.35),pr(2.5,1.35),pr(-2.5,1.35)]),open('out/board.json','w'))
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
SC=dict(ho_chay=(lambda:ho(1),720,1600,0),phong=(phong,720,1600,0),pho=(pho,720,1600,0),ho=(ho,720,1600,0),ghe_da=(ghe_da,720,1600,0),ghe_da_bia=(lambda:ghe_da(1),720,1600,0),quan=(quan,720,1600,0),ke=(ke,520,270,1),quay=(quay,720,600,1))
ITEMS=SC
if __name__=='__main__':
    os.makedirs('out/s',exist_ok=True)
    k=float(os.environ.get('K','1'))
    for n in sys.argv[2:] or list(SC):
        f,w,h,t=SC[n]; reset(int(w*k),int(h*k),int(sys.argv[1]),bool(t)); f(); shoot(f'out/s/{n}.png')
