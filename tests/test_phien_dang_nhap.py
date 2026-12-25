"""Phiên đăng nhập dùng chung (web/js/x24-auth.js): đăng nhập ở khung Mai thì đầu trang chủ đổi ngay (Giang 25/12);
khoá cũ hết hạn không che khoá còn dùng được; máy chủ bận không bị coi là đăng xuất. Cần node."""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = r"""
const fs=require('fs'),vm=require('vm');let n=0;
const ck=(c,m)=>{if(!c){console.log('FAIL: '+m);process.exit(1)}n++;console.log('  ✓ '+m)};
const NOW=Math.floor(Date.now()/1000),jwt=(sub,iat,cms=true,ttl=43200)=>'h.'+Buffer.from(JSON.stringify({sub,iat,exp:iat+ttl,cms})).toString('base64url')+'.s'+sub+iat;
function page(store,reply){const ev={},w={addEventListener:(k,f)=>ev[k]=f};let calls=0;
 const ls={getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=String(v)},removeItem:k=>{delete store[k]}};
 vm.runInNewContext(fs.readFileSync(process.argv[2],'utf8'),{window:w,localStorage:ls,atob,JSON,Date,Promise,setTimeout:f=>setImmediate(f),
  fetch:(u,o)=>{calls++;const [s,b]=reply(o.headers.Authorization.slice(7),calls);return s?Promise.resolve({status:s,ok:s<300,json:()=>Promise.resolve(b)}):Promise.reject(new Error('net'))}});
 return {A:w.X24Auth,ev,calls:()=>calls}}
const GO='x24_go_token',CMS='x24_cms_token',old=jwt('1',NOW-90000),a=jwt('1',NOW-60),b=jwt('2',NOW-30);
const only=t=>x=>x===t?[200,{user:{username:'giang'}}]:[401,{}];
(async()=>{
 for(const [g,c] of [[old,a],[a,old]]){const s={[GO]:g,[CMS]:c},p=page(s,only(a));ck(p.A.token()===a&&(await p.A.me()).user.username==='giang','khoá cũ hết hạn không che khoá mới')}
 {const s={[GO]:b,[CMS]:a},p=page(s,only(a)),r=await p.A.me();ck(r.token===a&&!(GO in s)&&s[CMS]===a,'mã bị từ chối: bỏ đúng mã đó, dùng mã còn lại')}
 {const s={[GO]:a,[CMS]:a},p=page(s,()=>[401,{}]);ck(await p.A.me()===null&&!Object.keys(s).length,'cả hai bị từ chối: là khách')}
 {const s={[GO]:a},p=page(s,(t,i)=>i<3?[503,{}]:[200,{user:{username:'giang'}}]);ck((await p.A.me()).user&&p.calls()===3,'máy chủ bận: tự hỏi lại')}
 {const s={[GO]:a},p=page(s,()=>[0]);let e;await p.A.me().catch(x=>e=x);ck(e&&s[GO]===a,'mất mạng: báo lỗi, giữ phiên')}
 {const s={},p=page(s,only(a)),got=[];p.A.onChange(t=>got.push(t));s[GO]=a;p.ev.storage({key:GO});p.ev.storage({key:GO});ck(got.length===1&&got[0]===a,'khung Mai vừa đăng nhập: trang ngoài được báo đúng một lần');
  p.A.clear();ck(got[1]===''&&!Object.keys(s).length,'đăng xuất xoá cả hai khoá')}
 {const s={},p=page(s,only(a));p.A.set(a);ck(s[GO]===a&&s[CMS]===a,'đăng nhập ghi cả hai khoá')}
 {const s={[CMS]:b},p=page(s,only(a));p.A.set(a);ck(s[CMS]===b&&s[GO]===a,'không đá phiên còn hạn của tài khoản khác ở CMS');p.A.set(a,true);ck(s[CMS]===a,'set(t, true) thay mọi phiên')}
 {const s={[GO]:a,[CMS]:b},p=page(s,only(a)),t=jwt('1',NOW);p.A.renew(a,t);ck(s[GO]===t&&s[CMS]===b,'gia hạn chỉ thay đúng phiên cũ')}
 console.log('OK '+n+' kiểm tra')})();
"""
r = subprocess.run(["node", "-", os.path.join(ROOT, "web", "js", "x24-auth.js")], input=JS, text=True)
if r.returncode:
    sys.exit(1)


def read(*p):
    with open(os.path.join(ROOT, "web", *p), encoding="utf-8") as f:
        return f.read()


for p in (("home", "index.html"), ("guest", "index.html"), ("events", "index.html"), ("scan", "index.html"),
          ("truong", "index.html"), ("go", "app.html"), ("user", "index.html"), ("cms", "index.html")):
    s = read(*p)
    first = re.search(r"X24Auth\.|user/user\.js|cms/cms\.js", re.sub(r'<script src="/js/x24-auth\.js"></script>', "", s))
    i = s.find('<script src="/js/x24-auth.js"></script>')
    if i < 0 or not first or i > s.index(first.group(0)):
        print("FAIL: trang phải nạp x24-auth.js trước mã dùng phiên:", "/".join(p))
        sys.exit(1)
    print("  ✓", "/".join(p), "nạp x24-auth.js trước")
print("OK")
