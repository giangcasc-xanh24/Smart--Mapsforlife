from chars import *
def leg(x,hipz,a,kn,sh,bot,sk):
    # a: góc đùi (độ, + = ra trước/-y), kn: gập gối
    q=math.radians(a); h=V((x,0,hipz)); k=h+V((0,-math.sin(q)*.42,-math.cos(q)*.42)); q2=q-math.radians(kn); f=k+V((0,-math.sin(q2)*.42,-math.cos(q2)*.42))
    limb(h,h.lerp(k,.75),.165,bot,.14); limb(k,f,.115,sk,.09); ball(k,.12,sk)
    with G(tuple(f+V((0,-.06,-.03))),(math.degrees(-q2)*.9,0,0)): ball((0,-.06,0),(.12,.23,.1),sh); box((0,-.06,-.075),(.21,.42,.06),WH,.03)
def arm(x,a,sk,top):
    q=math.radians(a); s=V((x*.42,0,1.22)); e=s+V((x*.1,-math.sin(q)*.34,-math.cos(q)*.34)); q2=q+math.radians(85); h=e+V((-x*.06,-math.sin(q2)*.3,-math.cos(q2)*.3))
    limb(s,s.lerp(e,.5),.125,top); limb(e,h,.095,sk,.085); limb(s.lerp(e,.5),e,.1,sk); ball(h,.12,sk)
def run(ph,pose='run',**o):
    sk,top,bot,sh=o['sk'],o['top'],o['bot'],o['sh']
    s=math.sin(ph); lift=.07*abs(math.cos(ph))
    with G((0,0,.42+lift)if pose=='run' else (0,0,.62) if pose=='nhay' else (0,.1,.05),(8,0,0) if pose!='truot' else (-52,0,0)) as g:
        ball((0,.02,.98),(.42,.31,.46),top); ball((0,.02,.68),(.37,.31,.28),bot); cyl((0,0,1.42),.12,.2,sk,b=0)
        with G((0,-.02,-.22)):
            ball((0,0,2.02),(.5,.46,.48),sk); hair(*o['hr']); tor((0,.02,2.3),.48,.055,o['band'],s=(1.04,.98,1))
            for k in(-1,1): ball((k*.5,.02,1.98),(.09,.07,.12),sk)
        if o.get('num'): text('24',(0,.335,1.05),.4,WH,.02,.01,r=(90,0,180))
        if pose=='run':
            leg(-.19,.62,s*48,30+42*(1-math.cos(ph-1.2))/1,sh,bot,sk) ; leg(.19,.62,-s*48,30+42*(1+math.cos(ph-1.2))/1,sh,bot,sk)
            arm(-1,-s*48,sk,top); arm(1,s*48,sk,top)
        elif pose=='nhay':
            leg(-.19,.62,62,95,sh,bot,sk); leg(.19,.62,-20,70,sh,bot,sk); arm(-1,-120,sk,top); arm(1,70,sk,top)
        else:
            leg(-.19,.62,78,15,sh,bot,sk); leg(.19,.62,60,55,sh,bot,sk); arm(-1,-50,sk,top); arm(1,-60,sk,top)
W=dict(co=dict(sk=SK[0],top='FF6B1A',bot='222831',sh='25B8B0',hr=('duoi','3A2420'),band='25B8B0',num=1),anh=dict(sk=SK[1],top='1F9D55',bot='1D2430',sh='FFC928',hr=('ngan','241C1F'),band='E5383B',num=1))
ITEMS={}
for w in W:
    for i in range(8): ITEMS[f'{w}_{i}']=(w,i*math.pi/4,'run')
    ITEMS[f'{w}_nhay']=(w,0,'nhay'); ITEMS[f'{w}_truot']=(w,0,'truot')
if __name__=='__main__':
    os.makedirs('out/r',exist_ok=True)
    for n in sys.argv[2:] or list(ITEMS):
        w,ph,po=ITEMS[n]; reset(240,320,int(sys.argv[1])); run(ph,po,**W[w]); light((-3,5,6),(0,0,1),3,460); light((4,4,3),(0,0,1),4,150,(.8,.9,1)); light((0,-5,4),(0,0,1),3,220,(1,.92,.8)); cam((0,8,3.6),(0,0,1.47),3.45); shoot(f'out/r/{n}.png')
