"""Mai mở nhạc theo yêu cầu (Giang 24/12/2026): bolero, cải lương, vọng cổ, dân ca, nhạc xưa cho người cao tuổi; nhạc trẻ, remix cho người trẻ.

1. handle(): hiểu câu "mở bài Tình anh bán chiếu", "nghe cải lương Lệ Thuỷ", "to lên chút", "hẹn 20 phút rồi tắt" mà không cần AI,
   trả danh sách video YouTube + lệnh cho trình phát (web/js/mai-music.js).
2. Kho nhạc x24_music: mỗi dòng nhạc trong TOPICS được cron (mỗi giờ) tìm lại hằng ngày trên YouTube, xen kẽ bài mới đăng trong 45 ngày.
   Bài khách hỏi riêng thì tìm ngay rồi nhớ 20 ngày.

Luật của YouTube (đã đọc 24/12/2026): chỉ phát bằng trình phát nhúng chính thức, luôn hiện khung hình ≥ 200×200, không che, không tách tiếng khỏi hình,
không tải về, không phát khi khung hình bị ẩn; dữ liệu tìm kiếm giữ tối đa 30 ngày. search.list có hạn mức riêng 100 lượt / ngày cho cả dự án,
tách khỏi phần đăng video, nên DAILY chia sẵn: cron tối đa 37, khách tối đa 55.
Tìm bằng quyền của kênh đã nối trong Xưởng phim (film_youtube) hoặc env YOUTUBE_API_KEY. Tắt hẳn: XANH24_MUSIC=0.
"""
import html
import json
import os
import random
import re
import time
import unicodedata
import urllib.parse
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify

from db import connect, ex, now, q
from mai_elder import E, W, _hit, _pair, _raw, strip

music_bp = Blueprint("mai_music", __name__)
ICT = timezone(timedelta(hours=7))
DAILY = {"cron": 37, "ask": 55}  # cron phải ≥ số dòng nhạc để dòng nào cũng được làm mới mỗi ngày
KEEP, FRESH = 29 * 86400, 20 * 86400
SUGGEST = ["Mở nhạc bolero xưa cho tôi nghe"]
TABLES = ("x24_music", "x24_music_quota")
SCHEMA = """
CREATE TABLE IF NOT EXISTS x24_music(
  key TEXT PRIMARY KEY, query TEXT DEFAULT '', items TEXT DEFAULT '[]', topic INTEGER DEFAULT 0, tried_at INTEGER DEFAULT 0, at INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS x24_music_quota(
  day TEXT NOT NULL, who TEXT NOT NULL, n INTEGER DEFAULT 0, PRIMARY KEY(day, who)
)"""

# (mã, tên gọi, câu tìm trên YouTube, mẫu nhận ra). Dòng cụ thể đứng trước dòng chung.
TOPICS = [
    # truyện đọc (Giang 24/12/2026): đứng đầu vì "truyện ma đêm khuya" phải ra truyện ma
    ("truyen-ma", "truyện ma Đình Soạn", "MC Đình Soạn truyện ma", r"(đọc |kể |nghe )?(truyện|chuyện) (ma|kinh dị)( (mc )?đình soạn| kinh dị| đêm khuya| hay| mới| dài tập)*|(mc )?đình soạn"),
    ("dem-khuya", "truyện đêm khuya", "đọc truyện đêm khuya VOV", r"(đọc |kể |nghe )?(truyện|chuyện) (đêm khuya|ngắn|dài kỳ|audio|radio)( đêm khuya| vov| hay| mới)*|đọc truyện|sách nói"),
    ("tan-co", "tân cổ giao duyên", "tân cổ giao duyên hay nhất", r"tân cổ( giao duyên)?"),
    ("vong-co", "vọng cổ", "vọng cổ hay nhất nghệ sĩ gạo cội", r"vọng cổ|ca cổ|sáu câu"),
    ("trich-doan", "trích đoạn cải lương", "trích đoạn cải lương xưa hay nhất", r"trích đoạn( cải lương)?"),
    ("cai-luong", "cải lương", "cải lương xưa nguyên tuồng", r"tuồng cải lương|cải lương( xưa| nguyên tuồng| tuồng cổ| xã hội| hay)*|tuồng cổ"),
    ("don-ca", "đờn ca tài tử", "đờn ca tài tử Nam Bộ", r"(đờn|đàn) ca tài tử"),
    ("hoa-tau-bolero", "hoà tấu bolero", "hòa tấu guitar bolero không lời", r"(hoà|hòa) tấu( guitar| ghi ta)?( bolero| nhạc vàng)"),
    ("bolero", "bolero", "bolero nhạc vàng xưa hay nhất", r"bolero( xưa| trữ tình| hay)*|nhạc vàng( xưa| bolero| hay)*|nhạc sến|nhạc trữ tình( xưa)?|nhạc lính"),
    ("tien-chien", "nhạc tiền chiến", "nhạc tiền chiến hay nhất", r"(nhạc )?tiền chiến"),
    ("cach-mang", "nhạc cách mạng", "nhạc cách mạng bài ca đi cùng năm tháng", r"nhạc đỏ|(nhạc|ca khúc|bài hát) cách mạng|(những )?bài ca đi cùng năm tháng|nhạc bộ đội|nhạc trường sơn"),
    ("trinh", "nhạc Trịnh", "nhạc Trịnh Công Sơn Khánh Ly", r"nhạc trịnh( công sơn)?|trịnh công sơn"),
    ("quan-ho", "quan họ Bắc Ninh", "quan họ Bắc Ninh hay nhất", r"(dân ca )?quan họ( bắc ninh| cổ)*"),
    ("cheo", "chèo", "hát chèo cổ hay nhất", r"(hát |vở |nhạc |làn điệu )?chèo( cổ)?"),
    ("chau-van", "hát văn", "hát chầu văn hay nhất", r"(hát )?chầu văn|hát văn"),
    ("xam", "hát xẩm", "hát xẩm Hà Thị Cầu Xuân Hoạch", r"(hát )?xẩm"),
    ("ca-tru", "ca trù", "ca trù cổ", r"ca trù|hát ả đào"),
    ("vi-giam", "dân ca ví giặm", "dân ca ví giặm Nghệ Tĩnh hay nhất", r"(dân ca )?(ví[ ,]*(giặm|dặm))( nghệ tĩnh)?|dân ca (xứ nghệ|nghệ tĩnh)"),
    ("ca-hue", "ca Huế", "ca Huế nhã nhạc hay nhất", r"ca huế|hò huế|dân ca huế|nhã nhạc( cung đình)?( huế)?"),
    ("nam-bo", "dân ca Nam Bộ", "dân ca Nam Bộ hay nhất điệu lý", r"dân ca (nam bộ|miền nam|miền tây)|điệu lý"),
    ("hat-ru", "hát ru", "hát ru ầu ơ ba miền", r"hát ru|ru con|ầu ơ"),
    ("ngam-tho", "ngâm thơ", "ngâm thơ tiếng thơ hay nhất", r"ngâm thơ|tiếng thơ"),
    ("dan-ca", "dân ca ba miền", "dân ca ba miền hay nhất", r"dân ca( ba miền| việt nam| bắc bộ| hay)*"),
    ("sao-dan", "sáo trúc, đàn bầu", "hòa tấu sáo trúc đàn bầu đàn tranh thư giãn", r"sáo trúc|đàn (bầu|tranh|nhị|cò|kìm|nguyệt)|nhạc dân tộc|nhạc cụ dân tộc"),
    ("em-diu", "nhạc êm dễ ngủ", "nhạc không lời nhẹ nhàng dễ ngủ sáo trúc đàn tranh", r"nhạc (êm|nhẹ|nhẹ nhàng|dễ ngủ|ngủ|thư giãn|không lời|hoà tấu|hòa tấu|thiền)( dịu| nhàng| dễ ngủ| thư giãn)*"),
    ("phat-giao", "nhạc Phật giáo", "nhạc Phật giáo nhẹ nhàng", r"nhạc (phật|phật giáo|thiền phật giáo)"),
    ("xuan", "nhạc xuân xưa", "nhạc xuân xưa hay nhất", r"nhạc (xuân|tết)( xưa)?"),
    ("me-que", "bài hát về mẹ và quê hương", "bài hát về mẹ quê hương hay nhất", r"(nhạc|bài hát|bài) về (mẹ|cha|quê hương|quê)( và quê hương)?"),
    ("khieu-vu", "nhạc khiêu vũ", "hòa tấu nhạc khiêu vũ tango chachacha rumba xưa", r"nhạc (khiêu vũ|tango|dân vũ|dưỡng sinh|chachacha|rumba)|tango"),
    ("remix", "nhạc remix", "nhạc trẻ remix hay nhất", r"nhạc (trẻ |việt |sôi động )?remix( hay| mới| hot| sôi động)*|nhạc (sàn|dj|edm|nonstop)|vinahouse|nonstop( việt mix)?|remix( hay| mới| hot| sôi động)*|edm"),
    ("lofi", "nhạc lofi chill", "nhạc lofi chill Việt nhẹ nhàng hay nhất", r"(nhạc )?(lo-?fi|chill)( chill| lofi| việt| hay)*"),
    ("rap", "rap Việt", "rap Việt hay nhất", r"nhạc rap( việt)?|rap việt|nhạc hip ?hop"),
    ("ballad", "nhạc ballad", "nhạc trẻ ballad tâm trạng hay nhất", r"(nhạc )?ballad|nhạc (buồn|tâm trạng|thất tình)"),
    ("8x-9x", "nhạc trẻ 8X 9X", "nhạc trẻ 8X 9X đời đầu hay nhất", r"nhạc (trẻ )?(xưa )?(8x|9x)( ?9x)?( đời đầu)?|làn sóng xanh"),
    ("nhac-tre", "nhạc trẻ", "nhạc trẻ Việt Nam hay nhất", r"nhạc (trẻ|hot|trending|thịnh hành)( việt| mới| hay| hot| trending| hiện nay| bây giờ| sôi động)*|v-?pop"),
    ("au-my", "nhạc Âu Mỹ", "nhạc Âu Mỹ US UK hay nhất", r"nhạc (âu mỹ|us ?uk|quốc tế|tiếng anh)"),
    ("han", "nhạc Hàn", "nhạc Hàn K-pop hay nhất", r"nhạc hàn( quốc)?|k-?pop"),
]
# (tên đầy đủ, mẫu, từ thêm vào câu tìm): nghe tên là biết dòng nhạc
ARTISTS = [(n, w) for w, ns in {
    # đứng đầu: "Phan Mạnh Quỳnh" phải nhận ra trước "Mạnh Quỳnh"
    "nhạc trẻ": "Sơn Tùng M-TP|Sơn Tùng|Mỹ Tâm|Đen Vâu|Hoà Minzy|Hòa Minzy|Đức Phúc|Bích Phương|Noo Phước Thịnh|Đông Nhi|Hồ Ngọc Hà|Hoàng Thuỳ Linh|Hoàng Thùy Linh|Phương Mỹ Chi|HIEUTHUHAI|SOOBIN|Vũ Cát Tường|"
                "Phan Mạnh Quỳnh|Hồ Quang Hiếu|Đan Trường|Lam Trường|Ưng Hoàng Phúc|Bảo Thy|Khởi My|Trúc Nhân|Văn Mai Hương|Chillies|Da LAB|Karik|Đàm Vĩnh Hưng|Hà Anh Tuấn|Tùng Dương|Mỹ Linh|Thanh Lam|Lou Hoàng|Trịnh Thăng Bình",
    "cải lương vọng cổ": "Út Trà Ôn|Lệ Thuỷ|Lệ Thủy|Minh Vương|Minh Cảnh|Minh Phụng|Mỹ Châu|Bạch Tuyết|Ngọc Giàu|Thanh Nga|Thanh Sang|Út Bạch Lan|Thành Được|Hữu Phước|Diệp Lang|Thanh Tuấn|Vũ Linh|Tài Linh|"
                         "Phượng Liên|Châu Thanh|Phượng Hằng|Kim Tử Long|Ngọc Huyền|Thoại Mỹ|Trọng Phúc|Viễn Châu|Hùng Cường|Tấn Tài|Phùng Há|Thanh Kim Huệ|Thanh Hằng",
    "bolero": "Chế Linh|Thanh Tuyền|Giao Linh|Tuấn Vũ|Hương Lan|Duy Khánh|Hoàng Oanh|Phương Dung|Thanh Thuý|Thanh Thúy|Nhật Trường|Trường Vũ|Như Quỳnh|Phi Nhung|Mạnh Quỳnh|Lệ Quyên|Quang Lê|Trúc Phương|Lam Phương|Sơn Tuyền|Thiên Trang|Elvis Phương|Hoàng Thi Thơ",
    "nhạc cách mạng": "Thu Hiền|Trung Đức|Thanh Hoa|Trọng Tấn|Đăng Dương|Việt Hoàn|Anh Thơ|Tường Vi|Quốc Hương|Kiều Hưng|Thương Huyền|Lê Dung|Trần Khánh|Bích Liên|Tân Nhàn",
    "": "Khánh Ly|Thái Thanh|Sĩ Phú|Tuấn Ngọc|Ánh Tuyết|Hồng Nhung|Ngọc Tân|Văn Cao|Đoàn Chuẩn|Đặng Thế Phong|Hà Thị Cầu|Thuý Cải|Thúy Cải"}.items() for n in ns.split("|")]
_TOPIC = {t[0]: t for t in TOPICS}
STORY = ("truyen-ma", "dem-khuya")
_FIRST = {"truyen-ma": re.compile("đình soạn", re.I), "dem-khuya": re.compile("vov|đài tiếng nói|đêm khuya", re.I)}  # đúng người đọc, đúng chương trình thì lên trước
_TALE = _pair(W + r"(?:(?:đọc|kể) )?(?:truyện|chuyện) (?:ma|kinh dị|đêm khuya|ngắn|dài kỳ|audio|radio)(?: (?:mc )?đình soạn)?" + E + "|" + W + "(?:mc )?đình soạn" + E + "|" + W + "đọc truyện(?= (?:cho .{1,12} )?nghe)" + "|" + W + "(?:nghe |mở |bật |phát |cho (?:tôi|bác|ông|bà|em|anh|chị|cháu|con|mình) nghe )đọc truyện" + E)
_TRE = [(t[0], _pair(W + "(?:" + t[3] + ")" + E)) for t in TOPICS]
_ART = [(n, w, _pair(W + re.escape(n.lower()) + E)) for n, w in ARTISTS]

WHO = r"(?:tôi|tui|tớ|mình|em|anh|chị|cô|chú|bác|ông|bà|cụ|cháu|con|bố|mẹ|má|ba|cả nhà|bọn mình|chúng tôi)"
_PLAY = _pair(r"^(?:.{0,40}[,.!?] ?)?(?:(?:mai|cháu|con|em|bạn)(?: ơi| à)?,? ?)?(?:(?:hãy|làm ơn|giúp|nhờ|cho|giờ|bây giờ|lại|" + WHO + r"|mai|cháu|có thể|muốn|thích|thèm|đang|được|là|cứ) )*(mở|bật|phát|nghe|hát|ngâm)(?: |$)"
              r"|" + W + r"(?:cho|muốn|thèm|kiếm|tìm)(?: " + WHO + r")?(?: xin)?(?: được)? (?:nghe|xem)(?: |$)|" + W + r"(?:mở|bật|phát)(?: giúp| giùm| dùm| cho)?(?: " + WHO + r")?(?: nghe)? (?:một |vài |mấy |ít )?(?:bài|bản|nhạc|tuồng|vở|dân ca|cải lương|vọng cổ)" + E)
_NOUN = _pair(W + r"(?:bài hát|bài ca|bài nhạc|bản nhạc|ca khúc|nhạc|tuồng|vở|bài|truyện)" + E)
_MUSIC = _pair(W + r"(?:nhạc|bài hát|bài ca|ca khúc|đang nghe|âm lượng)" + E)
# hỏi kiến thức, đi xem, mua, soạn, học… hoặc "nghe" không phải nghe nhạc: để phần khác trả lời
_NOT = re.compile(W + r"(?:là gì|là ai|có từ|ở đâu|chỗ nào|quán|phòng trà|sự kiện|đêm nhạc|liveshow|nhạc hội|nhà hát|rạp|vé|lịch diễn|mua|bán ở|giá bao|của ai|ai (?:viết|hát|sáng tác|là)|sáng tác|soạn|viết|dịch|lời bài|lời của|kể (?:chuyện|gì|về)|nói về|nghĩa|"
                  r"thấy|hồi (?:đó|đấy|ấy|trước|xưa|còn)|(?:hay|từng|đã|vừa|mới|vẫn|toàn|đang) nghe|nghe (?:xong|hoài|mãi)|không (?:muốn|thích) nghe|đừng|học|dạy|tập|nghe nói|nghe kể|nghe đồn|nghe điện thoại|máy nghe|máy trợ thính|tai nghe|nặng tai|khó nghe|nghe kém|nghe không rõ|nghe rõ|nghe tin|đọc tin|tin tức|thời sự|đọc báo|bao lâu|bao nhiêu|thế nào|như thế nào|ra sao|vì sao|tại sao|"
                  r"có (?:tốt|lợi|hại|nên)|nên nghe|tác dụng|lợi ích|mở (?:cửa|khoá|khóa|bản đồ|đường|tài khoản|quán|hàng|app|ứng dụng|đèn|máy|hộp|mắt|trang|menu|tiệm|quà|ví|ti vi|tivi)|phát (?:hiện|sóng|âm|biểu|ban|thanh|triển|tài|quà|lương)|mở đầu|mở bài (?:cho|của) (?:bài )?văn|"
                  r"bài (?:văn|tập|thuốc|báo|viết|học|thơ|toán|luận|phát biểu|trắc nghiệm|đăng|quảng cáo)|quảng cáo|karaoke ở|đọc thơ|đọc truyện|nghe lời|nghe theo|hạt)" + E)
_NOT_A = re.compile(r"\b(la gi|la ai|o dau|su kien|dem nhac|nha hat|lich dien|loi bai|soan|dich|nghe noi|tai nghe|tin tuc|thoi su|doc bao|bao lau|bao nhieu|the nao|vi sao|tai sao|co tot|mo (cua|khoa|ban do|tai khoan|quan|app|den|may)|phat (hien|am|bieu|thanh)|bai (van|tap|thuoc|bao|viet|hoc|tho|toan))\b")

_MIN = _pair(r"(?:trong |khoảng |độ |chừng |đúng |sau )*(\d{1,3}|nửa|một|hai|mười|mười lăm|hai mươi|ba mươi|bốn mươi lăm|bốn lăm) ?(phút|tiếng|giờ|tiếng đồng hồ)(?: nữa)?(?: rồi (?:tắt|nghỉ|thôi))?" + E)
_NUM = {"nua": .5, "mot": 1, "hai": 2, "muoi": 10, "muoi lam": 15, "hai muoi": 20, "ba muoi": 30, "bon muoi lam": 45, "bon lam": 45}
_CMD = [(c, _pair(r"^(?:(?:mai|cháu|con|em)(?: ơi| à)?,? ?)?(?:(?:hãy|làm ơn|giúp|cho|" + WHO + r"|bật|mở|vặn|chỉnh|để|nghe) )*(?:" + p + r")(?: (?:đi|nào|nhé|nha|ạ|với|giúp|cho|" + WHO + r"|mai|cháu|chút|một chút|tí|một tí|xíu|lên|hơn|nữa|thôi|cái|được không|rồi))*[.!? ]*$")) for c, p in [
    ("small", r"(?:thu nhỏ|thu bé)(?: lại)?(?: (?:video|hình|phim|màn hình|khung))*(?: lại)?|(?:thoát|tắt|bỏ|hết)(?: chế độ)? (?:toàn|full|phóng to)(?: ?màn(?: hình)?)?"),
    ("full", r"(?:phóng|phóng to|xem|chiếu|mở rộng|to|video|phim|nhạc)?(?: (?:to|video|nhạc|phim|hình|nó|này|ra|lên|đang bật|thành|chế độ))* ?(?:toàn|full|kín|hết|đầy)(?: cả)? ?(?:màn(?: hình)?|screen)(?: (?:video|nhạc|phim|hình|bài|này|đang (?:bật|mở|phát|xem|nghe)))*|phóng to(?: (?:video|hình|phim|lên|ra|màn hình))*"),
    ("pause", r"(?:dừng|ngừng|ngưng)(?: lại)?(?: (?:nhạc|truyện|phim|video|bài(?: hát| này)?))*(?: lại)?|tạm (?:dừng|ngừng|nghỉ)(?: (?:nhạc|phim|video))?|dừng lại một (?:chút|lát)"),
    ("stop", r"(?:tắt|dừng|ngừng|ngưng|thôi)(?: hẳn| luôn)?(?: (?:cái )?(?:nhạc|truyện|phim|bài(?: hát| này)?|đi|tiếng|video|cải lương|bolero))*|(?:không|thôi không) nghe (?:nữa|nhạc nữa)|nghe đủ rồi"),
    ("play", r"(?:nghe|phát|mở|hát|chạy|bật|xem|chiếu)(?: (?:nhạc|phim|video|bài hát))? tiếp(?: (?:nhạc|phim|video|bài hát))?|tiếp tục(?: nghe| phát| nhạc| hát| xem| phim| bật)*|(?:mở|bật|phát) lại(?: (?:nhạc|phim|video))?|(?:mở|bật)? ?(?:nhạc|phim) (?:lên|lại|tiếp)"),
    ("next", r"(?:đổi|chuyển|sang|qua|bỏ|nghe|hát)?(?: qua| sang)? ?(?:bài|truyện|tập|phim|video) (?:khác|tiếp(?: theo)?|kế(?: tiếp)?|sau|này đi)|đổi bài|chuyển bài|next"),
    ("prev", r"bài (?:trước|vừa rồi|lúc nãy)"),
    ("up", r"(?:tiếng |nhạc |âm lượng |loa )?(?:(?:to|lớn)(?: tiếng)?(?: lên| hơn| nữa| thêm)+|(?:to|lớn) (?:tiếng|nhạc)(?: lên)?|tăng (?:âm lượng|tiếng|loa)|nhỏ quá|bé quá|không nghe thấy gì)(?: nhạc| tiếng)?"),
    ("down", r"(?:tiếng |nhạc |âm lượng |loa )?(?:(?:nhỏ|bé|khẽ)(?: tiếng)?(?: lại| xuống| bớt| đi| hơn| nữa| thôi)+|(?:nhỏ|bé) (?:tiếng|nhạc)(?: lại| xuống)?|giảm (?:âm lượng|tiếng|loa)|bớt (?:to|ồn)|to quá|ồn quá|lớn quá)(?: nhạc| tiếng)?"),
]]
# độ sáng màn hình: hiểu cả khi không mở nhạc, nên câu phải nói rõ "sáng" hoặc "màn hình"
_HEAD, _END = r"^(?:(?:mai|cháu|con|em)(?: ơi| à)?,? ?)?(?:(?:hãy|làm ơn|giúp|cho|để|chỉnh|" + WHO + r") )*", r"(?: (?:đi|nào|nhé|nha|ạ|với|giúp|cho|" + WHO + r"|mai|cháu|chút|một chút|tí|một tí|xíu|nữa|hơn|bớt|lại|xuống|lên|được không|rồi|thôi|quá))*[.!? ]*$"
_LIGHT = [(c, _pair(_HEAD + "(?:" + p + ")" + _END)) for c, p in [
    ("lock", r"(?:tắt|khoá|khóa|đóng)(?: hẳn| luôn| ngay)? (?:cái )?(?:màn hình|máy|điện thoại|màn)(?: (?:điện thoại|máy|này|của " + WHO + r"))*(?: (?:lại|luôn|ngay|hẳn))*|(?:màn hình|máy) (?:tắt|khoá|khóa)"),
    ("dark", r"(?:tối|làm tối)(?: hẳn| đen)? (?:cái )?màn hình|màn hình tối (?:hẳn|đen|nhất)|(?:độ )?sáng (?:thấp|nhỏ|tối) nhất|giảm (?:độ )?sáng (?:hết cỡ|tối đa)"),
    ("auto", r"(?:trả|đưa)?(?: lại)? ?(?:độ )?sáng(?: màn hình)?(?: về| lại| như)* (?:bình thường|tự động|như cũ|ban đầu)|(?:mở|bật) (?:lại )?màn hình"),
    ("dim", r"(?:giảm|hạ|bớt|vặn)(?: nhỏ| bớt)? (?:độ |ánh )?sáng(?: (?:của )?màn hình| điện thoại)?|(?:độ sáng )?màn hình (?:tối|dịu|sáng)(?: bớt| lại| đi| xuống| hơn| quá)*(?<! tối quá)|(?:để |làm )?tối (?:bớt|đi|xuống)(?: màn hình)?|(?:để |làm )?(?:màn hình )?dịu (?:bớt|đi|xuống)(?: màn hình)?|(?:sáng|chói)(?: màn hình| mắt)? quá|chói mắt"),
    ("lit", r"tăng (?:độ |ánh )?sáng(?: (?:của )?màn hình| điện thoại)?|(?:cho )?(?:màn hình )?sáng (?:lên|hơn)|màn hình tối quá"),
]]
_SCREEN = re.compile(r"\b(?:mặt|mắt|mặc|mạng|màng|mành|mang|man|bàn|màn) (?:hình|hìn|hỉnh|mình)\b", re.I)  # máy hay nghe "màn hình" thành "mặt hình"
_FULL = re.compile(r"\b(?:phun|phung|phul|phu|phủ|phú|phùn|ful|fun|fu)(?: kín)? (?=màn hình\b)", re.I)  # "full màn hình" nghe thành "phun màn hình"
_LEVEL = _pair(W + r"độ sáng(?: \w+){0,4} (\d{1,3}) ?(?:%|phần trăm)?" + E)
_VOL = _pair(W + r"(?:âm lượng|tiếng|loa)(?: \w+){0,3} (\d{1,3}) ?(?:%|phần trăm)?")
_TIMER = _pair(W + r"(?:hẹn giờ|hẹn|tự tắt|tắt nhạc sau|tắt sau|nghe thêm|cho nghe thêm|thêm)" + E)

_LEAD = re.compile(r"^(?:(?:mai|cháu|con|em|bạn)(?: ơi| à)?[,! ]+|(?:hãy|làm ơn|giúp|nhờ|giờ|bây giờ|muốn|thích|thèm|đang|được|xin|cứ|lại|giùm|dùm|có thể|là|mở|bật|phát|tìm|kiếm|hát|cho|nghe|xem|chọn|một|1|vài|mấy|ít|những|các|chút|" + WHO + r")(?: +|$))")
_LEAD2 = re.compile(r"^(?:(?:bài hát|bài ca|bản nhạc|ca khúc|bài|bản)(?: của| do)?|nhạc của|nhạc|vở|tuồng|(?:đọc |kể )?truyện)(?: |$)")
_TAIL = re.compile(r"(?:[,. ]+(?:(?:đi|nào|nhé|nha|nhá|ạ|với|nghe)[, ]+(?:mai|cháu|con|em)(?: ơi| ạ)?|cho " + WHO + r"|(?:mai|cháu) ơi|đi|nào|nhé|nha|nhá|ạ|với|cái|coi|được không|được chứ|giùm|dùm|giúp|hộ|cho|nghe|xem|chơi|cho vui|cho đỡ buồn|trên youtube|từ youtube|youtube|trên mạng|của mai|bây giờ|lúc này|hay hay|gì đó|gì cũng được)|[.!?, ])+$")
_BADT = re.compile(r"cờ vàng|quốc hận|việt cộng|vnch|cộng sản|chống phá|phản động|biểu tình|tin nóng|bóc phốt|chửi|18\+|xxx|sex|reaction|cá độ|nhà cái|casino|bay phòng|bay lắc|kẹo ke|phê ke|đập đá|ma t[uú][yý]", re.I)

_KARA = re.compile(r"karaoke|tập hát|dạy hát|hướng dẫn|nhạc đệm|tone (?:nam|nữ)|dễ hát|dể hát|dây (?:kép|đào)", re.I)

_BEAT, _MIX = re.compile(r"\bbeat\b", re.I), re.compile(r"remix|rap|edm|house|nonstop|\bdj\b", re.I)  # "beat" trong tên bài remix, rap không phải nhạc đệm


def _sung(items, text):
    """Khách muốn nghe hát: bỏ bản karaoke, nhạc đệm, dạy hát, trừ khi chính họ xin."""
    if _KARA.search(text or "") or _BEAT.search(text or ""):
        return items
    return [x for x in items if not _KARA.search(x["t"]) and "karaoke" not in x["ch"].lower() and (_MIX.search(f"{text} {x['t']}") or not _BEAT.search(x["t"]))]


def enabled():
    return os.environ.get("XANH24_GUEST", "").strip() == "1" and os.environ.get("XANH24_MUSIC", "").strip() != "0"


def init_music(log=print):
    if not enabled():
        return False
    from film_comments import secure
    conn = connect()
    try:
        for s in SCHEMA.split(";"):
            if s.strip():
                conn.execute(s.strip())
        secure(conn, TABLES)
        conn.commit()
    finally:
        conn.close()
    log("  (Mai mở nhạc theo yêu cầu: đã bật)")
    return True


# ------------------------------------------------------------------ hiểu câu nói
def minutes(raw):
    m = _hit(_MIN, raw)
    if not m:
        return 0
    w = strip(m.group(1))
    n = _NUM[w] if w in _NUM else float(m.group(1)) if m.group(1).isdigit() else 0
    return max(5, min(120, int(n * (1 if strip(m.group(2)) == "phut" else 60)))) if n else 0


def command(raw, playing):
    """Lệnh cho trình phát: {"cmd": …, "v": …} hoặc None. Câu cụt ("to lên", "bài khác") chỉ hiểu khi đang mở nhạc."""
    if len(raw) > 70:
        return None
    raw = _FULL.sub("full ", _SCREEN.sub("màn hình", raw))
    says = bool(_hit(_MUSIC, raw))
    if not (playing or says):
        return None
    mins = minutes(raw)
    if mins and _hit(_TIMER, raw):
        return {"cmd": "timer", "v": mins}
    m = _hit(_VOL, raw)
    if m and not mins:
        return {"cmd": "vol", "v": max(5, min(100, int(m.group(1))))}
    for c, pat in _CMD:
        if _hit(pat, raw):
            return {"cmd": c}
    return None


_OK = re.compile(r"^(?:(?:ok|oke|okê|okay|ừ|ừm|ờ|vâng|dạ|được|đúng|rồi|thế|vậy|thì|mai|ơi)[ ,.!]+)+", re.I)
_OFF = _pair(r"^(?:(?:hãy|làm ơn|giúp|cho|" + WHO + r") )*(?:tắt|khoá|khóa)(?: (?:nó|luôn|hẳn|ngay|giúp|cho|đi|lại|nhé|nha|nào|ạ|với|mai|" + WHO + r"))*[.!? ]*$")
_SCR_OFF = re.compile(r"tắt (?:được |hẳn )?màn hình|khoá (?:được )?máy|màn hình tối nhất", re.I)


def light(raw, scr, hist=None):
    """Màn hình: tắt (khoá máy) và chỉnh độ sáng. scr: 4 = app tắt được màn hình nhưng còn phải xin quyền, 3 = tắt được ngay, 2 = app Android chỉ chỉnh được độ sáng thật, 1 = trình duyệt (chỉ làm tối được khung của Mai), 0 = trang hoặc app bản cũ."""
    if len(raw) > 70:
        return None
    raw = _OK.sub("", _SCREEN.sub("màn hình", raw))
    m = _hit(_LEVEL, raw)
    c = "level" if m else next((k for k in ("lit", "lock", "dark", "auto", "dim") if _hit(dict(_LIGHT)[k], raw)), "")
    if not c and _hit(_OFF, raw) and hist and _SCR_OFF.search(hist[-1].get("a") or ""):  # "Ok, tắt đi" ngay sau câu nói về tắt màn hình
        c = "lock"
    if not c:
        return None
    if c == "lock" and scr != 2:
        t = {0: "Dạ, bản đang mở chưa tắt được màn hình. Anh/chị bấm nút nguồn ở cạnh máy giúp Mai ạ. Có bản mới thì bấm Cập nhật, lần sau Mai tắt giúp.",
             1: "Dạ, trình duyệt không cho Mai tắt màn hình. Anh/chị bấm nút nguồn ở cạnh máy giúp Mai ạ. Mở bằng app Xanh24 Go! trên Android thì Mai tắt được.",
             3: "Dạ, Mai tắt màn hình đây ạ.",
             4: "Dạ, lần đầu máy cần anh/chị cho phép Mai tắt màn hình. Anh/chị chạm Tiếp tục rồi chạm Kích hoạt giúp Mai ạ."}[scr]
        return {"kind": "music", "by": "mau", "text": t, **({"music": {"cmd": "lock"}} if scr > 2 else {})}
    if not scr:
        return {"kind": "music", "by": "mau", "text": "Dạ, bản đang mở chưa chỉnh được độ sáng. Anh/chị đóng Xanh24 Go! rồi mở lại, có báo bản mới thì bấm Cập nhật giúp Mai ạ."}
    v = max(1, min(100, int(m.group(1)))) if m else 0
    if scr == 1:
        t = "Dạ, Mai để khung này sáng lại bình thường rồi ạ." if c in ("lit", "auto") or v > 60 else "Dạ, trình duyệt không cho Mai chỉnh độ sáng của máy, nên Mai làm tối khung này thôi ạ. Mở bằng app Xanh24 Go! trên Android thì Mai giảm được độ sáng thật."
    else:
        t = {"dim": "Dạ, Mai giảm độ sáng màn hình rồi ạ. Muốn tối nữa anh/chị cứ bảo Mai.", "lit": "Dạ, Mai tăng độ sáng màn hình rồi ạ.", "auto": "Dạ, Mai trả độ sáng về như cũ rồi ạ.",
             "lock": "Dạ, bản app này chưa tắt hẳn được màn hình nên Mai để tối nhất, chạm vào là sáng lại. Muốn tắt hẳn anh/chị bấm nút nguồn. Cập nhật app rồi thì Mai tắt giúp được ạ.",
             "dark": "Dạ, Mai để màn hình tối nhất rồi ạ. Nhạc vẫn chạy, chạm vào màn hình là sáng lại.", "level": f"Dạ, Mai để độ sáng màn hình {v} phần trăm ạ."}[c]
    return {"kind": "music", "by": "mau", "text": t, "music": {"cmd": "bright", "to": "dark" if c == "lock" else c, "v": v}}


_AGAIN = _pair(r"^(?:mai(?: ơi)?,? ?)?(?:mở|bật|phát|nghe|chạy|xem)(?: nhạc| phim)? (?:tiếp|lại)" + r"(?: (?:đi|nào|nhé|nha|ạ|nhạc|phim|cho \w+|giúp \w+))*[.!? ]*$")


def topic_of(raw):
    return next((k for k, p in _TRE if _hit(p, raw)), "")


def artist_of(raw):
    return next(((n, w) for n, w, p in _ART if _hit(p, raw)), None)


def name_of(topic):
    return _TOPIC[topic][1]


def clean(raw):
    """(phần còn lại sau khi bỏ lời nhờ vả, phần đó bỏ thêm chữ "bài / nhạc" đứng đầu = tên bài, ca sĩ)."""
    s = _raw(raw).strip(" .!?\"“”'")
    m = _hit(_MIN, s)
    if m:
        s = (s[:m.start()] + " " + s[m.end():]).strip()
    s = re.sub(r"[\"“”']", "", s)
    if re.search(r"[,.!?] ", s):  # "buồn quá, mở bài … cho tôi nghe": lấy mệnh đề có lời nhờ mở
        s = next((p for p in re.split(r"[,.!?] ", s) if _hit(_PLAY, p) and (_hit(_NOUN, p) or topic_of(p) or artist_of(p))), s)
    f = (lambda x: re.compile(strip(x.pattern))) if s.isascii() else (lambda x: x)
    lead, lead2, tail = f(_LEAD), f(_LEAD2), f(_TAIL)
    prev = None
    while prev != s:
        prev = s
        s = lead.sub("", tail.sub("", s)).strip()
    return re.sub(r"\s+", " ", s)[:80], re.sub(r"\s+", " ", lead2.sub("", s, count=1)).strip()[:80]


def _cased(question, low):
    """Lấy lại chữ hoa như khách gõ để Mai đọc tên bài cho đẹp."""
    src = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(question or "")))
    i = src.lower().find(low)
    out = src[i:i + len(low)] if low and i >= 0 and len(src.lower()) == len(src) else low
    return out[:1].upper() + out[1:]


def wants(question):
    """{"q": điều muốn nghe, "topic": mã dòng nhạc, "mins": hẹn giờ} khi khách nhờ mở nhạc, None khi không."""
    raw = _raw(question)
    m = _hit(_TALE, raw)  # "kể chuyện ma", "đọc truyện đêm khuya" là nhờ mở truyện, không phải nhờ Mai soạn hay kể việc khác
    seen = raw[:m.start()] + " " + raw[m.end():] if m else raw
    if not raw or len(raw) > 160 or _NOT.search(seen) or (raw.isascii() and _NOT_A.search(seen)):
        return None
    t, art, play = topic_of(raw), artist_of(raw), bool(_hit(_PLAY, raw))
    full, rest = clean(raw)
    only = t and any(re.fullmatch(r"(?:nhạc |bài )?(?:" + strip(_TOPIC[t][3]) + ")(?: (?:xua|hay|hay nhat|hay hay))*", strip(x)) for x in (full, rest, re.sub(r"^(?:(?:mở|bật|phát|mo|bat|phat) )+", "", raw)))
    if not play and not (only and len(raw.split()) <= 5):
        return None
    if not (t or art or _hit(_NOUN, raw)):
        return None
    tale = t in STORY or bool(re.search(r"\b(?:truyện|truyen)\b", raw))
    if only or tale and strip(rest) in ("", "khac", "doc", "ke"):
        rest, t = "", t or "dem-khuya"
    return {"q": _cased(question, rest) if rest else "", "topic": t, "art": art, "mins": minutes(raw), "tale": tale}


# ------------------------------------------------------------------ YouTube
_tok = {"v": "", "t": 0}


def _auth():
    """(tham số khoá, header) để gọi YouTube Data API; ("", None) khi chưa có quyền."""
    k = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if k:
        return "&key=" + urllib.parse.quote(k), {}
    if time.time() - _tok["t"] > 2700:
        import film_youtube
        _tok.update(v=film_youtube._token() or "", t=time.time())
    return "", {"Authorization": "Bearer " + _tok["v"]} if _tok["v"] else None


def _api(path, args):
    import film_youtube as Y
    key, h = _auth()
    if h is None:
        raise RuntimeError("chưa nối YouTube")
    code, _, body = Y._http(Y.API + path + "?" + urllib.parse.urlencode(args) + key, headers=h, timeout=12)
    if code == 401:
        _tok["t"] = 0
    if code != 200:
        raise RuntimeError("YouTube " + Y._err(code, body))
    return json.loads(body)


def _take(who):
    """Xin một lượt tìm trong hạn mức ngày (ngày của YouTube tính theo giờ Thái Bình Dương; lệch vài giờ không sao vì đã chừa 10 lượt)."""
    d = datetime.fromtimestamp(now() - 8 * 3600, timezone.utc).strftime("%Y-%m-%d")
    r = q("SELECT n FROM x24_music_quota WHERE day=? AND who=?", (d, who), one=True)
    if r and r["n"] >= DAILY[who]:
        return False
    ex("INSERT INTO x24_music_quota(day,who,n) VALUES(?,?,1) ON CONFLICT(day,who) DO UPDATE SET n=x24_music_quota.n+1", (d, who))
    return True


def _secs(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


def playable(v):
    """Video mở được ngay trong trang ở Việt Nam, không phải Shorts, trực tiếp, nội dung trẻ em hay tiêu đề không hợp."""
    s, st, cd = v.get("snippet") or {}, v.get("status") or {}, v.get("contentDetails") or {}
    rr, sec = cd.get("regionRestriction") or {}, _secs(cd.get("duration"))
    return (st.get("embeddable") and st.get("privacyStatus") == "public" and not st.get("madeForKids") and s.get("liveBroadcastContent", "none") == "none" and 90 <= sec <= 5 * 3600
            and "VN" not in (rr.get("blocked") or []) and ("allowed" not in rr or "VN" in rr["allowed"]) and not (cd.get("contentRating") or {}).get("ytRating")
            and not _BADT.search(s.get("title") or "") and not _BADT.search(s.get("channelTitle") or ""))


def search(text, who="ask", new=False):
    """Tìm nhạc trên YouTube, trả [{id, t, ch, s, at}]. Hết hạn mức → None."""
    if not _take(who):
        return None
    a = {"part": "id", "type": "video", "maxResults": 25, "q": text if _KARA.search(text) else text + " -karaoke", "regionCode": "VN", "relevanceLanguage": "vi", "safeSearch": "strict", "videoEmbeddable": "true", "videoSyndicated": "true"}
    if new:
        a.update(order="viewCount", publishedAfter=datetime.fromtimestamp(now() - 45 * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    ids = [x["id"]["videoId"] for x in _api("search", a).get("items") or [] if (x.get("id") or {}).get("videoId")]
    if not ids:
        return []
    by = {v["id"]: v for v in _api("videos", {"part": "snippet,contentDetails,status", "id": ",".join(ids), "maxResults": 50}).get("items") or []}
    return _sung([{"id": i, "t": html.unescape(by[i]["snippet"]["title"])[:140], "ch": html.unescape(by[i]["snippet"].get("channelTitle") or "")[:60], "s": _secs(by[i]["contentDetails"]["duration"]), "at": now(), "n": int(new)}
            for i in ids if i in by and playable(by[i])], text)


def _load(key):
    r = q("SELECT items, at FROM x24_music WHERE key=?", (key,), one=True)
    if not r:
        return [], 0
    try:
        return _sung([x for x in json.loads(r["items"] or "[]") if now() - x["at"] < KEEP], key), r["at"] or 0
    except (ValueError, KeyError, TypeError):
        return [], 0


def _save(key, text, items, topic=0):
    ex("INSERT INTO x24_music(key,query,items,topic,tried_at,at) VALUES(?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET query=excluded.query, items=excluded.items, tried_at=excluded.tried_at, at=excluded.at",
       (key, text[:200], json.dumps(items[:50], ensure_ascii=False), topic, now(), now()))


def refresh(n=2, who="cron"):
    """Tìm lại n dòng nhạc lâu chưa làm mới nhất (mỗi dòng nhiều nhất một lần trong 20 giờ). Xen kẽ: bài kinh điển ↔ bài mới đăng 45 ngày qua."""
    seen = {r["key"]: r["tried_at"] or 0 for r in q("SELECT key, tried_at FROM x24_music WHERE topic=1")}
    todo = sorted((seen.get(t[0], 0), i, t) for i, t in enumerate(TOPICS) if now() - seen.get(t[0], 0) > 20 * 3600)[:n]
    done, err = {}, ""
    for _, _, t in todo:
        old, _ = _load(t[0])
        classic = max((x["at"] for x in old if not x.get("n")), default=0)
        new = now() - classic < 6 * 86400
        try:
            got = search(re.sub(r" hay nhất$", "", t[2]) if new else t[2], who, new)
        except Exception as e:
            err = str(e)[:200]
            break
        if got is None:
            err = "hết lượt tìm hôm nay"
            break
        ids = {x["id"] for x in got}
        keep = [x for x in old if x["id"] not in ids and (new or x.get("n"))]
        _save(t[0], t[2], (keep[:32] + got[:12]) if new else (got + keep[:15]), 1)
        done[t[0]] = len(got)
    return done, err


def pick(key, n=5):
    """n bài của một dòng nhạc: mỗi lần một thứ tự khác, có lẫn bài mới."""
    items, _ = _load(key)
    if key in _FIRST:
        good = [x for x in items if _FIRST[key].search(x["t"] + " " + x["ch"])]
        items = good if len(good) >= n else good + [x for x in items if x not in good]
    classic, new = [x for x in items if not x.get("n")], [x for x in items if x.get("n")]
    out = random.sample(classic[:18], min(n - 1, len(classic[:18]))) + random.sample(new[:10], min(1, len(new)))
    return (out + [x for x in classic + new if x not in out])[:n]


def find(w):
    """(tên gọi, danh sách bài) cho điều khách muốn nghe."""
    t, art = _TOPIC.get(w["topic"]), w.get("art")
    if not w["q"] and t:
        got = pick(t[0])
        if not got:
            got = (search(t[2]) or [])
            if got:
                _save(t[0], t[2], got, 1)
        return t[1], got[:5]
    text = w["q"]
    low = strip(text)
    if art and strip(art[0].lower()) == low:
        text = art[0]
        full = f"{art[0]} {t[2] if t else art[1] + ' hay nhất'}"
    elif art:
        full = text + (" " + art[1] if art[1] and strip(art[1]) not in low else "")
    elif t and t[0] in STORY:
        full = text if "truyen" in low or "chuyen" in low else f"truyện {text}"
    elif w.get("tale"):
        full = f"đọc truyện {text}"
    elif t and strip(t[1]) not in low:
        full = f"{text} {t[1]}"
    else:
        full = text + ("" if t else " bài hát")
    key = "q:" + strip(full.lower())[:90]  # chữ hoa, chữ thường chung một lượt tìm
    items, at = _load(key)
    if not items or now() - at > FRESH:
        got = search(full)
        if got:
            items = got
            _save(key, full, items[:12])
    name = next((n for n, _, p in _ART if strip(n.lower()) == strip(text.lower())), "") or text
    return name, items[:5]


# ------------------------------------------------------------------ trả lời
_SAY = {"stop": "Dạ, Mai tắt rồi ạ.", "pause": "Dạ, Mai tạm dừng. Muốn nghe tiếp anh/chị bảo Mai: bật tiếp.", "play": "Dạ, mình nghe tiếp ạ.", "next": "Dạ, Mai đổi bài khác ạ.",
        "prev": "Dạ, Mai mở lại bài trước ạ.", "up": "Dạ, Mai vặn to hơn một chút ạ.", "down": "Dạ, Mai vặn nhỏ bớt ạ.",
        "full": "Dạ, Mai phóng toàn màn hình rồi ạ.", "small": "Dạ, Mai thu nhỏ lại rồi ạ."}
_CH = [{"emoji": "🎙️", "label": "Bolero xưa", "ask": "Mở nhạc bolero xưa"}, {"emoji": "🎭", "label": "Cải lương", "ask": "Mở cải lương xưa"},
       {"emoji": "🪕", "label": "Dân ca, quan họ", "ask": "Mở quan họ Bắc Ninh"}, {"emoji": "⭐", "label": "Nhạc cách mạng", "ask": "Mở nhạc cách mạng"},
       {"emoji": "🎧", "label": "Nhạc trẻ", "ask": "Mở nhạc trẻ"}, {"emoji": "🔥", "label": "Remix sôi động", "ask": "Mở nhạc remix"}]


_LOST = _pair(r"(?:nhạc|bài hát|bài|tiếng)(?: nhạc)? đâu|(?:(?:sao|mà|vẫn|tôi|bác|chưa|có) )*(?:không|chưa|chẳng)(?: (?:thấy|nghe|có|được|phát|chạy|mở|lên|ra))+(?: (?:nhạc|tiếng|bài|gì))+|nhạc (?:(?:vẫn|đang) )?(?:không|chưa) (?:chạy|phát|mở|lên|kêu)")


def lost(raw, playing, hist):
    """Khách hỏi nhạc đâu, hoặc bảo to nhỏ khi chưa có nhạc nào chạy: nói thật, không để AI đoán. None nếu không phải việc này."""
    if len(raw) > 60 or not (playing or any("Mai mở " in (h.get("a") or "") for h in (hist or [])[-3:])):
        return None
    if playing:
        return {"text": "Dạ, trình phát ở phía trên khung trò chuyện. Nếu nhạc chưa chạy, anh/chị chạm nút ▶ trong khung hình giúp Mai. Tiếng còn nhỏ thì bấm nút tăng âm lượng ở cạnh máy ạ.",
                "music": {"cmd": "play"}} if _hit(_LOST, raw) else None
    if _hit(_LOST, raw) or command(raw, True):
        return {"text": "Dạ, hiện chưa có nhạc nào đang chạy trên máy mình ạ. Anh/chị chạm một bài trong danh sách Mai vừa gửi để nghe. Nếu không thấy danh sách, anh/chị đóng trang rồi mở lại, sau đó bảo Mai mở nhạc giúp Mai nhé."}
    return None


_ZING = re.compile(r"(?:^|\s+)(?:(?:ở |trên |bằng |qua |từ |trong |với |sang |vào |tren |bang |tu |vao )?(?:(?:cái )?(?:app|ứng dụng|ung dung|phần mềm) )?)(?:zing|[zd]inh?(?= ?(?:mp|m p|em)))(?: ?(?:mp ?3|mp ba|m p 3|em ?p[iêe]+ ?(?:3|ba)))?(?![\wà-ỹ])")


def zing(question, raw):
    """"Mở bolero trên Zing MP3": nhờ app Zing MP3 trên máy tìm và phát. Zing không có cổng kết nối công khai nên Mai không tự lấy nhạc của Zing."""
    m = _ZING.search(raw)
    if not m or len(raw) > 120:
        return None
    rest = re.sub(r"\s+", " ", raw[:m.start()] + " " + raw[m.end():]).strip()
    rest = re.sub(r" lên$", "", rest)
    if not re.search(r"(?:^| )(?:mở|bật|phát|nghe|tìm|kiếm|mo|bat|phat|tim)(?: |$)", rest) or _NOT.search(rest) or len(rest.split()) > 1 and rest.isascii() and _NOT_A.search(rest):
        return None
    q = re.sub(r"^(?:(?:bài hát|bài|nhạc|bai|nhac) )+", "", clean(rest)[1])
    q = "" if strip(q) in ("", "nhac", "bai", "bai hat", "tim", "ca nhac", "mp3") else _cased(question, q)
    name = q if topic_of(q.lower()) or artist_of(q.lower()) or not q else f"bài {q}"
    return {"kind": "music", "intent": "nghe nhạc", "by": "mau", "music": {"zing": 1, "q": q, "items": []},
            "text": f"Dạ, Mai mở {name + ' trên ' if q else ''}Zing MP3 cho anh/chị ạ. Zing chưa hiện ra thì anh/chị chạm nút bên dưới. Nhạc phát bằng app Zing MP3 nên tắt màn hình vẫn nghe được."}


def _hour():
    return datetime.now(ICT).hour


def handle(question, playing=False, pf=None, lang="vi", hist=None, scr=0):
    """Câu trả lời khi khách nhờ mở nhạc / điều khiển nhạc, None khi không phải việc này."""
    if not enabled() or lang == "en":
        return None
    raw = _raw(question)
    c = light(raw, scr, hist)
    if c:
        return c
    if not playing and _hit(_AGAIN, raw) and any("tắt rồi ạ" in (h.get("a") or "") for h in (hist or [])[-3:]):  # vừa tắt, giờ muốn nghe tiếp: trình phát còn nhớ bài
        return {"kind": "music", "text": _SAY["play"], "music": {"cmd": "play"}, "by": "mau"}
    miss = lost(raw, playing, hist)
    if miss:
        return dict(miss, kind="music", by="mau")
    c = command(raw, playing)
    if c and not playing and c["cmd"] in ("play", "full"):  # không có gì đang mở thì không hứa suông
        return {"kind": "music", "text": "Dạ, hiện chưa có nhạc nào đang mở ạ. Anh/chị muốn nghe gì để Mai mở?", "choices": _CH, "by": "mau"}
    if c:
        t = _SAY.get(c["cmd"]) or (f"Dạ, Mai hẹn {c['v']} phút nữa thì nhạc tự nghỉ ạ." if c["cmd"] == "timer" else f"Dạ, Mai để âm lượng {c['v']} phần trăm ạ.")
        return {"kind": "music", "text": t, "music": c, "by": "mau"}
    z = zing(question, raw)
    if z:
        return z
    w = wants(question)
    if not w:
        return None
    if not w["q"] and not w["topic"]:
        liked = topic_of(" ; ".join(str(x) for x in (pf or {}).get("notes") or []).lower())
        if not liked:
            return {"kind": "music", "text": "Dạ, anh/chị thích nghe dòng nhạc nào để Mai mở ạ? Anh/chị cũng có thể nói tên bài hoặc tên ca sĩ.", "choices": _CH, "by": "mau"}
        w["topic"] = liked
    try:
        name, items = find(w)
    except Exception as e:
        print(f"  (mai music: {type(e).__name__}: {str(e)[:200]})")
        name, items = w["q"] or _TOPIC[w["topic"]][1], pick(w["topic"]) if w["topic"] else []
        if items and w["q"]:
            name = _TOPIC[w["topic"]][1]
    if w["tale"]:
        name = name if name.lower().startswith(("truyện", "chuyện", "truyen", "chuyen")) else f"truyện {name}"
    name = f"bài {name}" if not w["tale"] and w["q"] and not (w["art"] or topic_of(name.lower())) else name
    url = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": w["q"] or _TOPIC[w["topic"]][2]})
    if not items:
        return {"kind": "music", "text": f"Dạ, Mai chưa mở được {name} ngay trong này. Anh/chị bấm nút bên dưới để nghe trên YouTube, hoặc chọn dòng nhạc khác nhé.",
                "music": {"url": url, "items": []}, "choices": _CH, "by": "mau"}
    h = _hour()
    late = h >= 22 or h < 5
    mins = w["mins"] or (45 if w["tale"] else 20 if late else 30)  # một tập truyện dài hơn vài bài hát
    what = "truyện" if w["tale"] else "nhạc"
    text = f"Dạ, Mai mở {name} cho anh/chị nghe đây ạ. " + (f"Khuya rồi nên Mai để tiếng nhỏ, {mins} phút nữa {what} tự nghỉ." if late else f"Nghe {mins} phút thì {what} tự nghỉ cho tai được thư thả.")
    return {"kind": "music", "text": text, "intent": "nghe nhạc", "by": "mau",
            "music": {"name": name, "zq": "" if w["tale"] else w["q"] or name, "url": url, "mins": mins, "vol": 50 if not late else 40 if w["tale"] else 30, "items": [{k: x[k] for k in ("id", "t", "ch", "s")} for x in items]}}


def ctx(elder=False):
    """Mai AI biết mình mở được nhạc."""
    if not enabled():
        return ""
    return ("\nMỞ NHẠC: Mai mở được nhạc từ YouTube ngay trong ô chat (bolero, cải lương, vọng cổ, quan họ, chèo, nhạc cách mạng, nhạc trẻ, remix, lofi, rap Việt, tên bài, tên ca sĩ), đọc truyện đêm khuya, truyện ma Đình Soạn, hẹn giờ tự tắt, to nhỏ, dừng, bật tiếp, phóng toàn màn hình, giảm độ sáng màn hình (trong app Android). Muốn nghe khi tắt màn hình thì mời khách nói: Mở <tên bài> trên Zing MP3. Khi đó Mai mở app Zing MP3 trên máy để app đó phát; Mai không tự phát nhạc của Zing trong Xanh24. Bạn KHÔNG tự nói là đã mở, nhạc đang phát hay đã chỉnh tiếng, vì bạn không nhìn thấy trình phát; muốn mời nghe thì thêm một nút vào "
            '"choices" có "ask" đúng mẫu "Mở bài <tên bài>" hoặc "Mở cải lương xưa", "Mở truyện đêm khuya", chọn dòng nhạc hợp tuổi người nghe. Không chép lời bài hát.'
            + (" Khi trò chuyện về bài hát, gánh hát ngày xưa, hỏi một câu gợi kỷ niệm rồi mới mời nghe." if elder else ""))


@music_bp.route("/api/public/music/cron", methods=["GET", "POST"])
def cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(error="Không có quyền"), 401
    if not enabled():
        return jsonify(ok=True, note="đang tắt")
    done, err = refresh()
    import mai_films
    if mai_films.enabled():
        try:
            done["phim"] = mai_films.refresh()
        except Exception as e:
            print(f"  (mai phim: {type(e).__name__}: {str(e)[:200]})")
    ex("DELETE FROM x24_music WHERE at<?", (now() - KEEP,))
    ex("DELETE FROM x24_music_quota WHERE day<?", (datetime.fromtimestamp(now() - 5 * 86400, timezone.utc).strftime("%Y-%m-%d"),))
    return jsonify(ok=not err, done=done, error=err)
