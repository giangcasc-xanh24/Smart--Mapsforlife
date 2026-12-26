from items import *
SK=('F2BE93','E8A777','F6CDA6')
def hair(kind,c):
    if kind=='ngan': # nam tóc ngắn
        ball((0,.07,2.2),(.53,.5,.4),c); ball((0,.2,2.0),(.51,.42,.45),c); 
        for x,r in((-.28,-20),(0,5),(.25,28)): ball((x,-.34,2.42),(.22,.16,.13),c,r=(-20,r,0))
    if kind=='dai':
        ball((0,.08,2.2),(.56,.52,.42),c); ball((0,.26,1.8),(.55,.32,.62),c)
        for k in(-1,1): ball((k*.46,-.02,1.86),(.14,.22,.5),c,r=(0,k*-6,0)); ball((k*.24,-.38,2.38),(.29,.14,.14),c,r=(-25,k*26,0))
    if kind=='bui':
        ball((0,.08,2.2),(.54,.5,.4),c); ball((0,.2,2.02),(.51,.4,.42),c); ball((0,.25,2.72),.25,c)
        for k in(-1,1): ball((k*.24,-.37,2.38),(.29,.14,.12),c,r=(-25,k*22,0))
    if kind=='duoi':
        ball((0,.08,2.2),(.54,.5,.4),c); ball((0,.2,2.02),(.51,.4,.42),c); limb((.18,.5,2.42),(.72,.45,1.72),.17,c,.06); ball((.05,-.36,2.38),(.42,.15,.13),c,r=(-25,14,0))
    if kind=='mu':
        ball((0,.2,1.98),(.52,.36,.36),c)
        for k in(-1,1): ball((k*.46,-.06,2.0),(.09,.14,.2),c)
    if kind=='hoi':
        for k in(-1,1): ball((k*.44,.08,2.02),(.15,.3,.25),c)
        ball((0,.35,2.05),(.46,.25,.3),c)
def person(sk=SK[0],hr=('ngan','2B2226'),top='2F7DE1',bot='3B4256',mood=1,glasses=0,hat=None,beard=None,stache=None,brow='2B2226',collar=None,tie=None,band=None,extra=None,blush=1,arms='down'):
    # đầu
    ball((0,0,2.02),(.52,.47,.5),sk)
    for k in(-1,1): ball((k*.52,.02,1.98),(.09,.07,.12),sk)
    ball((0,-.48,1.94),(.07,.07,.06),sk)
    for k in(-1,1):
        if mood==2: tube([(k*.2-.09,-.46,2.03),(k*.2,-.475,2.11),(k*.2+.09,-.46,2.03)],.022,SM)
        else:
            ball((k*.2,-.435,2.05),(.062,.045,.088),mat(SM,.1,1)); ball((k*.2-.02,-.475,2.085),.02,mat('FFFFFF',.2,0,.6))
        z=2.235; tilt={0:-14,1:8,2:10,3:-24}[mood]
        with G((k*.2,-.43,z),(0,k*tilt,0)): ball((0,0,0),(.1,.03,.026),brow)
        if blush: ball((k*.32,-.375,1.89),(.085,.03,.055),mat('FF9C93',.6,0))
    if mood==1: tube([(-.13,-.455,1.82),(-.06,-.475,1.765),(.06,-.475,1.765),(.13,-.455,1.82)],.022,'9B3A34')
    if mood==2: ball((0,-.435,1.79),(.14,.06,.09),'8E2B2B'); ball((0,-.475,1.835),(.105,.03,.03),WH)
    if mood in(0,3): tube([(-.11,-.455,1.765),(-.05,-.475,1.81),(.05,-.475,1.81),(.11,-.455,1.765)],.022,'9B3A34')
    hair(*hr)
    if glasses:
        for k in(-1,1): tor((k*.2,-.5,2.05),.135,.018,SM,r=(90,0,0))
        limb((-.065,-.51,2.06),(.065,-.51,2.06),.016,SM)
    if stache:
        for k in(-1,1): ball((k*.09,-.49,1.87),(.11,.04,.04),stache,r=(0,k*18,0))
    if beard: ball((0,-.32,1.6),(.22,.14,.27),beard); ball((0,-.4,1.7),(.17,.1,.1),beard)
    if hat=='non':
        with G((0,.02,2.28),(-4,0,0),.98): cone_hat()
    if hat=='luoi': ball((0,.05,2.33),(.55,.52,.34),top); ball((0,-.5,2.33),(.36,.34,.05),top,r=(10,0,0)); ball((0,.05,2.67),.05,WH)
    if hat=='bh': ball((0,.1,2.36),(.6,.56,.42),mat(extra or 'FF7A00',.15,1)); ball((0,-.36,2.36),(.42,.3,.05),SM,r=(12,0,0)); ball((0,.1,2.76),(.09,.3,.04),WH)
    if band: tor((0,.02,2.33),.485,.055,band,s=(1.04,.98,1))
    # thân
    cyl((0,0,1.5),.13,.2,sk,b=0)
    ball((0,.02,1.05),(.47,.34,.5),top); ball((0,.02,.78),(.44,.34,.34),top)
    if arms=='down':
        for k in(-1,1): limb((k*.41,0,1.26),(k*.6,-.05,.8),.14,top,.12); ball((k*.62,-.08,.68),.125,sk)
    if arms=='wave':
        limb((.41,0,1.26),(.6,-.05,.8),.14,top,.12); ball((.62,-.08,.68),.125,sk); limb((-.41,0,1.26),(-.74,-.12,1.5),.14,top,.12); ball((-.8,-.16,1.64),.135,sk)
    if arms=='hold':
        for k in(-1,1): limb((k*.41,0,1.26),(k*.5,-.28,.92),.14,top,.12); ball((k*.36,-.46,.95),.125,sk)
    if collar:
        for k in(-1,1): box((k*.12,-.3,1.42),(.2,.06,.13),collar,.03,r=(-28,k*30,0))
    if tie: shape([(-.05,.1),(.05,.1),(.1,-.36),(0,-.48),(-.1,-.36)],.04,tie,.02,p=(0,-.35,1.3),r=(80,0,0))
    if bot: ball((0,.02,.5),(.43,.34,.26),bot)
P=dict(
 van_phong=dict(top='F5F7FA',bot='3B4256',collar='FFFFFF',tie='2F7DE1',glasses=1),
 chi_ke=dict(top='FF7FA8',bot='4A4E69',hr=('dai','3A2420'),collar='FFFFFF'),
 ong_cu=dict(sk=SK[1],top='A9774A',bot='6B4A32',hr=('hoi','F1F1F1'),beard='F6F6F6',brow='EDEDED',stache='F6F6F6',blush=0),
 ba_cu=dict(top='7C4DA8',bot='3E2D54',hr=('bui','E6E6EA'),brow='BDBDC4',glasses=1),
 chay_bo=dict(top='FF6B1A',bot='222831',hr=('duoi','3A2420'),band='25B8B0'),
 gym=dict(sk=SK[1],top='22262F',bot='E5383B',band='E5383B'),
 shipper=dict(sk=SK[1],top='0FA958',bot='3A3F4B',hr=('mu','241C1F'),hat='bh',extra='0FA958'),
 sinh_vien=dict(top='FFC928',bot='2F7DE1',hr=('mu','5A3A22'),hat='luoi'),
 co_ban_hang=dict(top='B5484F',bot='2D2A32',hr=('bui','241C1F'),hat='non'),
 bac_ho=dict(sk=SK[1],top='3E7C59',bot='2C3E35',hr=('hoi','4B4B4F'),stache='4B4B4F',glasses=1,blush=0),
)
P['kien_tuong']=P.pop('bac_ho')
MOOD={'':1,'_vui':2,'_buon':3}
ITEMS={n+m:(lambda n=n,m=m:person(**dict(P[n],mood=MOOD[m],arms='wave' if m=='_vui' else 'down'))) for n in P for m in MOOD}
if __name__=='__main__':
    os.makedirs('out/c',exist_ok=True)
    for n in sys.argv[2:] or list(ITEMS):
        reset(540,720,int(sys.argv[1])); ITEMS[n](); studio(); cam((.7,-8,2.6),(0,0,1.56),2.98); shoot(f'out/c/{n}.png')
