"""Mai đọc giá tiền / giá Xu thành chữ: "135.000₫" → "một trăm ba mươi lăm ngàn đồng" (máy chủ TTS và trình duyệt cùng công thức)."""
import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))
import vi_number as V
import mai_tts

ok = 0
def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg); sys.exit(1)
    ok += 1; print("  ✓", msg)

CASES = {
    "Giá 135.000₫ nhé": "Giá một trăm ba mươi lăm ngàn đồng nhé",
    "2.000 Xu Go!": "hai ngàn Xu Go!",
    "500k": "năm trăm ngàn",
    "1,5 triệu": "một phẩy năm triệu",
    "105.000đ": "một trăm linh năm ngàn đồng",
    "21.000đ, 24.000đ, 15.000 đ": "hai mươi mốt ngàn đồng, hai mươi tư ngàn đồng, mười lăm ngàn đồng",
    "1.050.000đ": "một triệu không trăm năm mươi ngàn đồng",
    "1.001.000đ": "một triệu không trăm linh một ngàn đồng",
    "Từ 500.000 đến 1 triệu": "Từ năm trăm ngàn đến một triệu",
    "Gói 20000 VND": "Gói hai mươi ngàn đồng",
    "10.000.000.000đ": "mười tỷ đồng",
    "tặng 400 Xu thưởng": "tặng bốn trăm Xu thưởng",
    "899.000đ/đôi": "tám trăm chín mươi chín ngàn đồng/đôi",
    "2tr": "hai triệu",
    "Có 1.236 đánh giá": "Có một ngàn hai trăm ba mươi sáu đánh giá",
    "Năm 2026, 35 tuổi, 3 trận, 1 xuất": "Năm 2026, 35 tuổi, 3 trận, 1 xuất",
    "Mã XUNBA8RPH, dài 1.5m": "Mã XUNBA8RPH, dài 1.5m",
    "11.000đ": "mười một ngàn đồng",
}
for a, b in CASES.items():
    check(V.spoken_money(a) == b, f"{a} → {b}  (máy chủ: {V.spoken_money(a)})")
check(V.words(0) == "không" and V.words(110) == "một trăm mười" and V.words(1000005) == "một triệu không trăm linh năm",
      "số tròn / số có hàng không")
check("một trăm ba mươi lăm ngàn đồng" in mai_tts.speakable("Áo sơ mi giá **135.000₫** tại 5S Fashion") and
      "0243 123 456" in mai_tts.speakable("Gọi 0243123456"), "giọng đọc máy chủ dùng công thức; số điện thoại vẫn đọc từng cụm")
check(mai_tts.speakable("Price 135.000₫", "en").find("135") >= 0, "tiếng Anh không đổi")
check(mai_tts.speakable("Chào mừng đến Xanh24 Go!") == "Chào mừng đến Xanh hai tư Gâu!" and "Go!" in mai_tts.speakable("Xanh24 Go!", "en")
      and "Gò Vấp" in mai_tts.speakable("Gò Vấp"), "giọng Việt đọc \"Go!\" theo âm tiếng Anh, không đụng chữ Việt")

js = r"""
global.window = {}; global.document = {createElement(){return {set innerHTML(v){this.textContent=v.replace(/<[^>]+>/g,'')}}}};
global.navigator = {userAgent: ''};
require(process.argv[1]);
const cases = JSON.parse(process.argv[2]);
const out = {}; for (const k of Object.keys(cases)) out[k] = window.MaiSpeak.spokenMoney(k);
console.log(JSON.stringify(out));
"""
r = subprocess.run(["node", "-e", js, os.path.join(ROOT, "web/js/mai-speak.js"), json.dumps(CASES)], capture_output=True, text=True)
if r.returncode:
    print(r.stderr[-1500:])
got = json.loads(r.stdout or "{}")
for a, b in CASES.items():
    check(got.get(a) == b, f"trình duyệt: {a} → {got.get(a)}")
print(f"OK {ok}")
