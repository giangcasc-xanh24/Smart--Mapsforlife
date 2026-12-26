"Công trình Hà Nội bên đường chạy Hồ Gươm: dựng khối tròn trịa kiểu đất nặn, cùng tông với nhân vật"
from scenes import *
NG,GACH,DA,GO='B4512F','C9703F','D9CDB6','B3261E'
def mai(z,a,b,ta,tb,h,up=.35,m=NG,n=24,p=(0,0),d1='8E3B22',d2='9F4527'):
    "mái ngói cong, bốn đầu đao vểnh; a,b nửa cạnh dưới, ta,tb nửa cạnh trên"
    vs,fs=[],[]; K=10; cs=[(-1,-1),(1,-1),(1,1),(-1,1)]; N=n*4
    ring=lambda t:(a+(ta-a)*t,b+(tb-b)*t)
    for k in range(K+1):
        t=k/K; A,B=ring(t)
        for i in range(N):
            s,u=divmod(i,n); u/=n; c,d=cs[s],cs[(s+1)%4]; x,y=c[0]+(d[0]-c[0])*u,c[1]+(d[1]-c[1])*u; e=abs(2*u-1)**5*(1-t)**2
            vs.append((x*(A+e*up*.5),y*(B+e*up*.5),h*t**1.55+e*up))
    for k in range(K):
        for i in range(N): j=(i+1)%N; fs.append((k*N+i,k*N+j,(k+1)*N+j,(k+1)*N+i))
    fs.append(tuple(range(K*N,K*N+N))); me=bpy.data.meshes.new('m'); me.from_pydata(vs,[],fs); me.update(); o=bpy.data.objects.new('m',me); bpy.context.collection.objects.link(o); o.location=(*p,z)
    s=o.modifiers.new('s','SOLIDIFY'); s.thickness=.12; s.offset=-1; fin(o,m)
    for s in range(4): tube([(p[0]+vs[k*N+s*n][0],p[1]+vs[k*N+s*n][1],z+vs[k*N+s*n][2]+.03) for k in range(K+1)],.075,d1)
    # hàng ngói: gờ chạy dọc mái
    g=max(2,int(a*2/.34))
    for s in range(4):
        for i in range(1,g):
            j=s*n+round(i*n/g); tube([(p[0]+vs[k*N+j][0],p[1]+vs[k*N+j][1],z+vs[k*N+j][2]+.01) for k in range(0,K+1,2)],.035,d2)
    if ta>.3: tube([(p[0]-ta,p[1],z+h+.05),(p[0]-ta*.5,p[1],z+h),(p[0]+ta*.5,p[1],z+h),(p[0]+ta,p[1],z+h+.05)],.12,d1); [ball((p[0]+k*ta,p[1],z+h+.16),(.13,.13,.2),d1) for k in(-1,1)]
def nen(a,b,c='7CC960'): ball((0,0,-.12),(a,b,.22),c)
def vom(x,y,z,w,h,m='4A3A30',d=.1):
    box((x,y,z+h/2),(w,d,h),m,0); cyl((x,y,z+h),w/2,d,m,r=(90,0,0),b=0)
def vien(x,y,z,R,r,m): tube([(x+R*math.cos(t),y,z+R*math.sin(t)) for t in[i*math.pi/12 for i in range(13)]],r,m)
def khoet(o,cs):
    for c in cs: m=o.modifiers.new('k','BOOLEAN'); m.object=c; m.operation='DIFFERENCE'; m.solver='EXACT'; c.hide_render=True; c.display_type='WIRE'; c['cut']=1
def lon(x,z,w,h,d=6):
    "khối cắt hình vòm cuốn"
    P=[(-w/2,-1),(w/2,-1),(w/2,h)]+[(w/2*math.cos(t),h+w/2*math.sin(t)) for t in [i*math.pi/20 for i in range(1,20)]]+[(-w/2,h)]
    cu=shape(P,d,'E9C9A0',0,p=(x,0,z)); bpy.context.view_layer.update(); dg=bpy.context.evaluated_depsgraph_get(); me=bpy.data.meshes.new_from_object(cu.evaluated_get(dg)); o=bpy.data.objects.new('c',me); bpy.context.collection.objects.link(o); o.matrix_world=cu.matrix_world.copy(); o.parent=None; bpy.data.objects.remove(cu)
    import bmesh; bm=bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=1e-4); bmesh.ops.recalc_face_normals(bm,faces=bm.faces); bm.to_mesh(me); return o
def khue_van():
    nen(3.4,2.4); box((0,0,.2),(5.0,4.4,.4),DA,.08); box((0,0,.45),(4.3,3.7,.2),'E6DCC8',.06)
    for x in(-1.25,1.25):
        for y in(-1.0,1.0): box((x,y,2.0),(.72,.72,3.0),'F2E6CF',.05); box((x,y,.75),(.86,.86,.3),DA,.05); box((x,y,3.4),(.86,.86,.2),DA,.05); box((x,y-.37,2.05),(.4,.04,2.1),'E2CFA8',.02)
    box((0,0,3.65),(3.7,3.1,.3),GO,.05)
    for x in(-1.35,1.35):
        for y in(-1.05,1.05): cyl((x,y,4.7),.13,2.0,GO,b=0)
    for y in(-1.4,1.4): box((0,y,4.05),(3.5,.08,.1),GO,.02); [box((-1.65+i*.3,y,3.9),(.07,.07,.36),GO,0) for i in range(12)]
    box((0,0,4.75),(2.5,1.9,1.9),'C5372B',.04)
    tor((0,-.99,4.8),.62,.09,'FFC928',r=(90,0,0)); cyl((0,-.96,4.8),.6,.06,mat('FFE9A8',.4,.2,.4),r=(90,0,0),b=0)
    for i in range(12): a=i*math.pi/6; limb((.2*math.cos(a),-1.02,4.8+.2*math.sin(a)),(.58*math.cos(a),-1.02,4.8+.58*math.sin(a)),.035,GO)
    ball((0,-1.02,4.8),(.2,.08,.2),GO); tor((1.27,0,4.8),.55,.08,'FFC928',r=(0,90,0)); cyl((1.24,0,4.8),.53,.06,mat('FFE9A8',.4,.2,.4),r=(0,90,0),b=0)
    mai(5.65,2.35,1.95,1.45,1.1,.75,.5); box((0,0,6.5),(2.6,1.9,.4),'C5372B',.04); mai(6.65,1.95,1.5,1.0,.06,1.15,.5)
def mot_cot():
    ball((0,0,-.15),(4.0,2.7,.25),mat('49B9C9',.08,.9)); tor((0,0,.02),1,.0,'E6DCC8')
    for i in range(30): a=i*math.pi/15; box((3.9*math.cos(a),2.6*math.sin(a),.12),(.75,.5,.4),DA,.1,r=(0,0,math.degrees(math.atan2(2.6*math.cos(a),-3.9*math.sin(a)))))
    for x,y in((-2.3,-1.2),(-1.6,-1.7),(2.2,-1.3),(2.7,-.5),(-2.8,-.2)): cyl((x,y,.14),.42,.05,'3E9E4B',b=.02); [ball((x+.1+.13*math.cos(k*1.05),y+.13*math.sin(k*1.05),.34),(.1,.1,.2),'FF9BB8',seg=16) for k in range(6)]; ball((x+.1,y,.36),(.08,.08,.18),'FFD3E0',seg=16)
    cyl((0,.2,1.45),.62,2.9,'E3DAC8',b=.05)
    for a in range(0,360,45): t=math.radians(a+22.5); limb((.5*math.cos(t),.2+.5*math.sin(t),1.7),(1.65*math.cos(t),.2+1.45*math.sin(t),2.95),.11,'8E3B22')
    box((0,.2,3.05),(4.0,3.5,.26),'9A4A2C',.05)
    for y in(-1.5,1.9): box((0,y,3.72),(3.9,.08,.1),GO,.02); [box((-1.86+i*.31,y,3.44),(.08,.07,.56),GO,0) for i in range(13)]
    for x in(-1.9,1.9): box((x,.2,3.72),(.08,3.4,.1),GO,.02); [box((x,-1.4+i*.32,3.44),(.07,.08,.56),GO,0) for i in range(11)]
    for x in(-1.4,-.5,.5,1.4):
        for y in(-1.0,1.4): cyl((x,y,4.1),.11,1.9,GO,b=0)
    box((0,.2,4.05),(2.5,2.0,1.8),'EFD9A8',.03); box((0,-.82,3.95),(.85,.06,1.4),'8E3B22',.02); [box((k*.85,-.82,4.1),(.5,.06,.7),'8E3B22',.02) for k in(-1,1)]; box((0,-1.12,4.85),(.95,.1,.34),'FFC928',.04)
    mai(5.0,2.6,2.3,1.15,.06,1.75,.75,p=(0,.2))
    for i in range(9): box((0,-1.75-i*.24,2.95-i*.34),(1.15,.34,.2),DA,.03)
    for k in(-1,1): limb((k*.68,-1.7,3.35),(k*.68,-3.9,.5),.13,'E6DCC8')
def the_huc():
    ball((0,.2,-.2),(5.6,1.9,.3),mat('49B9C9',.08,.9)); f=lambda x:1.0+1.55*math.cos(x/5.0*math.pi/2); d='F0402F'; e='C62A20'; N=22
    for i in range(N):
        x=-4.8+(i+.5)*9.6/N; z=f(x); a=math.degrees(math.atan2(f(x+.1)-f(x-.1),.2)); box((x,0,z),(9.6/N+.06,1.7,.16),d,.03,r=(0,-a,0))
        for y in(-.8,.8): box((x,y,z+.42),(.11,.11,.8),d,.02); box((x+.2,y,z+.35),(.06,.05,.5),e,0)
    for y in(-.8,.8):
        for h,r in((.85,.085),(.55,.05),(.22,.05)): tube([(-4.8+j*.8,y,f(-4.8+j*.8)+h) for j in range(13)],r,d if h>.8 else e)
        for x in(-4.8,-1.6,1.6,4.8): cyl((x,y,f(x)+.5),.14,1.3,d,b=.02); ball((x,y,f(x)+1.22),.18,'FFC928',seg=20)
    for x in(-3.6,-2.2,-.75,.75,2.2,3.6):
        for y in(-.6,.6): cyl((x,y,f(x)/2-.1),.12,f(x)+.1,e,b=0)
        box((x,0,f(x)-.35),(.16,1.7,.16),e,.03)
    leafy((-5.0,1.2,0),1.15,seed=3); leafy((5.0,1.2,0),1.2,seed=8)
def cot_co():
    nen(4.0,2.8); g='C98A5A'
    for z,a,h in((.45,6.0,.9),(1.4,4.8,1.0),(2.55,3.7,1.3)): box((0,0,z),(a,a*.72,h),g,.05); box((0,0,z+h/2),(a+.14,a*.72+.14,.16),DA,.04); [box((-a/2+.3+i*(a-.6)/6,-a*.36-.02,z-.05),(.1,.05,h*.7),'B27748',0) for i in range(7)]
    vom(0,-1.36,1.95,.7,.6); 
    for i in range(7): box((0,-1.85-i*.16,1.75-i*.26),(1.0,.22,.14),DA,.02)
    cyl((0,0,5.4),1.05,4.5,'D39A68',r2=.82,b=.03,v=8,r=(0,0,22.5))
    for z in(3.9,4.8,5.7): 
        for a in(-67.5,-22.5,-112.5): 
            t=math.radians(a-0); q=.98-(z-3.2)*.05; ball((q*.93*math.cos(t+.39),q*.93*math.sin(t+.39),z),(.11,.11,.16),'5A4336',seg=16)
    cyl((0,0,7.75),1.0,.22,DA,b=.03,v=8,r=(0,0,22.5)); cyl((0,0,8.2),.7,.75,'D39A68',b=.02,v=8,r=(0,0,22.5)); cyl((0,0,8.65),.86,.16,NG,b=.03,v=8,r=(0,0,22.5)); cyl((0,0,10.1),.06,3.0,'E8ECF2',b=0); ball((0,0,11.6),.12,'FFC928')
    # lá cờ đỏ sao vàng bay
    nx,ny=30,16; W,H=2.9,1.93; wv=lambda u:.17*math.sin(u*7.5)*(u*.8+.2); vs=[(.06+W*i/nx,wv(i/nx)*1.2,9.55+H*j/ny+wv(i/nx)*.28) for j in range(ny+1) for i in range(nx+1)]
    me=bpy.data.meshes.new('f'); me.from_pydata(vs,[],[(j*(nx+1)+i,j*(nx+1)+i+1,(j+1)*(nx+1)+i+1,(j+1)*(nx+1)+i) for j in range(ny) for i in range(nx)]); o=bpy.data.objects.new('f',me); bpy.context.collection.objects.link(o); o.modifiers.new('s','SOLIDIFY').thickness=.04; fin(o,mat('DA251D',.5,.2,.12))
    shape(star(5,1,.4,0),.05,mat('FFDE1A',.4,.2,.35),0,p=(.06+W/2,-.17,9.55+H/2),s=.52)
def nha_hat():
    nen(6.2,3.0); y='F4C95D'; w='FFF6E0'; b='6F8FA8'
    box((0,.4,.25),(11,4.4,.5),DA,.06)
    for i in range(5): box((0,-1.9-i*.24,.42-i*.09),(5.6,.4,.16),'E9E1D0',.03)
    box((0,.8,2.6),(10.4,3.4,4.2),y,.05); box((0,-.2,2.75),(6.0,3.2,4.5),y,.05)
    for z in(.7,2.75,4.75): box((0,.8,z),(10.7,3.7,.2),w,.04); box((0,-.2,z),(6.3,3.5,.2),w,.04)
    for i in range(5): x=-2.2+i*1.1; vom(x,-1.84,.8,.62,1.05,'5B6B78'); vom(x,-1.84,3.0,.6,.95,'5B6B78'); vien(x,-1.9,1.85,.35,.05,w); box((x,-1.95,2.95),(.8,.25,.3),w,.03)
    for i in range(6):
        x=-2.75+i*1.1
        for k in(-.11,.11): cyl((x+k,-2.0,3.75),.09,1.8,w,b=0)
        box((x,-1.95,2.75),(.42,.3,.22),w,.03); box((x,-1.95,4.68),(.42,.3,.16),w,.03)
    for k in(-1,1):
        for i in(0,1): x=k*(3.7+i*.95); vom(x,-.93,.8,.55,1.0,'5B6B78'); vom(x,-.93,3.0,.55,.9,'5B6B78')
        box((k*4.2,.3,5.0),(2.3,2.6,.4),w,.05); d=ball((k*4.2,.3,5.15),(1.15,1.2,1.25),b); cyl((k*4.2,.3,6.45),.1,.5,'FFC928',r2=.02,b=0); [tube([(k*4.2+1.17*math.sin(t)*math.cos(s),.3+1.22*math.sin(t)*math.sin(s),5.15+1.27*math.cos(t)) for t in(1.5,1.1,.7,.35,.05)],.04,'56758E') for s in[j*math.pi/5 for j in range(10)]]
    box((0,-.2,5.05),(6.2,3.2,.5),w,.05); shape([(-1.7,0),(1.7,0),(0,.95)],.35,w,.05,p=(0,-1.7,5.25)); shape([(-1.2,0),(1.2,0),(0,.62)],.1,y,.02,p=(0,-1.93,5.35)); mai(5.3,2.9,1.5,1.7,.7,1.5,0,b,p=(0,.1),d1='56758E',d2='5F7F98'); box((0,.1,6.9),(3.3,1.3,.16),w,.04)
    for x in(-1.4,1.4): ball((x,-.3,7.1),.16,'FFC928')
def nha_tho():
    nen(4.6,3.0); g='B9B4A9'; l='D6D1C5'; k='4A4F5A'
    box((0,1.0,2.9),(5.8,3.6,5.8),g,.04); 
    for i in range(4): box((0,-1.35-i*.22,.42-i*.1),(3.4-.0*i,.4,.16),l,.02)
    shape([(-1.5,0),(1.5,0),(0,1.6)],.5,g,.03,p=(0,-.72,5.8)); limb((0,-.75,7.4),(0,-.75,8.3),.07,l); limb((-.28,-.75,8.0),(.28,-.75,8.0),.07,l)
    for s in(-1,1):
        x=s*2.35; box((x,-.3,4.6),(1.9,2.0,9.2),g,.05)
        for q in(-.88,.88): box((x+q,-1.3,4.3),(.26,.3,8.6),l,.04)
        for z in(2.9,5.6,8.2,9.3): box((x,-.3,z),(2.15,2.25,.18),l,.04)
        for z,h in((.75,1.1),(3.4,1.0)): vom(x,-1.31,z,.62,h,k); 
        for q in(-.36,.36): vom(x+q,-1.31,6.1,.42,1.1,k); vom(x+.0,-1.31,8.45,.3,.3,k,.12) if q>0 else None
        for q in(-.8,.8):
            for y in(-1.1,.5): cyl((x+q,y,9.65),.14,.6,l,r2=.02,b=0)
        for y in(-.75,.15): vom(x+s*.0,-1.31,6.1,.0001,.0001,k)
        limb((x,-.3,9.3),(x,-.3,10.3),.06,l); limb((x-.24,-.3,10.0),(x+.24,-.3,10.0),.06,l)
    vom(0,-.83,.5,1.15,1.5,k); vien(0,-.88,2.0,.63,.1,l); [limb((k_*.63,-.88,.5),(k_*.63,-.88,2.0),.1,l) for k_ in(-1,1)]; cyl((0,-.84,4.35),.8,.1,mat('F7C65B',.3,.4,.35),r=(90,0,0),b=0); tor((0,-.88,4.35),.82,.11,l,r=(90,0,0)); [limb((0,-.9,4.35),(.78*math.cos(a),-.9,4.35+.78*math.sin(a)),.04,l) for a in[i*math.pi/4 for i in range(8)]]; box((0,-.82,3.1),(2.7,.2,.16),l,.03)
    shape([(-3.1,0),(3.1,0),(0,1.5)],3.4,'9A5B44',.03,p=(0,1.1,5.8))
def quan_chuong():
    "cổng thành: vòm cuốn đủ rộng cho cả ba làn"
    br=mat('BE7A4E',.75,.05,0,bump=.6); o=box((0,0,3.1),(12.6,2.2,6.2),br,.1); khoet(o,[lon(0,-.5,6.5,2.0),lon(-4.9,-.5,1.3,2.2),lon(4.9,-.5,1.3,2.2)]); [setattr(f,'use_smooth',False) for f in o.data.polygons]; [setattr(f,'use_smooth',False) for c in bpy.data.objects if c.get('cut') for f in c.data.polygons]; o.modifiers.remove(o.modifiers['b']) if 'b' in o.modifiers else 0; o.modifiers.remove(o.modifiers['n']) if 'n' in o.modifiers else 0
    for z,w,h in((6.2,12.9,.26),(.0,0,0)): 
        if w: box((0,0,z),(w,2.5,h),DA,.05)
    P=[(3.38*math.cos(t),1.5+3.38*math.sin(t)) for t in[i*math.pi/24 for i in range(25)]]; tube([(x,-1.12,z) for x,z in[(3.38,.1),(3.38,.8)]+P+[(-3.38,.8),(-3.38,.1)]],.16,'E9DDC4')
    for s in(-1,1): Q=[(s*4.9+.74*math.cos(t),1.7+.74*math.sin(t)) for t in[i*math.pi/12 for i in range(13)]]; tube([(x,-1.12,z) for x,z in[(s*4.9+.74,.1),(s*4.9+.74,.9)]+Q+[(s*4.9-.74,.9),(s*4.9-.74,.1)]],.09,'E9DDC4')
    for i in range(17): box((-6.0+i*.75,-1.05,6.6),(.46,.24,.6),br,.05)
    random.seed(5)
    for i in range(46):
        x,z=random.uniform(-6,6),random.uniform(.5,5.9)
        if abs(x)<3.8 and z<1.5+math.sqrt(max(0,3.8**2-x*x)) or 3.9<abs(x)<5.9 and z<2.8: continue
        box((x,-1.11,z),(.5,.05,.2),('A9683F','D08C5E')[i%2],.02)
    box((0,.1,7.4),(5.2,1.9,1.9),'E8C27E',.05); [box((x,-.88,7.3),(.8,.06,1.3),'7E3A24',.02) for x in(-1.7,0,1.7)]; [cyl((x,-1.0,7.35),.12,1.9,GO,b=0) for x in(-2.5,-.85,.85,2.5)]
    mai(8.2,3.4,1.7,2.1,.9,.75,.6); box((0,.1,9.05),(3.8,1.4,.5),'E8C27E',.04); mai(9.25,2.7,1.35,1.7,.06,1.1,.6); box((0,-1.2,5.55),(4.3,.14,.8),'7E3A24',.05); text('Ô QUAN CHƯỞNG',(0,-1.3,5.52),.58,mat('FFD45A',.4,.3,.3),.03,.005)
def long_bien(ten=1):
    "một khung của cầu Long Biên; game xếp nhiều khung nối nhau"
    c='8A5A44'; d='6E4535'
    for s in(-1,1):
        for y in(-.35,.35): box((s*3.55,y*1.12,3.6),(.3,.22,7.0),c,.03)
        for i in range(8): limb((s*3.55,-.35 if i%2 else .35,.2+i*.78),(s*3.55,.35 if i%2 else -.35,.98+i*.78),.05,d)
        box((s*3.55,0,.1),(.7,1.1,.3),DA,.05); limb((s*3.5,-.4,4.7),(s*2.3,-.4,6.0),.1,c)
    for z in(5.9,7.0): box((0,-.35,z),(7.4,.2,.24),c,.03); box((0,.35,z),(7.4,.2,.24),c,.03)
    for i in range(8): x=-3.5+i*.875; limb((x,-.38,5.95 if i%2 else 6.95),(x+.875,-.38,6.95 if i%2 else 5.95),.07,d); box((x,-.38,6.45),(.09,.09,1.0),d,0)
    P=[(-3.6+i*.6,-.38,7.05+1.15*math.sin(i/12*math.pi)) for i in range(13)]; tube(P,.14,c)
    for i in range(1,12): limb((P[i][0],-.38,7.05),P[i],.05,d)
    if ten: box((0,-.52,6.45),(4.4,.1,.86),'2E6B4F',.05); text('CẦU LONG BIÊN',(0,-.6,6.42),.62,mat('FFF6E0',.4,.2,.3),.03,.005)
ITEMS=dict(khue_van=(khue_van,20),mot_cot=(mot_cot,20),the_huc=(the_huc,12),cot_co=(cot_co,18),nha_hat=(nha_hat,14),nha_tho=(nha_tho,16),quan_chuong=(quan_chuong,0),long_bien=(long_bien,0),long_bien_2=(lambda:long_bien(0),0))
def khop(k=1.02):
    cm=bpy.context.scene.camera; bpy.context.view_layer.update(); M=cm.matrix_world.inverted(); xs,ys=[],[]; dg=bpy.context.evaluated_depsgraph_get()
    for ob in bpy.context.scene.objects:
        if ob.type in('MESH','CURVE','FONT') and not ob.hide_render:
            e=ob.evaluated_get(dg); me=e.to_mesh(); W=M@e.matrix_world
            for v in me.vertices: p=W@v.co; xs.append(p.x); ys.append(p.y)
            e.to_mesh_clear()
    w,h=max(xs)-min(xs),max(ys)-min(ys); s=bpy.context.scene.render; cm.data.ortho_scale=max(w,h)*k; L=max(s.resolution_x,s.resolution_y); s.resolution_x=int(L*min(1,w/h)); s.resolution_y=int(L*min(1,h/w)); cm.location=cm.matrix_world@V(((max(xs)+min(xs))/2,(max(ys)+min(ys))/2,0)); return w,h
if __name__=='__main__':
    os.makedirs('out/m',exist_ok=True); L=int(os.environ.get('L','900'))
    for n in sys.argv[2:] or list(ITEMS):
        f,r=ITEMS[n]; reset(L,L,int(sys.argv[1]))
        with G((0,0,0),(0,0,r)): f()
        world('CFE2FF',.62); sun(3.1,(50,-14,-32)); sun(.7,(60,0,150),(1,.95,.85)); e=math.radians(5 if r else 2); cam((0,-40*math.cos(e),40*math.sin(e)+3),(0,0,3),12); w,h=khop(); shoot(f'out/m/{n}.png'); print('KT',n,round(w,2),round(h,2),flush=True)
