"""Ưu đãi của đối tác theo địa danh khách hỏi (vd tour Sa Pa) để Mai gợi ý thêm sau câu trả lời thời tiết.

Nguồn: quảng cáo đã duyệt và đang trong thời gian chạy (bảng ads, gồm cả chiến dịch Xanh24 Go! của đối tác) có tiêu đề,
nội dung thẻ chiến dịch hoặc địa điểm liên kết nhắc tới địa danh. Nội dung du lịch (tour, homestay, khách sạn...) xếp trước.
Không có ưu đãi nào khớp thì trả danh sách rỗng: Mai không bịa ra tour.
"""
import re
import time

from db import now, q

TRAVEL_RE = re.compile(r" (tour|du lich|lu hanh|travel|trek|trekking|homestay|resort|khach san|hotel|nghi duong|combo|"
                       r"ve may bay|xe khach|limousine|cap treo|san may|leo nui|phuot) ")
MAX = 3
_cache = {}


def _norm(s):
    import sb_mai
    return " " + sb_mai.norm(s) + " "


def aliases(place):
    """Các cách viết của địa danh (đã chuẩn hoá, có dấu cách hai đầu). "Sa Pa" → {" sa pa ", " sapa "}."""
    name = str(place or "").split(",")[0]
    n = _norm(name)
    if len(n.strip()) < 3:
        return set()
    out = {n}
    try:
        import x24_weather
        for keys, label, _, _ in x24_weather.CITIES:
            if _norm(label) == n or any(f" {k} " in n for k in keys):
                out |= {f" {k} " for k in keys} | {_norm(label)}
    except Exception:
        pass
    out |= {" " + a.strip().replace(" ", "") + " " for a in list(out) if len(a.strip().replace(" ", "")) >= 4}
    return {a for a in out if len(a.strip()) >= 3}


def _hit(text, al):
    n = _norm(text)
    return any(a in n for a in al)


def for_place(place, lang="vi", limit=MAX):
    """[{id, ad, title, sub, img, url, poi, travel}] ưu đãi đang chạy nhắc tới địa danh. Lỗi CSDL → []."""
    al = aliases(place)
    if not al:
        return []
    key = (tuple(sorted(al)), lang)
    c = _cache.get(key)
    if c and time.time() - c[0] < 120:
        return c[1]
    t = now()
    out, seen = [], set()
    try:
        import web_ads
        rows = q("SELECT * FROM ads WHERE status='published' ORDER BY priority DESC, id")
        for r in rows:
            if (r["start_at"] and r["start_at"] > t) or (r["end_at"] and r["end_at"] < t):
                continue
            url = str(r["media_url"] or "").strip()
            m = web_ads.GO_PLAY_RE.search(url) if r["media_type"] == "url" else None
            card, cid = None, None
            if m:
                cid = int(m.group(1))
                if cid in seen:
                    continue
                if web_ads.go_card_sink:
                    try:
                        card = web_ads.go_card_sink(cid)
                    except Exception as e:
                        print(f"  (mai offers: thẻ chiến dịch {cid} lỗi: {type(e).__name__})")
                if not card:
                    continue  # chiến dịch không còn phát
            poi = None
            if r["link_poi"]:
                poi = q("SELECT * FROM pois WHERE id=? AND status='published'", (int(r["link_poi"]),), one=True)
            parts = [r["title"] or ""]
            if card:
                parts += [card.get("title") or "", card.get("sub") or "", card.get("brand") or ""]
            if poi:
                parts += [poi["name"] or "", poi["category"] or "", poi["address"] or "", poi["description"] or "", poi["tags"] or ""]
            text = " ".join(parts)
            if not _hit(text, al):
                continue
            img = ""
            if card and card.get("img"):
                img = card["img"]
            elif r["media_type"] == "image" and url:
                img = url
            elif poi:
                import mai_general
                img = mai_general._first_img(poi)
            if not re.match(r"^(https://|/(?!/))", img or ""):
                img = ""
            if cid:
                seen.add(cid)
                link = f"/go/play/{cid}?dev={web_ads.WEB_CODE}&player=native"
            elif poi:
                link = f"/?poi={poi['id']}&src=go"
            else:
                continue  # quảng cáo không có trang để mở: không gợi ý được
            title = (card or {}).get("title") or (poi["name"] if poi else "") or r["title"] or ""
            sub = (card or {}).get("sub") or (r["title"] if poi and r["title"] != title else "") or (poi["category"] if poi else "") or ""
            out.append({"id": f"O{r['id']}", "ad": r["id"], "title": title[:90], "sub": sub[:120], "img": img, "url": link,
                        "poi": poi["id"] if poi else None, "brand": (card or {}).get("brand") or "",
                        "travel": bool(TRAVEL_RE.search(_norm(text)))})
    except Exception as e:
        print(f"  (mai offers: {type(e).__name__}: {e})")
        return []
    out.sort(key=lambda x: not x["travel"])  # sort ổn định: giữ thứ tự ưu tiên của quảng cáo trong từng nhóm
    out = out[:limit]
    if len(_cache) > 300:
        _cache.clear()
    _cache[key] = (time.time(), out)
    return out


def links(offers):
    """Thẻ có ảnh cho trang Khách (web/guest): kind "offer"."""
    return [{"kind": "offer", "label": o["title"][:46], "url": o["url"], "title": o["title"], "img": o["img"],
             "sub": o["sub"], "where": o.get("brand") or ""} for o in offers]


def say(place, offers, lang="vi"):
    """Câu mời xem ưu đãi (đặt sau phần thời tiết)."""
    name = str(place or "").split(",")[0].strip()
    if not offers:
        return ""
    travel = any(o["travel"] for o in offers)
    if lang == "en":
        return f"Xanh24 Go! partners have {'tours and deals' if travel else 'offers'} for {name}, take a look below."
    return f"Đối tác của Xanh24 Go! đang có {'tour và ưu đãi' if travel else 'ưu đãi'} cho {name}, anh/chị xem thử bên dưới nhé."
