from lib import *
YE,RE,BL,GR,PU,PI,OR,WH,CR,BR,WD,DK,TE='FFC928','E5383B','2F7DE1','3DAA4C','8E5BE8','FF7FA8','FF8A24','FBFBF8','F3E3C3','9A5B34','D99A5B','3A3F4B','25B8B0'
SM='23262E'
def face(x,y,z,s=1,look=0,mouth=1,brow=None):
    for k in(-1,1):
        ball((x+k*.2*s,y,z),(.055*s,.04*s,.075*s),mat(SM,.1,1)); ball((x+k*.2*s-.018*s,y-.035*s,z+.03*s),.018*s,mat('FFFFFF',.2,0,.6))
def bow(p,s,c):
    x,y,z=p
    for k in(-1,1):
        ball((x+k*.21*s,y,z+.05*s),(.21*s,.1*s,.13*s),c,r=(0,-k*24,0))
        box((x+k*.17*s,y-.02,z-.14*s),(.11*s,.05*s,.26*s),c,.03,r=(0,k*-32,0))
    ball((x,y-.06*s,z),(.09*s,.08*s,.09*s),c)
def gift(c,rb=CR,h=1.0):
    box((0,0,h/2),(1.15,1.0,h),c,.07); box((0,0,h+.02),(1.27,1.12,.24),c,.06)
    box((0,0,h/2+.03),(.2,1.04,h+.02),rb,.02); box((0,0,h/2+.03),(1.19,.2,h+.02),rb,.02)
    box((0,0,h+.03),(.22,1.17,.25),rb,.03); box((0,0,h+.03),(1.32,.22,.25),rb,.03); bow((0,-.1,h+.32),1.35,rb)
def teddy():
    f='C98B4E'; l='EBC592'
    ball((0,0,.52),(.52,.45,.52),f); ball((0,-.2,.5),(.33,.3,.36),l)
    for k in(-1,1):
        limb((k*.34,-.25,.17),(k*.5,-.62,.17),.19,f); ball((k*.52,-.76,.2),(.17,.06,.17),l)
        limb((k*.45,-.05,.78),(k*.68,-.28,.46),.15,f); ball((k*.42,0,1.72),(.2,.12,.2),f); ball((k*.42,-.09,1.72),(.12,.06,.12),l)
    ball((0,-.02,1.32),(.55,.48,.48),f); ball((0,-.4,1.2),(.25,.18,.19),l); ball((0,-.57,1.27),(.09,.06,.065),SM); face(0,-.45,1.42,1.05)
    tor((0,-.02,.92),.37,.11,RE,s=(1,1,.9)); box((.2,-.42,.7),(.2,.09,.4),RE,.04,r=(0,-10,0))
def beachball(c=BL):
    ball((0,0,.75),.75,mat(c,.22,.6))
    a=shape(star(),.12,WH,.03,s=.34); a.location=(-.06,-.72,.82); a.rotation_euler=R((84,0,-4))
    for x,z in((.5,.4),(-.55,.45),(.42,1.2)): ball((x,-math.sqrt(max(.01,.5625-x*x-(z-.75)**2)),z),(.09,.05,.09),WH)
def car(c=YE):
    box((0,0,.42),(1.7,.86,.42),c,.16); box((-.05,0,.82),(1.02,.76,.5),c,.17)
    for x,w in((-.3,.36),(.17,.36)): box((x,-.375,.84),(w,.05,.28),mat('BFE3F7',.08,1),.05)
    box((.475,0,.84),(.06,.56,.28),mat('BFE3F7',.08,1),.03,r=(0,0,0))
    for x in(-.5,.52):
        for y in(-.42,.42): cyl((x,y,.24),.25,.2,'2B2D33',r=(90,0,0),b=.06); cyl((x,y*1.27,.24),.12,.04,WH,r=(90,0,0),b=.015)
    ball((.86,-.26,.46),.09,mat('FFF3B0',.2,.5,1.2)); ball((.86,.26,.46),.09,mat('FFF3B0',.2,.5,1.2)); box((.83,0,.27),(.12,.8,.12),'8C8F99',.05)
def books():
    z=.0
    for c,w,h,r in((BL,1.35,.3,4),(RE,1.2,.26,-7),(YE,1.05,.28,10)):
        box((0,0,z+h/2),(w,.9,h),c,.05,r=(0,0,r)); box((.03,-.04,z+h/2),(w-.02,.9,h*.62),CR,.02,r=(0,0,r)); z+=h
    ball((0,0,z+.2),(.24,.24,.23),mat('E23B3B',.18,.9)); tube([(0,0,z+.4),(.02,0,z+.5),(.07,0,z+.57)],.025,BR); ball((.16,0,z+.52),(.13,.07,.04),GR,r=(0,-25,0))
def plant():
    cyl((0,0,.35),.34,.62,'E9793E',r2=.47,b=.05); cyl((0,0,.68),.52,.18,'F08A4D',b=.05); cyl((0,0,.76),.42,.05,'5B3A25',b=0)
    random.seed(3)
    for i in range(13):
        a=i*2.4; q=.12+.32*(i/13); z=1.45-.55*(i/13); ball((q*1.35*math.cos(a),q*math.sin(a),z),(.27,.11,.36),('43B05C','2F9A4B','62C66E')[i%3],r=(math.degrees(math.sin(a))*.6,math.degrees(math.cos(a))*.75,0))
def mug(c=TE):
    cyl((0,0,.5),.46,.95,c,r2=.5,b=.09); cyl((0,0,.955),.4,.05,'5A3420',b=0); tor((.56,0,.5),.25,.085,c,r=(90,0,0))
    for k in(-1,1): ball((k*.09,-.475,.57),(.12,.06,.12),WH)
    ball((0,-.475,.47),(.12,.06,.12),WH)
def duck():
    ball((0,.02,.42),(.62,.48,.42),YE); ball((-.55,0,.62),(.2,.16,.14),YE,r=(0,40,0)); ball((.22,0,1.05),(.38,.36,.36),YE)
    ball((.6,-.02,.98),(.2,.17,.08),OR); ball((-.06,-.44,.48),(.3,.1,.2),'FFD85A',r=(0,-14,0))
    ball((.4,-.27,1.14),(.055,.04,.075),mat(SM,.1,1)); ball((.42,.28,1.14),(.055,.04,.075),mat(SM,.1,1)); ball((.39,-.305,1.17),.018,mat('FFFFFF',.2,0,.6))
def clock():
    cyl((0,0,.66),.58,.3,RE,r=(90,0,0),b=.08); cyl((0,-.155,.66),.46,.03,WH,r=(90,0,0),b=.01)
    for i in range(12):
        a=i*math.pi/6; ball((.37*math.sin(a),-.18,.66+.37*math.cos(a)),.03 if i%3 else .05,SM)
    limb((0,-.2,.66),(0,-.2,.92),.03,SM); limb((0,-.2,.66),(.18,-.2,.56),.035,RE); ball((0,-.21,.66),.05,SM)
    for k in(-1,1): ball((k*.36,0,1.27),(.22,.2,.15),YE,r=(0,k*35,0)); limb((k*.33,0,.2),(k*.46,0,.05),.06,SM)
    tube([(-.12,0,1.27),(-.1,0,1.45),(.1,0,1.45),(.12,0,1.27)],.045,SM)
def cube():
    box((0,0,.52),(1.04,1.04,1.04),PU,.12,r=(0,0,28))
    with G((0,0,.52),(0,0,28)):
        shape(star(),.06,YE,.03,p=(0,-.52,0),s=.32); shape(star(),.06,WH,.03,p=(.52,0,0),r=(90,0,90),s=.32)
def tree():
    cyl((0,0,.1),.55,.2,RE,b=.07); cyl((0,0,.27),.13,.2,BR,b=.02)
    for z,q in((.55,.62),(.88,.5),(1.18,.36)): cyl((0,0,z),q,.48,'2F9A4B',r2=.1,b=.12)
    a=shape(star(),.1,mat(YE,.3,.5,.3),.04,s=.2); a.location=(0,0,1.55)
    for i in range(12):
        t=i*2.0; z,q=((.45,.58),(.78,.47),(1.08,.34))[i%3]; ball((q*math.cos(t),q*math.sin(t),z),.075,(RE,YE,BL)[i%3])
def lamp():
    cyl((0,0,.07),.4,.14,WD,b=.05); cyl((0,0,.35),.06,.55,WD,b=0)
    m=mat('FFD23F',.35,.4,.9)
    P=[(.62*math.cos(t),.62*math.sin(t)) for t in [math.radians(60+i*240/24) for i in range(25)]][1:-1]
    Q=[(.3+.42*math.cos(t),.08+.46*math.sin(t)) for t in [math.radians(285-i*200/20) for i in range(21)]]
    shape(P+Q,.16,m,.05,p=(0,0,1.12),r=(90,-20,0))
def tet():
    "bánh chưng"
    box((0,0,.42),(1.2,1.2,.62),'3E8E3F',.12,r=(0,0,24))
    with G((0,0,.42),(0,0,24)):
        for k in(-.22,.22): box((k,0,0),(.06,1.24,.66),'F0D9A0',.02); box((0,k,0),(1.24,.06,.66),'F0D9A0',.02)
        shape(star(4,1,.45),.05,mat(RE),.02,p=(0,0,.35),r=(0,0,45),s=.26)
def cone_hat():
    cyl((0,0,.45),.95,.75,'EBD49A',r2=.04,b=.03)
    for i in range(5): z=.13+i*.13; q=.95*(1-(z-.07)/.77); tor((0,0,z),q,.02,'C9A863')
    tube([(-.6,-.35,.12),(-.4,-.75,-.05),(.4,-.75,-.05),(.6,-.35,.12)],.05,PI)
def sock():
    limb((-.12,0,1.3),(-.12,0,.5),.3,RE); limb((-.12,0,.42),(.38,-.05,.3),.29,RE); cyl((-.12,0,1.36),.38,.32,WH,b=.12); ball((.55,-.07,.3),(.2,.27,.25),WH)
def lantern():
    ball((0,0,.8),(.62,.62,.5),mat('F03A2E',.4,.3,.25))
    for i in range(10):
        a=i*math.pi/5; tube([(.12*math.cos(a),.12*math.sin(a),1.29),(.5*math.cos(a),.5*math.sin(a),1.14),(.64*math.cos(a),.64*math.sin(a),.8),(.5*math.cos(a),.5*math.sin(a),.46),(.12*math.cos(a),.12*math.sin(a),.31)],.018,YE)
    cyl((0,0,1.31),.22,.1,YE,b=.03); cyl((0,0,.29),.22,.1,YE,b=.03); tor((0,0,1.45),.09,.025,YE,r=(90,0,0))
    for k in(-.08,0,.08): limb((k,0,.24),(k*1.2,0,-.08),.03,YE)
def camera():
    box((0,0,.45),(1.25,.5,.78),DK,.13); box((0,0,.72),(1.27,.52,.18),'DDE1E8',.07); box((-.1,0,.92),(.5,.4,.2),'DDE1E8',.07)
    cyl((0,-.33,.43),.33,.28,'1E2026',r=(90,0,0),b=.05); cyl((0,-.49,.43),.22,.05,mat('3D6FB8',.05,1),r=(90,0,0),b=.02); ball((-.07,-.53,.5),.05,mat('FFFFFF',.2,0,1)); cyl((.45,0,.87),.1,.1,RE,b=.03)
# ---- quán trà đá, công viên, chung
def glass(c,ice=True,foam=None):
    cyl((0,0,.62),.37,1.2,mat('F4FBFF',.05,.8,alpha=.13),r2=.48,b=.05); cyl((0,0,.56),.345,.98,mat(c,.12,.4,.28),r2=.455,b=.04)
    if ice:
        for x,y,r in((-.16,-.1,20),(.15,.05,-15),(.02,-.24,50)): box((x,y,1.1),(.25,.25,.25),mat('EAF7FF',.1,.8,.12),.05,r=(20,12,r))
    if foam: cyl((0,0,1.06),.43,.14,foam,b=.05)
def trada(): glass('C98A2B')
def nhantran(): glass('7A3B1E')
def trachanh():
    glass('E8D24A'); cyl((.3,-.12,1.28),.27,.07,'B7D84B',r=(70,0,-20),b=.02); cyl((.29,-.165,1.28),.2,.05,'F3F7C0',r=(70,0,-20),b=.01); cyl((-.22,.1,1.35),.045,.9,RE,r=(0,-14,0),b=0)
def caphe(): glass('4A2413',foam='E9CDA0'); cyl((-.2,.1,1.4),.045,.8,GR,r=(0,-14,0),b=0)
def huongduong():
    cyl((0,0,.12),.72,.22,'E8EDF2',r2=.8,b=.05); random.seed(5)
    for i in range(70):
        a=random.random()*6.3; q=.62*math.sqrt(random.random()); ball((q*math.cos(a),q*math.sin(a),.27+.3*(1-q/.62)+random.random()*.05),(.06,.1,.04),('2E2A2B','4A4445','E9E4DC')[i%3],r=(random.random()*60,random.random()*60,random.random()*360),seg=12)
def keolac():
    cyl((0,0,.08),.75,.14,'F5F1EA',b=.05)
    for i,(x,z,r) in enumerate(((-.3,.24,8),(.3,.24,-6),(0,.44,20))):
        box((x,0,z),(.52,.62,.19),'D98E32',.05,r=(0,0,r)); random.seed(i)
        for _ in range(12): ball((x+random.uniform(-.2,.2),random.uniform(-.26,.26),z+.09),(.07,.055,.05),'F2D19A',seg=12)
def ngo():
    with G((0,0,.42),(0,64,18)):
        ball((0,0,0),(.27,.27,.85),'F6B82A')
        for j in range(11):
            for i in range(12):
                z=-.72+j*.14; q=.27*math.sqrt(max(.05,1-(z/.88)**2)); a=(i+(j%2)*.5)*math.pi/6; ball((q*math.cos(a),q*math.sin(a),z),.066,('FFCB3D','F2A81D','C97B17')[(i*3+j*5)%7//3 if (i*3+j*5)%7<6 else 2],seg=10)
        for a in(40,160,280): ball((.16*math.cos(math.radians(a)),.16*math.sin(math.radians(a)),-.72),(.17,.1,.5),'6DBB4B',r=(0,0,a))
def khoai():
    for x,y,z,r in((-.25,0,.27,20),(.28,-.15,.27,-25),(0,.05,.62,5)): ball((x,y,z),(.52,.26,.26),'8C3E5E',r=(0,8,r)); 
    ball((.28,-.38,.33),(.24,.08,.12),'FFB13B',r=(0,8,-25))
def coin():
    with G((0,0,.72),(0,0,20)):
        cyl((0,0,0),.72,.2,mat('FFC21A',.22,.8,.12),r=(90,0,0),b=.07); cyl((0,-.1,0),.55,.05,mat('F39A12',.3,.5),r=(90,0,0),b=.01)
        text('X',(0,-.13,-.02),.95,mat('FFE27A',.2,.8,.2),.05,.03)
def bottle():
    cyl((0,0,.55),.31,1.05,mat('5CC5F2',.08,.9),b=.1); cyl((0,0,1.17),.3,.3,mat('5CC5F2',.08,.9),r2=.13,b=.05); cyl((0,0,1.4),.15,.17,BL,b=.03); cyl((0,0,.6),.325,.4,WH,b=.02); ball((0,-.32,.62),(.1,.03,.13),BL)
def banana():
    tube([(-.62,0,.85),(-.45,0,.42),(0,-.05,.2),(.45,0,.38),(.66,0,.8)],.21,YE,[.35,.95,1.1,.95,.3]); ball((-.64,0,.93),(.07,.07,.1),BR); ball((.67,0,.86),(.06,.06,.07),BR)
def shoe():
    box((0,0,.12),(1.5,.56,.2),WH,.09); ball((.42,0,.32),(.42,.29,.24),OR); box((-.2,0,.42),(.95,.5,.44),OR,.19); cyl((-.42,0,.68),.26,.2,'E46A0A',b=.06)
    for x in(.02,.18,.34): box((x,0,.64-.18*x*1.6),(.06,.36,.06),WH,.02,r=(0,20,0))
    tube([(-.5,-.27,.3),(-.1,-.31,.24),(.35,-.29,.42)],.045,WH)
def heart():
    m=mat('FF3B5C',.2,.8)
    for k in(-1,1): ball((k*.25,0,.8),(.36,.27,.62),m,r=(0,k*42,0))
    ball((-.38,-.24,1.08),(.1,.04,.07),mat('FFD0D8',.2,0,.4),r=(0,-40,0))
def lightning():
    shape([(-.05,.85),(-.5,-.08),(-.08,-.08),(-.25,-.85),(.5,.2),(.08,.2),(.35,.85)],.14,mat(YE,.25,.6,.25),.09,p=(0,0,.95))
def hammer():
    with G((0,0,.75),(0,28,0)): cyl((0,0,-.12),.1,1.35,WD,b=.03); box((0,0,.52),(.95,.42,.42),RE,.1); box((0,0,.52),(.3,.45,.45),'FFD23F',.04)
def shuffle():
    for k in(0,180):
        with G((0,0,.8),(0,k,0)):
            tube([(.62*math.cos(math.radians(a)),0,.62*math.sin(math.radians(a))) for a in range(20,150,16)],.13,mat(('2F7DE1','25B8B0')[k>0],.25,.6)); shape([(-.3,0),(.3,0),(0,-.42)],.12,mat(('2F7DE1','25B8B0')[k>0],.25,.6),.08,p=(-.6,0,.32),r=(90,20,0))
def hourglass():
    for z in(.08,1.42): cyl((0,0,z),.5,.16,WD,b=.05)
    g=mat('D9F1FF',.05,.6,alpha=.4); cyl((0,0,.45),.4,.62,g,r2=.08,b=.02); cyl((0,0,1.05),.08,.62,g,r2=.4,b=.02); cyl((0,0,.32),.34,.34,'F6B73C',r2=.12,b=.02); cyl((0,0,1.05),.05,.34,'F6B73C',r2=.24,b=.02)
    for k in(-.42,.42): cyl((k,0,.75),.05,1.25,WD,b=0)
def bulb():
    ball((0,0,1.02),.52,mat('FFE05A',.15,.8,.7)); cyl((0,0,.5),.22,.3,mat('FFE05A',.15,.8,.7),r2=.36,b=.02)
    for i in range(3): tor((0,0,.32-i*.11),.2,.06,'AEB6C2')
    ball((0,0,.02),.12,SM)
def trophy():
    m=mat('FFC21A',.18,.9,.1); cyl((0,0,.1),.42,.2,'6B3F22',b=.04); cyl((0,0,.38),.1,.4,m,b=.02); cyl((0,0,.98),.26,.8,m,r2=.55,b=.08); 
    for k in(-1,1): tor((k*.55,0,1.05),.23,.06,m,r=(90,0,0))
    a=shape(star(),.05,WH,.02,s=.22); a.location=(0,-.44,1.03); a.rotation_euler=R((80,0,0))
def cone():
    box((0,0,.06),(1.15,1.15,.13),'E8590C',.05); cyl((0,0,.72),.4,1.25,'FF6B1A',r2=.09,b=.03); cyl((0,0,.62),.315,.24,WH,r2=.25,b=.01); cyl((0,0,1.0),.215,.2,WH,r2=.16,b=.01)
def bin_():
    cyl((0,0,.6),.42,1.15,'2E9E52',r2=.52,b=.06); cyl((0,0,1.22),.57,.14,'257F43',b=.05); ball((0,0,1.28),(.5,.5,.17),'2E9E52'); box((0,-.5,.75),(.5,.04,.26),WH,.02,r=(-5,0,0)); box((0,-.36,1.33),(.5,.3,.08),'1E5F33',.03,r=(28,0,0))
def bench():
    for z in(.55,): 
        for y in(-.3,-.05,.2): box((0,y,z),(2.3,.2,.1),'C27B41',.04)
    for z in(.82,1.08): box((0,.4,z),(2.3,.09,.2),'C27B41',.04,r=(-10,0,0))
    for x in(-.9,.9): box((x,0,.27),(.12,.7,.5),DK,.04); box((x,.38,.75),(.1,.1,.85),DK,.03,r=(-10,0,0))
def rock():
    random.seed(2)
    for x,y,s in((0,0,.6),(-.45,.1,.4),(.45,-.05,.42)): ball((x,y,s*.55),(s,s*.8,s*.7),'8E97A3',r=(random.random()*40,random.random()*40,0),seg=12)
def flower():
    cyl((0,0,.4),.05,.8,GR,b=0); ball((.2,0,.35),(.22,.08,.1),GR,r=(0,-30,0))
    for i in range(6): a=i*math.pi/3; ball((.27*math.cos(a),0,.98+.27*math.sin(a)),(.2,.09,.15),PI,r=(0,-math.degrees(a),0))
    ball((0,-.08,.98),.16,YE)
def book_laptop():
    box((0,0,.06),(1.4,.95,.1),'C9D0DA',.04); box((0,.42,.55),(1.4,.08,.95),'C9D0DA',.04,r=(-14,0,0)); box((0,.375,.55),(1.25,.05,.8),mat('2C67C9',.1,.6,.35),.02,r=(-14,0,0)); box((0,.0,.115),(1.15,.42,.02),DK,.01)
def pebble(c,s=(.62,.52,.42),bump=0): ball((0,0,.42),s,mat(c,.18,.9),r=(0,8,20))
def treebig():
    cyl((0,0,.8),.2,1.6,'8A5A38',r2=.13,b=0); random.seed(4)
    for i in range(10): a=i*2.4; q=0 if i==0 else .52; ball((q*math.cos(a),q*math.sin(a),2.0+random.uniform(-.2,.5)),random.uniform(.44,.62),('3E9E4B','56B85C','2F8A44')[i%3])
def denduong(): cyl((0,0,.08),.2,.16,DK,b=.03); cyl((0,0,1.4),.06,2.7,DK,b=0); ball((0,0,2.9),.3,mat('FFF3C4',.3,.3,.8)); cyl((0,0,3.2),.2,.1,DK,b=.03)
def rao():
    for k in(-1,1): box((k*1.1,0,.9),(.14,.14,1.8),WH,.04); box((k*1.1,0,.06),(.3,.8,.12),DK,.03)
    for i in range(7): box((-1.02+i*.34,0,1.5),(.34,.16,.62),(RE,WH)[i%2],.01)
def sao(): shape(star(),.22,mat('FFC921',.2,.8,.15),.13,p=(0,0,.8),s=.72)
def khien(): shape([(0,.85),(.7,.6),(.68,-.05),(.4,-.55),(0,-.85),(-.4,-.55),(-.68,-.05),(-.7,.6)],.2,mat('2F7DE1',.2,.8),.08,p=(0,0,.9)); shape(star(),.1,mat(YE,.2,.8,.2),.04,p=(0,-.2,.95),s=.4)
def nam():
    tube([(-.45,0,1.5),(-.48,0,.7),(-.2,0,.22),(.2,0,.22),(.48,0,.7),(.45,0,1.5)],.2,RE)
    for k in(-1,1): cyl((k*.45,0,1.5),.215,.3,WH,b=.03)
def am():
    ball((0,0,.6),(.62,.6,.55),'B5673A'); cyl((0,0,1.12),.3,.12,'9A5329',b=.04); ball((0,0,1.24),.1,'9A5329'); tube([(.5,0,.5),(.85,0,.7),(1.0,0,1.05)],.1,'B5673A',[1.3,1,.8]); tor((-.62,0,.65),.28,.07,'9A5329',r=(90,0,0))
def bep():
    cyl((0,0,.3),.75,.55,'5B5F69',b=.08); cyl((0,0,.56),.62,.08,mat('FF6A1A',.5,0,1.4),b=.02)
    for i in range(-3,4): limb((i*.18,-.6,.64),(i*.18,.6,.64),.025,'2B2D33')
def tay():
    "bàn tay chỉ việc: găng trắng, ngón trỏ duỗi lên góc trái"
    g=mat('FFD2A6',.45,.25); e=mat('FFC998',.45,.25)
    limb((-.16,0,.75),(-.52,-.04,1.72),.17,g,.155); box((.12,0,.42),(.82,.42,.78),g,.2,r=(0,-20,0))
    for i,(x,z) in enumerate(((.12,.86),(.38,.76),(.58,.6))): limb((x,-.05,z),(x-.09,-.34,z-.22),.165-.01*i,g if i!=1 else e)
    limb((-.28,-.12,.3),(-.42,-.3,.72),.15,g,.13)
    cyl((.3,0,-.08),.36,.34,mat('8A4BF0',.3,.6),r=(0,-20,0),b=.08); tor((.24,0,.08),.35,.07,mat('FFC921',.25,.7),r=(0,-20,0))
def mu():
    "mũ lưỡi trai"
    ball((0,0,.5),(.72,.72,.62),mat('E5383B',.35,.4)); box((0,0,.1),(1.6,1.6,.5),mat('E5383B'),.02) if 0 else None
    ball((.62,-.28,.42),(.62,.5,.09),mat('C6282C',.35,.4),r=(0,8,-22)); ball((0,0,1.13),.09,mat('FFC921')); a=shape(star(),.06,mat('FFC921',.2,.8),.03,s=.26); a.location=(.2,-.68,.66); a.rotation_euler=R((76,0,14))
def chuong():
    "chuông vàng nơ đỏ"
    y=mat('FFC21A',.18,.9,.08)
    ball((0,0,.95),(.5,.5,.55),y); cyl((0,0,.55),.7,.8,y,r2=.46,b=.12); tor((0,0,.2),.68,.1,mat('F09A0E',.2,.8)); ball((0,-.1,.06),(.2,.2,.18),mat('B4540A',.25,.7)); tor((0,0,1.56),.15,.06,mat('F09A0E',.2,.8),r=(90,0,0)); bow((0,-.5,1.3),.8,RE)
ITEMS=dict(tay=tay,chuong=chuong,mu=mu,cay_to=treebig,den_duong=denduong,rao=rao,sao=sao,khien=khien,nam=nam,am_tra=am,bep=bep,soi_do=lambda:pebble(RE),soi_xanh=lambda:pebble(BL),soi_vang=lambda:pebble(YE),soi_la=lambda:pebble(GR),soi_trang=lambda:pebble('F1EFE8'),soi_quan=lambda:pebble('F2A20C',(.7,.62,.52)),gau=teddy,bong=beachball,qua_do=lambda:gift(RE),qua_xanh=lambda:gift('2E8B4E'),xe=car,sach=books,cay=plant,coc=mug,vit=duck,dong_ho=clock,khoi=cube,thong=tree,trang=lamp,banh_chung=tet,non_la=cone_hat,tat=sock,den_long=lantern,may_anh=camera,laptop=book_laptop,hoa=flower,
 tra_da=trada,nhan_tran=nhantran,tra_chanh=trachanh,ca_phe=caphe,huong_duong=huongduong,keo_lac=keolac,ngo=ngo,khoai=khoai,
 xu=coin,nuoc=bottle,chuoi=banana,giay=shoe,tim=heart,set=lightning,bua=hammer,tron=shuffle,dong_cat=hourglass,bong_den=bulb,cup=trophy,noi=cone,thung_rac=bin_,ghe_da=bench,da=rock)
if __name__=='__main__':
    want=sys.argv[2:] or list(ITEMS); os.makedirs('out/i',exist_ok=True)
    for n in want:
        reset(400,400,int(sys.argv[1])); ITEMS[n](); studio()
        bpy.context.view_layer.update()
        c=cam((1.3,-7,3.4),(0,0,.72),2.3)
        fit(1.03)
        shoot(f'out/i/{n}.png')
