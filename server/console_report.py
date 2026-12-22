"""Báo cáo PDF của Trung tâm điều hành toà nhà (dữ liệu từ console.report). Font Be Vietnam Pro nhúng sẵn nên đủ dấu tiếng Việt."""
import io
import os
from datetime import datetime
from xml.sax.saxutils import escape

FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
NAVY, GREEN, MUTED, LINE, SOFT = "#0B1F4B", "#15924A", "#5B6780", "#DDE3EC", "#F3F6FA"


def build(r, b, actor):
    from reportlab.graphics.shapes import Drawing, Line, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from console import VN, hm
    if "BVP" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("BVP", os.path.join(FONTS, "BeVietnamPro-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("BVP-B", os.path.join(FONTS, "BeVietnamPro-Bold.ttf")))
    C = colors.HexColor
    W = A4[0] - 32 * mm
    st = lambda size, color=NAVY, bold=False, lead=1.35, **k: ParagraphStyle("s", fontName="BVP-B" if bold else "BVP", fontSize=size, leading=size * lead, textColor=C(color), **k)
    P = lambda s, *a, **k: Paragraph(escape(str(s)), st(*a, **k))
    name = b.get("display_name") or b.get("name") or ""
    day = lambda t: datetime.fromtimestamp(t, VN).strftime("%d/%m/%Y")
    span = day(r["from"]) if r["from"] == r["to"] else f"{day(r['from'])} – {day(r['to'])}"
    num = lambda n: f"{n:,}".replace(",", ".")

    def h2(s):
        return P(s, 12, bold=True, spaceBefore=12, spaceAfter=6)

    def grid(rows, widths, head=True):
        t = Table(rows, colWidths=widths, repeatRows=1 if head else 0)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), .5, C(LINE)), ("LEFTPADDING", (0, 0), (-1, -1), 5),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
                              + ([("BACKGROUND", (0, 0), (-1, 0), C(SOFT))] if head else [])))
        return t

    def bars(labels, vals, height=110):
        """Cột một màu, nhãn số trên cột cao nhất; vạch nền nhạt."""
        d = Drawing(W, height)
        top, base = max(vals) or 1, 16
        step, plot = W / len(vals), height - base - 14
        for k in (0, .5, 1):
            d.add(Line(0, base + plot * k, W, base + plot * k, strokeColor=C(LINE), strokeWidth=.5))
        skip = max(1, -(-len(vals) // 16))
        for i, v in enumerate(vals):
            bw = min(16, step * .6)
            if v:
                d.add(Rect(i * step + (step - bw) / 2, base, bw, plot * v / top, fillColor=C(GREEN), strokeWidth=0, strokeColor=None, rx=1.5, ry=1.5))
            if v == top and max(vals):
                d.add(String((i + .5) * step, base + plot + 3, num(v), fontName="BVP-B", fontSize=8, fillColor=C(NAVY), textAnchor="middle"))
            if i % skip == 0:
                d.add(String((i + .5) * step, 4, labels[i], fontName="BVP", fontSize=7, fillColor=C(MUTED), textAnchor="middle"))
        return d

    el = [P("Báo cáo vận hành toà nhà", 20, bold=True), P(f"{name} · {b.get('address') or ''}", 10, MUTED), P(f"Kỳ báo cáo: {span}", 10, MUTED), Spacer(1, 10)]
    ok = sum(1 for k in r["kiosks"] if k["status"] in ("online", "off"))
    tiles = [(num(r["visits"]), "Lượt khách"), (num(r["people"]), "Tổng số người"), (num(r["deliveries"]), "Lượt giao hàng"), (f"{ok}/{len(r['kiosks'])}", "Trạm có kết nối")]
    t = Table([[P(v, 20, bold=True) for v, _ in tiles], [P(l, 9, MUTED) for _, l in tiles]], colWidths=[W / 4] * 4)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C(SOFT)), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, 0), 8),
                           ("BOTTOMPADDING", (0, 1), (-1, 1), 10), ("ROUNDEDCORNERS", [8, 8, 8, 8])]))
    el.append(t)
    facts = [("Thời gian ở lại trung bình", f"{r['avg_stay_min']} phút" if r["avg_stay_min"] is not None else "Chưa đủ dữ liệu"),
             ("Lượt chưa quét ra, hệ thống tự đóng", num(r["auto_closed"])), ("Lượt quét bị từ chối", num(r["scan_fail"])),
             ("Đơn giao hàng chưa có người nhận", num(r["deliveries_open"]))]
    if r.get("plays") is not None:
        facts.append(("Lượt phát quảng cáo trên các trạm", num(r["plays"])))
    if r.get("revenue_month") is not None:
        facts.append(("Doanh số quảng cáo tháng này, phần của màn trong toà nhà", num(r["revenue_month"]) + " đ"))
    el += [Spacer(1, 8), grid([[P(k, 9, MUTED), P(v, 9, bold=True)] for k, v in facts], [W * .7, W * .3], head=False)]
    if r["tips"]:
        el += [h2("Khuyến nghị")] + [P("•  " + x, 10, spaceAfter=3) for x in r["tips"]]
    if r["visits"]:
        a, z = min(6, min(i for i, v in enumerate(r["hours"]) if v)), max(18, max(i for i, v in enumerate(r["hours"]) if v))
        el.append(KeepTogether([h2("Khách theo giờ trong ngày"), bars([f"{i}h" for i in range(a, z + 1)], r["hours"][a:z + 1])]))
        if len(r["days"]) > 1:
            el.append(KeepTogether([h2("Khách theo ngày"), bars(list(r["days"]), list(r["days"].values()))]))
        el.append(KeepTogether([h2("Doanh nghiệp có nhiều khách nhất"),
                                grid([[P("Doanh nghiệp", 8.5, bold=True), P("Lượt khách", 8.5, bold=True)]] + [[P(k, 9), P(v, 9)] for k, v in r["top"]], [W * .78, W * .22])]))
    st_txt = {"online": "Đang hoạt động", "offline": "Mất kết nối", "off": "Đang tắt theo lịch", "new": "Chưa ghép nối"}
    el.append(KeepTogether([h2("Trạm kiosk"), grid([[P(x, 8.5, bold=True) for x in ("Trạm", "Vị trí", "Tình trạng lúc xuất báo cáo")]]
                                                   + [[P(f"{k['name']} ({k['code']})", 9), P(k["place"], 9), P(st_txt[k["status"]], 9)] for k in r["kiosks"]], [W * .42, W * .28, W * .3])]))
    if r["list"]:
        head = [P(x, 8, bold=True) for x in ("Mã", "Khách", "Doanh nghiệp", "Tầng", "Vào", "Ra", "Trạng thái")]
        rows = [[P(v["code"], 8), P(v["name"], 8), P(v["unit"], 8), P(v["floor"], 8), P(hm(v["in_at"]) or "–", 8), P(hm(v["out_at"]) or "–", 8),
                 P("Chưa checkout, tự đóng" if v["auto_closed"] else v["status_text"], 8)] for v in r["list"]]
        el += [h2("Lịch sử khách ra vào"), grid([head] + rows, [W * x for x in (.1, .19, .25, .08, .12, .12, .14)])]
        if r["visits"] > len(rows):
            el.append(P(f"Hiển thị {len(rows)} lượt gần nhất trong tổng số {num(r['visits'])} lượt.", 8.5, MUTED, spaceBefore=6))

    def page(c, doc):
        c.saveState()
        c.setFont("BVP-B", 9); c.setFillColor(C(GREEN)); c.drawString(16 * mm, A4[1] - 11 * mm, "Xanh24 Go!")
        c.setFont("BVP", 8); c.setFillColor(C(MUTED)); c.drawRightString(A4[0] - 16 * mm, A4[1] - 11 * mm, "Trung tâm điều hành toà nhà")
        c.drawString(16 * mm, 9 * mm, f"Xuất lúc {datetime.now(VN):%H:%M %d/%m/%Y} bởi {actor}. Số điện thoại khách không in trong báo cáo.")
        c.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Trang {doc.page}")
        c.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=18 * mm, bottomMargin=16 * mm,
                      title=f"Báo cáo vận hành {name} {span}", author="Xanh24 Go!").build(el, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()
