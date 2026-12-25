"""Thu gọn mô hình Vosk tiếng Việt cho trình duyệt: thay văn phạm chung (Gr.fst, 25 MB) bằng một văn phạm rỗng chỉ còn bảng chữ của các từ cần nghe.
Bộ nghe được giao danh sách từ thì tự dựng văn phạm mới, nên kết quả gần như y hệt (25/12/2026: gọi đúng 82/85, bằng bản đầy đủ).

  python3 tools/mai_nghe/thu_gon.py vosk-model-small-vn-0.4 vi-nho '["mai","ơi",…]'  &&  tar czf vi.tgz vi-nho  # rồi cắt mỗi tệp 3,9 MB vào web/vendor/mai-nghe
"""
import struct,sys,json,shutil,os
S,D=sys.argv[1:3]
WORDS=json.loads(sys.argv[3])
shutil.rmtree(D,ignore_errors=True); shutil.copytree(S,D)
b=open(S+'/graph/Gr.fst','rb').read()
# FstHeader: magic, fsttype, arctype, version i32, flags i32, props u64, start i64, nstates i64, narcs i64, rồi isymbols, osymbols
p=4
def s():
    global p
    n=struct.unpack_from('<i',b,p)[0]; r=b[p+4:p+4+n]; p+=4+n; return r
s();s(); ver,flags,props,st,ns,na=struct.unpack_from('<iiQqqq',b,p); p+=40
def syms():
    global p
    assert struct.unpack_from('<i',b,p)[0]==2125658996; p+=4
    name=s(); av,n=struct.unpack_from('<qq',b,p); p+=16; o=[]
    for _ in range(n):
        w=s(); k=struct.unpack_from('<q',b,p)[0]; p+=8; o.append((w,k))
    return name,av,o
print(ver,flags,ns,na)
name,av,T=syms(); d=dict(T); print(len(T),T[:3],[w for w in WORDS if w.encode() not in d],b'[unk]' in d)
keep=[(w,k) for w,k in T if k==0 or w in (b'[unk]',) or w.decode() in WORDS or w.startswith(b'#') or w in(b'<s>',b'</s>')]
print(len(keep))
P=lambda x:struct.pack('<i',len(x))+x
tab=struct.pack('<i',2125658996)+P(name)+struct.pack('<qq',av,len(keep))+b''.join(P(w)+struct.pack('<q',k) for w,k in keep)
w1=d[b'[unk]']
h=struct.pack('<i',2125659606)+P(b'vector')+P(b'standard')+struct.pack('<iiQqqq',2,3,3,0,1,1)
# 1 trạng thái: final=0, 1 cung
body=struct.pack('<f',0.0)+struct.pack('<q',1)+struct.pack('<iifi',w1,w1,0.0,0)
open(D+'/graph/Gr.fst','wb').write(h+tab+tab+body)
