"""Trang chủ ổn định (Giang 24/12): máy đã cài app không hiện "Tải app"; câu "tối nay…" không lấy câu soạn sẵn;
trang và JS luôn cùng phiên bản; footer không còn link chết."""
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ.update({"XANH24_DATA_DIR": tmp, "XANH24_DB": os.path.join(tmp, "t.db"), "XANH24_ADMIN_PASSWORD": "Admin@2026x",
                   "XANH24_GUEST": "1", "XANH24_MAI": "1", "ANTHROPIC_API_KEY": "test"})
sys.path.insert(0, os.path.join(ROOT, "server"))
import app as A  # noqa: E402
import ai_usage  # noqa: E402
import mai_general as MG  # noqa: E402
import mai_qa  # noqa: E402
import sb_mai  # noqa: E402

A.create_app()
ok = 0


def check(cond, msg):
    global ok
    if not cond:
        print("FAIL:", msg)
        sys.exit(1)
    ok += 1
    print("  ✓", msg)


def read(*p):
    with open(os.path.join(ROOT, "web", *p), encoding="utf-8") as f:
        return f.read()


# ---- câu soạn sẵn trong kho (đúng câu thật đã trả lời nhầm)
kb = {"id": "L289", "t": "Checktour & lịch trình", "k": ["Thứ Hai", "đóng cửa", "lịch trình"], "a": "Thứ Hai bảo tàng nghỉ.",
      "a_en": "", "q": ["Thứ Hai ở Hà Nội nên đi đâu?", "Bảo tàng nào nghỉ Thứ Hai", "Thứ Hai đi chơi đâu Hà Nội"]}
sb_mai.learned = lambda slug: [kb]
real = ai_usage.budget
ai_usage.budget = lambda *a, **k: dict(real(*a, **k), kb_first=True)


class Asked(Exception):
    pass


def ask_ai(*a, **k):
    raise Asked


MG.events_ctx = ask_ai  # bước đầu của đường gọi AI
with A.app.app_context():
    for s in ("Tối nay Hà Nội có gì chơi?", "Hôm nay ở Hà Nội đi chơi đâu", "Cuối tuần này đi chơi đâu Hà Nội"):
        try:
            r = MG.think(s)
        except Asked:
            r = None
        check(r is None, f"hỏi theo thời điểm → AI trả lời với dữ liệu hôm nay: {s}")
    check(MG.think("Thứ Hai đi chơi đâu Hà Nội").get("kb") == "L289", "câu hỏi đúng về Thứ Hai vẫn dùng câu đã duyệt")
check(mai_qa.is_now("What is on tonight?") and not mai_qa.is_now("Hồ Gươm ở đâu"), "nhận đúng câu gắn với thời điểm")

# ---- giao diện
home, js, sw, css = read("home", "index.html"), read("js", "x24-home.js"), read("sw.js"), read("css", "x24-ui.css")
check('classList.contains(\'in-app\')' in js and 'c.add("in-app")' in home and ".in-app .hd .btn.app" in css and ".has-app .hd .btn.app" in css,
      "đang mở trong app hoặc máy đã cài: ẩn nút Tải app")
check('href="#"' not in home, "trang chủ không còn link chết")
check(home.index("/js/mai-voice.js") < home.index("/js/x24-home.js"), "nút mic ở trang chủ nghe được ngay")
ids = set(re.findall(r'id="([^"]+)"', home))
check(set(re.findall(r"\$\('#([A-Za-z]+)'\)", js)) <= ids, "mọi phần tử JS cần đều có trong trang")
check("offlinePage(url)" in sw and "networkFirst(req, SHELL, 3000)" in sw, "JS/CSS lấy bản mới trước; mất mạng không mở nhầm bản đồ")
print(f"OK {ok} kiểm tra")
