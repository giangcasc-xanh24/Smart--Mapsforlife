import sys,glob
from PIL import Image
fs=sorted(glob.glob(sys.argv[1])); n=int(sys.argv[3]); S=int(sys.argv[4])
im=Image.new('RGB',(n*S,-(-len(fs)//n)*S),(150,190,225))
for i,f in enumerate(fs):
    a=Image.open(f).convert('RGBA'); a.thumbnail((S,S)); im.paste(a,(i%n*S,i//n*S),a)
im.save(sys.argv[2])
