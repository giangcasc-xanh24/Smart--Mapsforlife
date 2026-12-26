import sys
from PIL import Image
fs=sys.argv[2:]; ims=[Image.open(f).convert('RGB') for f in fs]; h=1000
ims=[i.resize((int(i.width*h/i.height),h)) for i in ims]; o=Image.new('RGB',(sum(i.width+8 for i in ims),h)); x=0
for i in ims: o.paste(i,(x,0)); x+=i.width+8
o.save(sys.argv[1],quality=85)
