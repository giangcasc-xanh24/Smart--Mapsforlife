"""Chó, chim bồ câu chạy bay theo khung: mỗi con một dải khung ngang."""
from items import *
def dog(ph,c='D98E45',w='FFF4DF'):
    s=math.sin(ph); up=.1*abs(math.cos(ph))
    with G((0,0,.12+up),(0,s*7,0)):
        ball((0,0,.72),(.66,.33,.33),c); ball((.42,0,.78),(.34,.33,.36),w); ball((-.42,0,.74),(.36,.31,.33),c)
        with G((.72,-.02,1.22),(0,-4,0)):
            ball((0,0,0),(.4,.37,.38),c); ball((.32,0,-.12),(.25,.23,.18),w); ball((.54,0,-.05),(.09,.1,.075),SM)
            for k in(-1,1): ball((-.08,k*.3,.22),(.17,.09,.28),'A9642B',r=(k*-22,-35-s*14,0)); ball((.24,k*.2,.12),(.055,.05,.075),mat(SM,.1,1)); ball((.275,k*.225,.15),.02,mat('FFFFFF',.2,0,.8))
            ball((.36,0,-.27),(.13,.1,.05),'E8596B',r=(0,18,0))
        tor((.55,0,.98),.29,.06,RE,r=(0,55,0)); ball((.75,0,.83),.07,YE)
        tube([(-.7,0,.85),(-.95,0,1.05),(-1.0,s*.12,1.35),(-.82,s*.2,1.5)],.1,c,[1.2,1.1,1,.6]); ball((-.82,s*.2,1.5),.085,w)
        for x,k,q in((.42,-.2,s),(.42,.2,-s*.7),(-.45,-.2,-s),(-.45,.2,s*.7)):
            a=q*.75; e=(x+math.sin(a)*.32,k,.52-math.cos(a)*.22); f=(e[0]+math.sin(a*1.3)*.26,k,.1+.12*max(0,q)); limb((x,k,.58),e,.13,c,.11); limb(e,f,.1,c,.09); ball((f[0]+.04,k,f[2]),(.13,.1,.08),w)
def bird(ph,c='E9EEF6',c2='8FA3C4'):
    s=math.sin(ph)
    with G((0,0,.8+.06*s),(0,-10,0)):
        ball((0,0,0),(.5,.24,.24),c); ball((.46,0,.18),(.2,.18,.19),c2); ball((.66,0,.15),(.11,.06,.05),OR,r=(0,8,0)); ball((-.58,0,.02),(.3,.17,.05),c2,r=(0,6,0))
        for k in(-1,1):
            ball((.53,k*.15,.24),(.03,.025,.035),SM); a=s*58
            with G((.05,k*.16,.08),(k*a,0,0)): ball((0,k*.36,0),(.28,.42,.05),c); ball((-.1,k*.78,.0),(.2,.3,.035),c2,r=(0,0,k*-18))
ITEMS={**{f'cho_{i}':(lambda i=i:dog(i*math.pi/3)) for i in range(6)},**{f'chim_{i}':(lambda i=i:bird(i*math.pi/3+.4)) for i in range(6)}}
if __name__=='__main__':
    os.makedirs('out/f',exist_ok=True)
    for n in sys.argv[2:] or list(ITEMS):
        reset(320,280,int(sys.argv[1])); ITEMS[n](); studio(); cam((1.2,-7,2.2),(0,0,.82),3.15); shoot(f'out/f/{n}.png')
