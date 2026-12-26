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
def bush(x,y,s=1,seed=1,fl=None):
    random.seed(seed)
    for i in range(6): a=i*2.4; q=0 if i==0 else .3; ball((x+q*math.cos(a)*s,y+q*math.sin(a)*s,.32*s),.3*s*random.uniform(.85,1.15),('3FA550','57BD63','2F8F46')[i%3],seg=20)
    if fl:
        for i in range(7): a=i*2.1; ball((x+.33*math.cos(a)*s,y+.3*math.sin(a)*s-.08,.55*s),.075*s,fl,seg=12)
def pho():
    "phố nhìn từ trên: bãi gạch sáng có đường tàu cắt ngang giữa hai nửa bãi, nhà phố cổ phía sau"
    world('CFE0FF',.55)
    box((0,0,-.1),(16,26,.2),mat('5C6577',.8,0),0)
    # hai nửa bãi đỗ, gạch sáng
    for k in(-1,1):
        box((0,k*2.5,.0),(6.34,4.3,.07),'FFFFFF',.03); box((0,k*2.5,.025),(6.14,4.1,.06),mat('E9DDC8',.7,0),.02)
        for i in range(6):
            for j in range(4): box((-2.5+i,k*2.5-1.5+j,.055),(.93,.93,.025),mat(('F3E9D6','EADCC2')[(i+j)%2],.6,.1),.03)
    # đường tàu
    box((0,0,.0),(16,.86,.06),mat('8C7B6B',.95,0,bump=.8),.02)
    for i in range(-22,23): box((i*.36,0,.05),(.17,.74,.05),'6B4630',.012)
    for k in(-.24,.24): box((0,k,.1),(16,.06,.06),mat('C9D2DD',.25,.5,metal=.6),.01)
    for i in range(-3,4):
        for k in(-1,1): box((i*1.15,k*5.25,.005),(.6,.09,.012),'FFFFFF',0)
    # vỉa hè sau, nhà
    box((0,7.15,.08),(16,2.3,.26),mat('E7D3B5',.7,.1),.05); box((0,6.02,.1),(16,.14,.3),'F7F1E6',.03)
    x=-4.5
    for i,(w,h,c) in enumerate(((1.5,2.5,'FFC94D'),(1.35,2.0,'FF9E80'),(1.6,2.8,'FFF0C9'),(1.35,2.2,'7FD1BE'),(1.5,2.7,'FFB74D'),(1.4,2.1,'F5E1C0'),(1.5,2.5,'F58F8F'))): house(x+w/2,w,h,c,8.0,('1F7F5C','2E6FB7')[i%2]); x+=w+.03
    for i,x in enumerate((-3.35,-1.15,1.15,3.35)): bush(x,6.75,1.15,i+2,(PI,YE)[i%2])
    for i in range(9): ball((-4+i,6.45,1.35-.18*math.sin((i%3)*1.5)),(.17,.17,.15),mat((RE,YE)[i%2],.3,.5,.6))
    tube([(-4.4+i*.55,6.45,1.55-.16*abs(math.sin(i*1.05))) for i in range(17)],.018,'4A3B33')
    # vỉa hè trước
    box((0,-7.3,.08),(16,2.6,.26),mat('E7D3B5',.7,.1),.05); box((0,-6.02,.1),(16,.14,.3),'F7F1E6',.03)
    for i,x in enumerate((-3.4,3.4)): bush(x,-6.7,1.3,i+20,(YE,PI)[i%2])
    # đèn báo tàu hai đầu
    for k in(-1,1):
        cyl((k*3.45,k*-.75,.5),.05,1.0,WH,b=0); box((k*3.45,k*-.75,1.05),(.5,.14,.24),SM,.05); [ball((k*3.45+j*.12,k*-.75-.08,1.05),.075,mat('FF4B3A',.2,.5,1.2)) for j in(-1,1)]
    sun(3.0,(34,16,-30),(1,.95,.85)); e=math.radians(68); cam((0,-20*math.cos(e),20*math.sin(e)),(0,0,0),7.4*1600/720)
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
BW=[]
def ghe_da(cv=0):
    "bàn đá nhìn chéo từ trên: ô cao rộng, viền đồng, sỏi to dễ đếm"
    world('CDE6FF',.55); box((0,9,-1.6),(50,40,.2),mat('7CC662',.8,0),0)
    for i in range(12): leafy((-10+i*1.9,12.5+(i%3)*1.2,-1.5),2.2,seed=i,h=1.5)
    box((0,6.6,-1.45),(40,2.6,.08),mat('F0DDB9',.8,0),.02)
    for x in(-3.6,3.6): cyl((x,8.4,.6),.07,4.0,DK,b=0); ball((x,8.4,2.7),.3,mat('FFF3C4',.3,.3,1.2))
    for i,x in enumerate((-4.6,4.7)): bush(x,5.2,2.0,i+4,(PI,YE)[i%2])
    m=mat('8FA3B5',.55,.25); box((0,-.9,-.35),(9.4,8.2,.5),m,.22); box((0,-.9,-.09),(8.9,7.7,.05),mat('A9BBCB',.5,.3),.02)
    # khung bàn cờ gỗ
    fr=mat('9C5B2E',.35,.6); ho=mat('F6E2BC',.5,.3)
    cu=box((0,0,.0),(5.3,3.7,.26),fr,.1)
    for k in(-1,1): o=cyl((k*2.62,0,.0),1.85,.26,fr,b=.05,v=72); o.scale=(.43,1,1)
    for k in(-1,1): o=cyl((k*2.62,0,.09),1.68,.12,mat('E9A53A',.4,.5),b=.03,v=72); o.scale=(.4,1,1)
    box((0,0,.1),(5.14,3.4,.14),fr,.02)
    for i in range(5):
        for j in(-1,1): box((-2+i,j*.83,.14),(.9,1.52,.1),ho if (i+(j>0))%2 else mat('FFF0D2',.5,.3),.09)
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
