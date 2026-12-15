"""Bài viết + ảnh cho địa danh du lịch / di tích Hà Nội theo 126 phường, xã (Giang 13/12/2026).

Dữ liệu biên soạn sẵn ở server/hn_places/*.json (mỗi đợt một tệp). Khi máy chủ khởi động, sync() so mã băm của bộ dữ liệu
với lần nạp trước (settings hn_places_ver); khác thì nạp vào bảng pois:
- địa điểm đã có (khớp tên trong "match" hoặc đã nạp trước đó, khoá extra.hn) → cập nhật bài viết, giờ, giá, toạ độ…,
  GIỮ ảnh đã có;
- chưa có → thêm mới (mã X24-<id>), trạng thái published;
- phường / xã chưa có trong bảng wards (74 xã chưa số hoá ranh giới) → thêm dòng không có ranh giới để lọc theo khu vực.

Ảnh: fill_images() chạy dần (cron sự kiện mỗi 30 phút gọi thêm, hoặc /api/public/hn-places/cron?key=...) — tìm ảnh có giấy
phép tự do trên Wikimedia Commons / Openverse (mai_cards.search_images), cho AI xem ảnh để chọn đúng địa danh (không có AI thì
chỉ nhận ảnh có tên tệp chứa đủ từ khoá), tải về kho ảnh của mình và ghi tác giả + giấy phép (hiện dưới ảnh).

Mai: seed_mai() nạp một lần các cặp hỏi–đáp tách từ tài liệu "Huấn Luyện AI Xanh24.pdf" (server/hn_places/mai_qa.json)
vào Dữ liệu chung (building "_chung"), có dòng tài liệu trong "Tài liệu đào tạo" để xoá / đổi phạm vi như tài liệu tải lên.
"""
import glob
import hashlib
import json
import os
import re
import time
import unicodedata

from flask import Blueprint, jsonify

from db import ex, get_setting, now, q, set_setting

hnp = Blueprint("hn_places", __name__)
DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hn_places")
VER_KEY = "hn_places_ver"
IMG_FAIL_KEY = "hn_places_img_fail"
MAI_DOC = "Huấn Luyện AI Xanh24.pdf"
MAI_KEY = "hn_mai_seed_v1"
CATS = ("di-tich", "du-lich", "cong-vien")


def _fold(s):
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def slug(s):
    return _fold(s).replace(" ", "-")


def ward_slug(unit):
    """"Phường Ba Đình" → ba-dinh; "Xã Bát Tràng" → xa-bat-trang (cùng quy ước với bảng wards đang chạy)."""
    import hn_wards
    u = hn_wards.canon(unit) or unit
    kind, _, name = u.partition(" ")
    if kind == "Xã":
        return "xa-" + slug(name)
    return slug(name)


def load():
    """Toàn bộ địa danh trong các tệp đợt (thứ tự tên tệp), bỏ mục thiếu trường bắt buộc."""
    out, seen = [], set()
    for path in sorted(glob.glob(os.path.join(DIR, "dot-*.json"))):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for p in data.get("places") or []:
            if not (p.get("id") and p.get("name") and p.get("cat") in CATS and p.get("unit") and p.get("body")):
                print(f"  (hn_places: bỏ mục thiếu dữ liệu trong {os.path.basename(path)}: {p.get('id')})")
                continue
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            p["_file"] = os.path.basename(path)
            out.append(p)
    return out


def _hash(places):
    raw = json.dumps([{k: v for k, v in p.items() if k != "_file"} for p in places], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def description(p):
    """Bài viết đầy đủ (lưu ở pois.description, Mai cũng đọc từ đây): tóm tắt, thân bài có tiêu đề ##, thông tin tham quan."""
    parts = [p.get("summary") or "", p["body"].strip()]
    info = []
    if p.get("hours"):
        info.append(f"Giờ mở cửa: {p['hours']}")
    if p.get("closed"):
        info.append(f"Ngày nghỉ: {p['closed']}")
    if p.get("price"):
        info.append(f"Giá vé: {p['price']}")
    if info:
        parts.append("## Thông tin tham quan\n" + "\n".join(info))
    if p.get("tips"):
        parts.append("## Lưu ý khi đến\n" + "\n".join(f"- {t}" for t in p["tips"]))
    return "\n\n".join(x for x in parts if x)[:20000]


def _extra(p, old=None):
    ex_ = dict(old or {})
    ex_.update({"hn": p["id"], "summary": p.get("summary") or "", "price": p.get("price") or "", "closed": p.get("closed") or "",
                "tips": p.get("tips") or [], "sources": [{"title": s[0], "url": s[1]} for s in p.get("sources") or [] if len(s) == 2],
                "old_unit": p.get("old") or "", "unit": p["unit"], "updated": p.get("updated") or "12/2026",
                "img_q": p.get("img") or []})
    return ex_


def _jl(s, default):
    try:
        v = json.loads(s) if isinstance(s, str) else s
        return v if v is not None else default
    except Exception:
        return default


def _ensure_wards(places, log):
    import hn_wards
    have = {r["slug"] for r in q("SELECT slug FROM wards")}
    added = 0
    for unit in sorted({p["unit"] for p in places}):
        u = hn_wards.canon(unit)
        if not u:
            log(f"  (hn_places: '{unit}' không có trong 126 đơn vị)")
            continue
        s = ward_slug(u)
        if s in have:
            continue
        kind, _, name = u.partition(" ")
        ex("INSERT INTO wards(slug,name,short,type,info,published,updated_at,updated_by) VALUES(?,?,?,?,?,1,?,?)",
           (s, u, name, "xa" if kind == "Xã" else "phuong", json.dumps({"note": "Chưa số hoá ranh giới"}, ensure_ascii=False), now(), "hn_places"))
        have.add(s)
        added += 1
    return added


def sync(log=print, force=False):
    """Nạp bộ dữ liệu vào pois khi có thay đổi. An toàn khi chạy lặp lại. Trả số địa điểm thêm / cập nhật."""
    places = load()
    if not places:
        return {"added": 0, "updated": 0}
    ver = _hash(places)
    if not force and get_setting(VER_KEY, "") == ver:
        return {"added": 0, "updated": 0, "same": True}
    t = now()
    wards_added = _ensure_wards(places, log)
    rows = q("SELECT id, name, category, extra, images, status FROM pois")
    by_hn, by_name = {}, {}
    for r in rows:
        e = _jl(r["extra"], {}) or {}
        if isinstance(e, dict) and e.get("hn"):
            by_hn[e["hn"]] = r
        if r["category"] in CATS:
            by_name.setdefault(_fold(r["name"]), r)
    added = updated = 0
    for p in places:
        r = by_hn.get(p["id"])
        if not r:
            for m in [p["name"]] + (p.get("match") or []):
                r = by_name.get(_fold(m))
                if r:
                    break
        fields = {"name": p["name"], "name_en": p.get("name_en") or "", "category": p["cat"], "ward_slug": ward_slug(p["unit"]),
                  "address": p.get("address") or "", "phone": p.get("phone") or "", "website": p.get("website") or "",
                  "hours": p.get("hours") or "", "description": description(p), "lat": p["lat"], "lng": p["lng"],
                  "tags": ", ".join(p.get("tags") or []), "featured": 1 if p.get("featured") else 0}
        if r:
            for k in ("phone", "website"):  # giữ số điện thoại / web do tool làm giàu dữ liệu đã bổ sung
                if not fields[k]:
                    fields.pop(k)
            fields["extra"] = json.dumps(_extra(p, _jl(r["extra"], {}) if isinstance(_jl(r["extra"], {}), dict) else {}), ensure_ascii=False)
            sets = ",".join(f"{k}=?" for k in fields)
            ex(f"UPDATE pois SET {sets},status='published',updated_at=?,published_at=?,published_by=?,version=version+1 WHERE id=?",
               (*fields.values(), t, t, "hn_places", r["id"]))
            updated += 1
        else:
            fields["extra"] = json.dumps(_extra(p), ensure_ascii=False)
            fields["images"] = "[]"
            cols = list(fields)
            pid = ex(f"INSERT INTO pois({','.join(cols)},status,created_at,updated_at,published_at,published_by) "
                     f"VALUES({','.join('?' * len(cols))},'published',?,?,?,?)", (*fields.values(), t, t, t, "hn_places"))
            if pid is None:
                pid = q("SELECT id FROM pois WHERE published_by='hn_places' ORDER BY id DESC LIMIT 1", one=True)["id"]
            ex("UPDATE pois SET code=? WHERE id=?", (f"X24-{pid:05d}", pid))
            added += 1
    set_setting(VER_KEY, ver)
    log(f"  (hn_places: {len(places)} địa danh — thêm {added}, cập nhật {updated}, thêm {wards_added} phường/xã)")
    return {"added": added, "updated": updated, "wards": wards_added}


# ------------------------------------------------------------------ ảnh có giấy phép
FIT_RULES = ("Bạn chọn ảnh minh hoạ cho bài giới thiệu một địa danh ở Hà Nội: {subject}\n"
             "Ảnh đạt: ảnh chụp thật, nhìn rõ chính công trình / cảnh quan của ĐÚNG địa danh này (cổng, mặt tiền, toàn cảnh, "
             "chi tiết kiến trúc đặc trưng, không gian trưng bày), sáng, rõ nét. "
             "Loại: ảnh của địa danh khác (dù cùng loại đền chùa), bản đồ, sơ đồ, logo, ảnh có chữ lớn, áp phích, tranh vẽ, "
             "chân dung cận mặt người, ảnh mờ tối, ảnh chỉ thấy đám đông. "
             'Chỉ trả lời JSON, không giải thích: {{"ok":[chỉ số ảnh đạt, ảnh đẹp và đúng nhất đứng đầu]}}. Không có ảnh nào đạt thì {{"ok":[]}}.')


def _subject(p):
    return f"\"{p['name']}\" ({p.get('name_en') or ''}), {p.get('address') or p['unit']}. {p.get('summary') or ''}"[:400]


def _missing(limit):
    out = []
    by = {p["id"]: p for p in load()}
    fails = get_setting(IMG_FAIL_KEY, {}) or {}
    for r in q("SELECT id, name, images, extra FROM pois WHERE status='published' ORDER BY featured DESC, id"):
        e = _jl(r["extra"], {}) or {}
        if not isinstance(e, dict) or e.get("hn") not in by:
            continue
        if _jl(r["images"], []):
            continue
        if (fails.get(e["hn"]) or 0) >= 3:
            continue
        out.append((r["id"], by[e["hn"]]))
        if len(out) >= limit:
            break
    return out


def _queries(p):
    qs = list(p.get("img") or []) + [p.get("name_en") or "", p["name"]]
    return [x for x in dict.fromkeys(x.strip() for x in qs if x and x.strip())][:4]


def find_image(p):
    """Ảnh hợp nhất cho một địa danh: (thông tin ảnh, đã lưu) hoặc (None, lý do)."""
    import mai_cards
    seen, last = 0, None
    for qy in _queries(p):
        try:
            found = mai_cards.search_images(qy, limit=8)
        except Exception as e:
            last = e
            continue
        seen += len(found)
        if not found:
            continue
        fit = mai_cards.ai_fit(_subject(p), found, rules=FIT_RULES.format(subject=_subject(p)))
        if fit is None:  # không có AI → chỉ nhận ảnh có tên tệp chứa đủ từ khoá
            fit = mai_cards._kw_fit(qy, found)
        for i in fit[:3]:
            f = found[i]
            try:
                saved = mai_cards._save_img(mai_cards._fetch_image(f["url"]))
            except Exception as e:
                last = e
                continue
            return {"url": saved["url"], "thumb": saved.get("thumb") or saved["url"], "w": saved.get("w"), "h": saved.get("h"),
                    "credit": {k: f.get(k) or "" for k in ("author", "license", "license_url", "page", "source")}}, None
    return None, (f"đã xem {seen} ảnh, chưa ảnh nào đúng địa danh" if seen else
                  f"không tìm được ảnh ({type(last).__name__})" if last else "không có ảnh có giấy phép")


def fill_images(budget=40, limit=6):
    """Gắn ảnh cho các địa danh chưa có ảnh, dừng khi hết thời gian. Trả {done, errors, left}."""
    t0 = time.time()
    done, errs = 0, []
    fails = get_setting(IMG_FAIL_KEY, {}) or {}
    todo = _missing(limit)
    for pid, p in todo:
        if time.time() - t0 > budget:
            break
        img, why = find_image(p)
        if img:
            ex("UPDATE pois SET images=?, updated_at=?, published_at=? WHERE id=?", (json.dumps([img], ensure_ascii=False), now(), now(), pid))
            done += 1
        else:
            fails[p["id"]] = (fails.get(p["id"]) or 0) + 1
            errs.append(f"{p['name']}: {why}")
    if errs:
        set_setting(IMG_FAIL_KEY, fails)
    left = len(_missing(500))
    print(f"  (hn_places: gắn ảnh {done}/{len(todo)}, còn {left} địa danh chưa có ảnh; lỗi: {errs[:4]})")
    return {"done": done, "errors": errs, "left": left}


@hnp.route("/api/public/hn-places/cron", methods=["GET", "POST"])
def cron():
    from cron_auth import cron_ok
    if not cron_ok():
        return jsonify(error="Không có quyền"), 401
    from flask import request
    if request.args.get("retry") == "1":
        set_setting(IMG_FAIL_KEY, {})
    s = sync(log=print)
    return jsonify(ok=True, sync=s, images=fill_images(budget=float(request.args.get("budget") or 45)))


# ------------------------------------------------------------------ dữ liệu cho Mai
def seed_mai(log=print):
    """Nạp một lần các cặp hỏi–đáp tách từ tài liệu đào tạo vào Dữ liệu chung của Mai (cần XANH24_MAI=1)."""
    import sb_mai
    if not sb_mai.enabled() or get_setting(MAI_KEY):
        return 0
    path = os.path.join(DIR, "mai_qa.json")
    if not os.path.exists(path):
        return 0
    if q("SELECT 1 FROM sb_mai_docs WHERE name=? AND status<>'error'", (MAI_DOC,), one=True):
        set_setting(MAI_KEY, True)  # đã có người tải tài liệu này lên trong quản trị → không nạp trùng
        log(f"  (hn_places: '{MAI_DOC}' đã có trong Tài liệu đào tạo, bỏ qua)")
        return 0
    with open(path, encoding="utf-8") as f:
        items = json.load(f).get("items") or []
    t, u, slug_ = now(), "Xanh24", sb_mai.GENERAL
    did = ex("INSERT INTO sb_mai_docs(building,name,size,items,status,error,created_at,created_by) VALUES(?,?,?,?,?,?,?,?)",
             (slug_, MAI_DOC, os.path.getsize(path), len(items), "approved", "", t, u))
    if did is None:
        did = q("SELECT id FROM sb_mai_docs WHERE name=? ORDER BY id DESC LIMIT 1", (MAI_DOC,), one=True)["id"]
    n = 0
    for it in items:
        qq, aa = str(it.get("q") or "").strip(), str(it.get("a") or "").strip()
        if not qq or not aa:
            continue
        variants = [str(v) for v in it.get("v") or []][:6]
        kws = [str(k) for k in it.get("k") or []][:8]
        topic = str(it.get("t") or "")[:60]
        aid = sb_mai.save_answer(slug_, [qq] + variants, kws, aa, "", topic, f"tài liệu: {MAI_DOC}", u)
        meta = {"answer": aa, "variants": variants, "keywords": kws, "topic": topic, "sources": [], "confidence": "high",
                "note": f"Từ tài liệu: {MAI_DOC}", "at": t}
        ex("INSERT INTO sb_mai_questions(building,kind,question,qnorm,lang,hits,status,draft,draft_meta,doc_id,answer_id,created_at,last_at,updated_at,updated_by) "
           "VALUES(?,?,?,?,?,1,?,?,?,?,?,?,?,?,?)", (slug_, "doc", qq, sb_mai.norm(qq), "vi", "approved", aa,
                                                    json.dumps(meta, ensure_ascii=False), did, aid, t, t, t, u))
        n += 1
    set_setting(MAI_KEY, True)
    log(f"  (hn_places: nạp {n} cặp hỏi–đáp từ '{MAI_DOC}' vào Dữ liệu chung của Mai)")
    return n


def init(log=print):
    try:
        sync(log=log)
    except Exception as e:
        log(f"  (hn_places: nạp địa danh lỗi {type(e).__name__}: {e})")
    try:
        seed_mai(log=log)
    except Exception as e:
        log(f"  (hn_places: nạp dữ liệu Mai lỗi {type(e).__name__}: {e})")
