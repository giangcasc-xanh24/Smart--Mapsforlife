from PIL import Image,ImageFilter,ImageDraw
import os; A=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../../web/games/art/')
o=lambda k:Image.open(A+k+'.webp').convert('RGBA')
def sc(scene,items,out):
  c=o(scene)
  for k,h,cx,by in items:
    i=o(k); i=i.crop(i.getbbox()); w=round(i.width*h/i.height); i=i.resize((w,h),3)
    m=Image.new('L',c.size,0); ImageDraw.Draw(m).ellipse((cx-w*.48,by-22,cx+w*.5,by+14),fill=120); s=Image.new('RGBA',c.size,(20,15,50,0)); s.putalpha(m.filter(ImageFilter.GaussianBlur(9))); c.alpha_composite(s); c.alpha_composite(i,(round(cx-w/2),round(by-h)))
  c.convert('RGB').save(A+out+'.webp',quality=84,method=6)
sc('s/pho',[('v/bus_0',150,240,690),('v/taxi_2',118,540,700),('v/xe_may_0',120,120,835),('v/oto_do_0',118,330,840),('v/xich_lo_2',150,565,850),('v/oto_xanh_2',118,130,985),('v/bus_xanh_2',150,470,1000),('v/xe_ga_0',120,150,1120),('v/oto_tim_0',118,360,1130),('v/oto_la_2',118,585,1130)],'s/pho_bia')
def run(k,n): r=o0(k); return r.crop((240*n,0,240*n+240,320))
o0=o
def o(k):
  if ':' in k: a,n=k.split(':'); return run(a,int(n))
  return o0(k)
sc('s/ho',[('r/anh:4',330,215,1160),('i/sao',80,360,1010),('r/co:1',360,490,1190)],'s/ho_bia')
