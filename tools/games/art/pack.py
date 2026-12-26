import os,glob
from PIL import Image
D='/home/user/Smart--Mapsforlife/web/games/art/'
def crop(im,pad=3):
    b=im.getchannel('A').point(lambda v:255 if v>6 else 0).getbbox(); return im.crop((max(0,b[0]-pad),max(0,b[1]-pad),min(im.width,b[2]+pad),min(im.height,b[3]+pad)))
def save(im,n,q=86):
    p=D+n+'.webp'; os.makedirs(os.path.dirname(p),exist_ok=True); im.save(p,quality=q,method=4)
for f in glob.glob('out/i/*.png'):
    n=os.path.basename(f)[:-4]; im=crop(Image.open(f).convert('RGBA')); m=60 if n.startswith('soi') and n!='soi_quan' else 320 if n in('cay_to','ghe_da','rao') else 208; im.thumbnail((m,m),Image.LANCZOS); save(im,'i/'+n)
for f in glob.glob('out/c/*.png'): save(Image.open(f).convert('RGBA').resize((252,336),Image.LANCZOS),'c/'+os.path.basename(f)[:-4])
for f in glob.glob('out/v/*.png'): save(Image.open(f).convert('RGBA'),'v/'+os.path.basename(f)[:-4])
for w in('co','anh'):
    s=Image.new('RGBA',(2400,320))
    for i in range(10): s.paste(Image.open(f'out/r/{w}_{i if i<8 else ("nhay","truot")[i-8]}.png').convert('RGBA'),(i*240,0))
    save(s,'r/'+w)
for f in glob.glob('out/t/*.png'): im=Image.open(f); im.thumbnail((760,600),Image.LANCZOS); save(im,'t/'+os.path.basename(f)[:-4])
for f in glob.glob('out/s/*.png'):
    im=Image.open(f); n=os.path.basename(f)[:-4]; save(im.convert('RGBA') if n in('ke','quay') else im.convert('RGB'),'s/'+n,84)
