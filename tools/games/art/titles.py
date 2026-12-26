from items import *
T=dict(don_nha=[('Nhà Nhỏ','FFC21A'),('Ngăn Nắp','C79BFF')],go_ket=[('Gỡ Rối','FFC21A'),('Phố Cổ','FF6A4D')],chay_bo=[('Chạy Bộ','FFC21A'),('Hồ Gươm','4FD08A')],o_an_quan=[('Ô Ăn Quan','FFC21A'),('Ghế Đá','6CC7FF')],tra_da=[('Quán Trà Đá','FFC21A'),('Cô Ba','FF8FB4')])
ITEMS=T
if __name__=='__main__':
    os.makedirs('out/t',exist_ok=True)
    for n in sys.argv[2:] or list(T):
        reset(760,420,int(sys.argv[1]))
        for i,(s,c) in enumerate(T[n]):
            z=.62-i*1.0; sz=1.25
            text(s,(0,0,z),sz,mat(c,.2,.9),.12,.035,space=1.09,off=.006)
            text(s,(0,.16,z),sz,mat('4A1590',.35,.3),.1,.04,space=1.09,off=.075)
            text(s,(0,.32,z-.03),sz,mat('FFFFFF',.4,.2),.05,.04,space=1.09,off=.115)
        light((-3,-5,6),(0,0,0),3,520); light((3,-6,1),(0,0,0),4,200); cam((0,-8,.9),(0,0,0),5); a=fit(1.03); 
        sc=bpy.context.scene; r=(a[3]-a[2])/(a[1]-a[0]); sc.render.resolution_y=int(760*r*1.02)+6; sc.camera.data.ortho_scale=(a[1]-a[0])*1.03
        shoot(f'out/t/{n}.png')
