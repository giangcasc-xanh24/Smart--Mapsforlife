import sys
from lib import par
f,s=sys.argv[1:3]; import importlib; names=sys.argv[3:] or list(getattr(importlib.import_module(f),'ITEMS'))
par([[sys.executable,f+'.py',s]+names[i::4] for i in range(4) if names[i::4]])
