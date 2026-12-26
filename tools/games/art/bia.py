from PIL import Image,ImageFilter,ImageDraw
import os; A=os.environ.get('ART') or os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../../web/games/art/')
o=lambda k:Image.open(A+k+'.webp').convert('RGBA')
def sc(scene,items,out):
  c=o(scene); f=c.width/720
  for k,w,cx,cy,*fl in items:      # w: bề ngang, (cx, cy): tâm, theo hệ 720×1600
    i=o(k); i=i.crop(i.getbbox()); i=i.transpose(0) if fl else i; w=round(w*f); h=round(i.height*w/i.width); i=i.resize((w,h),3); cx*=f; cy*=f
    m=Image.new('L',c.size,0); ImageDraw.Draw(m).rounded_rectangle((cx-w*.46,cy-h*.3,cx+w*.5,cy+h*.56) if k[0]=='v' else (cx-w*.4,cy+h*.44,cx+w*.4,cy+h*.53),20*f,fill=110); s=Image.new('RGBA',c.size,(20,15,50,0)); s.putalpha(m.filter(ImageFilter.GaussianBlur(7*f)) if 'chim' not in k else Image.new('L',c.size,0)); c.alpha_composite(s); c.alpha_composite(i,(round(cx-w/2),round(cy-h/2))) if cx-w/2>=0 and cx+w/2<=c.width else c.paste(i,(round(cx-w/2),round(cy-h/2)),i)
  c.convert('RGB').save(A+out+'.webp',quality=86,method=6)
sc('s/pho',[('v/oto_do_2',190,130,655),('v/bus_0',300,400,650),('v/xe_may_1',84,635,640),('v/tau_toa_0',330,-10,800),('v/tau_toa_0',330,330,800),('v/tau_dau_0',330,668,800),('v/taxi_0',190,150,955),('v/oto_tim_3',112,322,960),('v/xich_lo_2',180,480,955),('v/oto_xanh_1',112,640,960),('v/bus_xanh_2',300,220,1075),('v/oto_la_0',190,520,1075)],'s/pho_bia')
def run(k,n): r=o0(k); w=r.width//(6 if k[0]=='f' else 10); return r.crop((w*n,0,w*n+w,r.height))
o0=o
def o(k):
  if ':' in k: a,n=k.split(':'); return run(a,int(n))
  return o0(k)
sc('s/ho',[('f/chim:1',90,120,560),('f/chim:0',80,240,520,1),('f/chim:4',86,590,545,1),('r/anh:4',165,190,960),('i/sao',90,360,850),('r/co:1',185,520,985),('f/cho:4',150,360,1050)],'s/ho_bia')
