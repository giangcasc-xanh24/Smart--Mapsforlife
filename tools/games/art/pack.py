import os,glob,sys
from PIL import Image,ImageFilter
D='/home/user/Smart--Mapsforlife/web/games/art/'
def crop(im,pad=3):
    b=im.getchannel('A').point(lambda v:255 if v>6 else 0).getbbox(); return im.crop((max(0,b[0]-pad),max(0,b[1]-pad),min(im.width,b[2]+pad),min(im.height,b[3]+pad)))
def save(im,n,q=86):
    p=D+n+'.webp'; os.makedirs(os.path.dirname(p),exist_ok=True); im.save(p,quality=q,method=4)
for f in glob.glob('out/i/*.png'):
    n=os.path.basename(f)[:-4]; im=crop(Image.open(f).convert('RGBA')); m=60 if n.startswith('soi') and n!='soi_quan' else 380 if n in('cay_to','ghe_da','rao') else 320; m=110 if m==60 else m; im.thumbnail((m,m),Image.LANCZOS)
    if n=='tay':      # viền tím để bàn tay nổi trên mọi nền
        k=Image.new('RGBA',(im.width+20,im.height+20)); k.paste(im,(10,10)); a=k.getchannel('A').filter(ImageFilter.MaxFilter(13)).filter(ImageFilter.GaussianBlur(1.2)); o=Image.new('RGBA',k.size,(74,21,144,0)); o.putalpha(a); o.alpha_composite(k); im=o
    save(im,'i/'+n)
for f in glob.glob('out/c/*.png'): save(Image.open(f).convert('RGBA').resize((480,640),Image.LANCZOS),'c/'+os.path.basename(f)[:-4])
for f in glob.glob('out/v/*.png'):      # cắt phần trống nhưng giữ đúng tâm, vẽ nhẹ hơn hẳn
    im=Image.open(f).convert('RGBA'); b=im.getchannel('A').point(lambda v:255 if v>6 else 0).getbbox(); w,h=im.size; x=max(w/2-b[0],b[2]-w/2)+3; y=max(h/2-b[1],b[3]-h/2)+3
    save(im.crop((int(w/2-x),int(h/2-y),int(w/2+x),int(h/2+y))),'v/'+os.path.basename(f)[:-4])
for w in('co','anh'):
    s=Image.new('RGBA',(3600,480))
    for i in range(10): s.paste(Image.open(f'out/r/{w}_{i if i<8 else ("nhay","truot")[i-8]}.png').convert('RGBA'),(i*360,0))
    save(s,'r/'+w)
for w in('cho','chim'):
    s=Image.new('RGBA',(1920,280))
    for i in range(6): s.paste(Image.open(f'out/f/{w}_{i}.png').convert('RGBA'),(i*320,0))
    save(s,'f/'+w)
for f in glob.glob('out/t/*.png'): im=Image.open(f); im.thumbnail((760,600),Image.LANCZOS); save(im,'t/'+os.path.basename(f)[:-4])
for f in glob.glob('out/s/*.png'):
    im=Image.open(f); n=os.path.basename(f)[:-4]
    if n in('ke','quan'): continue
    save(im.convert('RGBA') if n in('ke','quay') else im.convert('RGB'),'s/'+n,84)
for f in glob.glob('out/m/*.png'): im=crop(Image.open(f).convert('RGBA'),2); save(im,'m/'+os.path.basename(f)[:-4],82)
