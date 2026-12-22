"""Xanh24 Go! — route chiến dịch cho khách (tạo/ xem lịch phát), ảnh tải lên, trình phát cho kiosk, duyệt nội dung cho admin.

Được `modules/partner.py` gọi khi đã có DATABASE_URL_PARTNER. `h` là các hàm dùng chung của cổng đối tác (tx, rows, err, body, event...).

Luồng:  tạo chiến dịch (đơn chờ thanh toán, mã QR riêng từng đơn) → tiền về (webhook ngân hàng hoặc admin xác nhận) →
        lời chúc mẫu: tự duyệt;  tự viết / ảnh của khách: chờ duyệt ≤ 4 giờ làm việc →
        duyệt xong: sinh lịch phát theo từng màn hình (partner.campaign_slots) và đẩy quảng cáo sang CSDL chính (bảng ads, kiosk tự lấy).
Khách xem được: trạng thái, lịch phát, còn bao lâu nữa, ở màn hình nào (tên + địa chỉ).
"""
import base64
import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from flask import Response, g, jsonify, redirect, request, send_from_directory

import ad_review
import geocode
import geoutil
import go_design
import go_logic as gl
import go_mail
import go_notify
import go_qr
import go_sched as gs
import go_venue
import partner_logic as pl
from sb import go_codes  # màn CG-xx (điểm công cộng) + màn của các toà nhà Smart Building
from db import all_settings, ex as main_ex, now as main_now, q as main_q

KEY = "partner"
MAX_IMG = 900_000
PLAYER_PRIORITY_NOW, PLAYER_PRIORITY = 90, 50


def _read_stats(rep, error=None):
    """Tóm tắt lần AI đọc thiết kế để ghi audit/trả về studio: số khối thô vs sau sanitize, khối bị bỏ và lý do."""
    o = {k: rep.get(k) for k in ("raw", "kept", "stop", "model") if rep.get(k) is not None}
    if rep.get("dropped"):
        o["dropped"] = rep["dropped"][:MAX_STAT]
    if rep.get("fixed"):
        o["fixed"] = rep["fixed"][:MAX_STAT]
    if rep.get("error") or error:
        o["error"] = rep.get("error") or error
    return o


MAX_STAT = 30


def _sniff(b):
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    return None


def register(app, ctx, h, web_dir):
    ser, rows, err, body, tx = h.ser, h.rows, h.err, h.body, h.tx

    # Lượt phát có chữ ký từ app Xanh24 Go! Kiosk (device_v1) → báo cáo chiến dịch. event_id duy nhất: gửi lại không đếm đôi.
    def signed_play_sink(cid, device_code, event_id, started_at, ms):
        with tx() as cur:
            cur.execute("INSERT INTO partner.play_logs(event_id, campaign_id, device_code, played_at, duration_ms) "
                        "SELECT %s, id, %s, to_timestamp(%s), %s FROM partner.campaigns WHERE id=%s AND kind='go' "
                        "ON CONFLICT (event_id) DO NOTHING", (event_id[:120], device_code[:40], started_at, max(0, int(ms)), cid))
    try:
        import device_v1
        device_v1.go_play_sink = signed_play_sink
    except Exception:
        pass

    def go_pkg(cur):
        cur.execute("SELECT id FROM partner.packages WHERE code='go-flex'")
        r = cur.fetchone()
        return r[0] if r else None

    # ------------------------------------------------------------------ màn hình
    def ensure_screens():
        """Lần đầu: nạp 21 màn hình Công viên Cầu Giấy vào bảng devices (CSDL chính). Chạy lặp lại an toàn."""
        try:
            if main_q("SELECT 1 FROM devices WHERE code LIKE 'CG-%' LIMIT 1", one=True):
                return
            from go_screens import SCREENS
            for code, name, addr, lat, lng in SCREENS:
                try:
                    main_ex("INSERT INTO devices(code,name,ward_slug,address,lat,lng,notes,active,created_at) VALUES(?,?,?,?,?,?,?,1,?)",
                            (code, name, "cau-giay", addr, lat, lng, "Vị trí ước lượng từ sơ đồ công viên; cập nhật khi máy báo GPS thật", main_now()))
                except Exception:
                    pass  # đã có (chạy song song)
        except Exception as e:
            print(f"    (go: không nạp được danh sách màn hình: {type(e).__name__})")

    ensure_screens()

    @app.route("/api/public/go/screens", endpoint=f"mod_{KEY}_go_screens")
    def screens():
        items = [{"code": r["code"], "name": r["name"], "address": r["address"] or "", "lat": r["lat"], "lng": r["lng"],
                  "online": bool(r["last_seen"] and main_now() - r["last_seen"] < 600)}
                 for r in main_q("SELECT code,name,address,lat,lng,last_seen FROM devices WHERE active=1 AND code LIKE 'CG-%' ORDER BY code")]
        # màn trong toà nhà văn phòng (Smart Building): chỉ nhận quảng cáo doanh nghiệp
        bs = {c: b for c, b in go_venue.building_screens().items() if b["partner_ads"]}
        if bs:
            live = {r["code"]: r for r in main_q("SELECT code,last_seen FROM devices WHERE active=1")}
            for code in sorted(c for c in bs if c in live):
                b, ls = bs[code], live[code]["last_seen"]
                items.append({"code": code, "name": f"{b['building_name']} · {b['place'] or b['name']}", "address": b["address"], "lat": b["lat"], "lng": b["lng"],
                              "online": bool(ls and main_now() - ls < 600), "building": b["building"], "building_name": b["building_name"],
                              "place": b["place"], "biz_only": True})
        # Nền tảng Xanh24 Go! (web xanh24.com): một lựa chọn trong đội màn hình, chỉ nhận quảng cáo doanh nghiệp
        w = main_q("SELECT code,name,address,last_seen FROM devices WHERE code='WEB' AND active=1", one=True)
        if w:
            items.append({"code": w["code"], "name": w["name"], "address": w["address"] or "", "lat": None, "lng": None,
                          "online": True, "web": True, "building": "web", "building_name": "Nền tảng Xanh24 Go!",
                          "place": "xanh24.com", "biz_only": True})
        resp = jsonify(items=items)
        resp.headers["Cache-Control"] = "public, max-age=60"
        return resp

    def device_map(codes):
        out = {}
        for c in set(codes):
            r = main_q("SELECT code,name,address FROM devices WHERE code=?", (c,), one=True)
            out[c] = {"code": c, "name": r["name"] if r else c, "address": (r["address"] if r else "") or ""}
        return out

    # ------------------------------------------------------------------ ảnh tải lên
    @app.route("/api/go/assets", methods=["POST"], endpoint=f"mod_{KEY}_go_asset_up")
    @h.partner_required
    def asset_upload():
        if request.content_length and request.content_length > MAX_IMG * 1.5:
            return err("Ảnh quá lớn", 413)
        d = body()
        m = re.match(r"^data:image/[a-z+]+;base64,(.+)$", str(d.get("data") or ""), re.S)
        if not m:
            return err("Cần ảnh dạng data URL")
        try:
            raw = base64.b64decode(m.group(1), validate=False)
        except Exception:
            return err("Không đọc được ảnh")
        mime = _sniff(raw)
        if not mime or not 1000 < len(raw) <= MAX_IMG:
            return err("Ảnh phải là JPEG/PNG/WebP, tối đa 900KB")
        w, hh = int(gl._num(d.get("w"), 16, 4000, 0)), int(gl._num(d.get("h"), 16, 4000, 0))
        if not w or not hh:
            return err("Thiếu kích thước ảnh")
        try:
            with tx() as cur:
                cur.execute("SELECT count(*) FROM partner.assets WHERE account_id=%s AND created_at > now() - interval '1 day'", (g.cms_user["id"],))
                if cur.fetchone()[0] >= 20:
                    return err("Hôm nay bạn đã tải quá nhiều ảnh, thử lại ngày mai", 429)
                cur.execute("INSERT INTO partner.assets(account_id, mime, width, height, data) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                            (g.cms_user["id"], mime, w, hh, raw))
                aid = str(cur.fetchone()[0])
        except Exception as e:
            return h.db_failure("go_asset", e)
        return jsonify(ok=True, id=aid, url=f"/api/public/go/asset/{aid}", w=w, h=hh), 201

    @app.route("/api/public/go/asset/<aid>", endpoint=f"mod_{KEY}_go_asset_get")
    def asset_get(aid):
        try:
            aid = uuid.UUID(str(aid))
        except ValueError:
            return Response(status=404)
        try:
            with tx() as cur:
                cur.execute("SELECT mime, data, status FROM partner.assets WHERE id=%s", (aid,))
                r = cur.fetchone()
        except Exception:
            return Response(status=503)
        if not r or r[2] == "rejected":
            return Response(status=404)
        resp = Response(bytes(r[1]), mimetype=r[0])
        resp.headers["Cache-Control"] = "private, max-age=3600"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return resp

    # ------------------------------------------------------------------ độ kín lịch & báo giá
    def booked_map(cur, screens, first, days):
        """Giây quảng cáo / giờ đã đặt theo (màn hình, ngày, khung). Tính cả chiến dịch đang chờ duyệt (chưa có campaign_slots)."""
        last = first + timedelta(days=days - 1)
        cur.execute("SELECT target_devices, starts_on, ends_on, slot_keys, dur_sec FROM partner.campaigns "
                    "WHERE kind='go' AND NOT play_now AND status IN ('in_review','scheduled','live') AND ends_on >= %s AND starts_on <= %s "
                    "AND target_devices && %s::text[]", (first, last, list(screens)))
        rows_ = []
        for devs, a, b, keys, dur in cur.fetchall():
            for dev in devs:
                if dev not in screens:
                    continue
                d = max(a, first)
                while d <= min(b, last):
                    for k in keys or []:
                        if k in gs.SLOTS:
                            rows_.append((dev, d, k, dur))
                    d += timedelta(days=1)
        return gs.expand_booked(rows_)

    def now_occ(cur, screens, now_dt):
        """Độ kín của giờ hiện tại (0..1) để tính phụ phí phát ngay."""
        hr = now_dt.astimezone(gl.ICT).hour
        key = next((k for k, (a, b) in gs.SLOTS.items() if a <= hr < b), None)
        if not key:
            return 0.0
        return gs.occupancy(booked_map(cur, screens, now_dt.astimezone(gl.ICT).date(), 1), screens, now_dt.astimezone(gl.ICT).date(), key)

    def parse_plan(d, now_dt):
        """Đọc yêu cầu đặt lịch của khách. Trả về (kế hoạch, lỗi)."""
        play_now = d.get("date") == "now"
        screens = d.get("screens")
        if not isinstance(screens, list) or not 1 <= len(screens) <= gl.MAX_SCREENS or not all(isinstance(x, str) for x in screens):
            return None, f"Chọn từ 1 đến {gl.MAX_SCREENS} màn hình"
        screens = sorted(set(screens))
        known = go_codes()
        if any(x not in known for x in screens):
            return None, "Có màn hình không tồn tại hoặc đã tắt"
        pre = not (d.get("utpl") or d.get("asset")) and d.get("mode") != "custom"
        bid = int(gl._num(d.get("bid"), 0, 2, 0))
        dur = 30 if play_now else int(d.get("dur") or 0)
        days = 1 if play_now else int(d.get("days") or 0)
        if dur not in gl.DURS or not 1 <= days <= gl.MAX_DAYS:
            return None, "Thời lượng hoặc số ngày không hợp lệ"
        p = {"play_now": play_now, "screens": screens, "pre": pre, "bid": bid if play_now else 0, "dur": dur, "days": days, "slot_keys": [],
             "first": None, "earliest": now_dt + gs.lead(pre)}
        if play_now:
            p["first"] = now_dt.astimezone(gl.ICT).date()
            return p, None
        p["slot_keys"] = [k for k in gl.SLOTS if k in (d.get("slots") or [])]
        if not p["slot_keys"]:
            return None, "Chọn ít nhất một khung giờ"
        p["first"] = gl.start_day(d.get("start"), now_dt)
        if not p["first"]:
            return None, "Ngày bắt đầu không hợp lệ (từ hôm nay đến 60 ngày tới)"
        return p, None

    def quote_plan(cur, p, now_dt):
        """(báo giá, lỗi). Báo giá: amount (số phải trả), plays (lượt ước tính), chi tiết khung."""
        if p["play_now"]:
            occ = now_occ(cur, p["screens"], now_dt)
            if occ >= 1:
                return None, "Giờ này các màn hình đã kín lịch, hãy đặt lịch sau"
            amt = gs.now_price(len(p["screens"]), p["bid"], occ)
            return {"amount": amt, "total": amt, "base": gl.NOW_PRICE * len(p["screens"]), "plays": gs.BID_TIERS[p["bid"]][2] * len(p["screens"]),
                    "occ": round(occ, 2), "promo": False, "factor": round(amt / (gl.NOW_PRICE * len(p["screens"])), 2), "slots": [],
                    "earliest": now_dt.isoformat(), "bid": p["bid"]}, None
        booked = booked_map(cur, p["screens"], p["first"], p["days"])
        return gs.quote(len(p["screens"]), p["screens"], p["first"], p["days"], p["slot_keys"], p["dur"], p["earliest"], p["pre"], booked)

    @app.route("/api/go/availability", endpoint=f"mod_{KEY}_go_avail")
    @h.partner_required
    def availability():
        """Lưới khung giờ: còn trống / sắp kín / kín / đã khoá (không kịp duyệt), kèm hệ số giá và lượt phát ước tính."""
        now_dt = datetime.now(timezone.utc)
        allowed = go_codes()
        screens = sorted({x for x in (request.args.get("screens") or "").split(",") if x in allowed})
        if not screens or len(screens) > gl.MAX_SCREENS:
            return err("Chọn màn hình trước")
        first = gl.start_day(request.args.get("start") or now_dt.astimezone(gl.ICT).date().isoformat(), now_dt)
        if not first:
            return err("Ngày không hợp lệ")
        days = int(gl._num(request.args.get("days"), 1, 14, 7))
        dur = int(request.args.get("dur") or 30)
        if dur not in gl.DURS:
            dur = 30
        pre = request.args.get("pre") != "0"
        earliest = now_dt + gs.lead(pre)
        try:
            with tx() as cur:
                booked = booked_map(cur, screens, first, days)
        except Exception as e:
            return h.db_failure("go_avail", e)
        out = []
        for i in range(days):
            day = first + timedelta(days=i)
            row = []
            for k in gl.SLOTS:
                s, e = gs.window(day, k)
                occ = gs.occupancy(booked, screens, day, k)
                om = gs.occ_mult(occ + gs.secs_per_hour(dur) / gs.CAP_SEC if occ < 1 else occ)
                locked = e - max(s, earliest) < timedelta(minutes=gs.MIN_REMAIN_MIN)
                state = "locked" if locked else "full" if om is None else gs.occ_state(occ)
                row.append({"key": k, "label": gs.LABEL[k], "from": gs.SLOTS[k][0], "to": gs.SLOTS[k][1], "state": state, "occ": round(occ, 2),
                            "factor": None if om is None else round(gs.slot_mult(k) * om, 2), "gold": gs.slot_mult(k) > 1,
                            "plays": gs.plays_per_slot(k) * len(screens)})
            out.append({"day": day.isoformat(), "slots": row})
        resp = jsonify(days=out, lead_min=int(gs.lead(pre).total_seconds() // 60), now=ser(now_dt), per_hour=gs.PLAYS_PER_HOUR)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/api/go/quote", methods=["POST"], endpoint=f"mod_{KEY}_go_quote")
    @h.partner_required
    def quote_route():
        now_dt = datetime.now(timezone.utc)
        p, bad = parse_plan(body(), now_dt)
        if bad:
            return err(bad)
        try:
            with tx() as cur:
                q, bad = quote_plan(cur, p, now_dt)
        except Exception as e:
            return h.db_failure("go_quote", e)
        if bad:
            return err(bad)
        q["earliest_label"] = ser(p["earliest"])
        q["lead_min"] = int(gs.lead(p["pre"]).total_seconds() // 60)
        if p["play_now"]:
            q["tiers"] = [{"bid": b, "label": t[0], "plays": t[2] * len(p["screens"]), "amount": gs.now_price(len(p["screens"]), b, q["occ"])}
                          for b, t in gs.BID_TIERS.items()]
        return jsonify(ok=True, quote=q)

    # ------------------------------------------------------------------ tạo chiến dịch
    CAMP_COLS = ("c.id, c.name, c.status AS camp_status, c.mode, c.play_now, c.dur_sec, c.slot_keys, c.starts_on, c.ends_on, "
                 "c.target_devices, c.review_note, c.content, c.created_at, c.reviewed_at, "
                 "o.id AS order_id, o.code AS order_code, o.status AS order_status, o.amount_vnd, o.paid_at, o.review_due_at")

    def slot_rows(cur, ids):
        if not ids:
            return {}
        cur.execute("SELECT campaign_id, device_code, starts_at, ends_at FROM partner.campaign_slots "
                    "WHERE campaign_id = ANY(%s) AND status='scheduled' ORDER BY starts_at, device_code", (ids,))
        out = {}
        for cid, dev, s, e in cur.fetchall():
            out.setdefault(cid, []).append((dev, s, e))
        return out

    def dt(v):
        if isinstance(v, str):
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        return v

    def view(c, slots, devs):
        """Dạng gửi cho khách. `slots`: [(device, starts_at, ends_at)]."""
        t = datetime.now(timezone.utc)
        sl = [{"device": d, "name": devs.get(d, {}).get("name", d), "address": devs.get(d, {}).get("address", ""),
               "starts_at": ser(dt(s)), "ends_at": ser(dt(e))} for d, s, e in slots]
        nxt = next((x for x in sl if dt(x["ends_at"]) > t), None)
        live = [x for x in sl if dt(x["starts_at"]) <= t < dt(x["ends_at"])]
        content = dict(c["content"] or {})
        return {"id": c["id"], "name": c["name"], "status": c["camp_status"], "order_status": c["order_status"], "mode": c["mode"],
                "play_now": c["play_now"], "dur_sec": c["dur_sec"], "slot_keys": c["slot_keys"],
                "starts_on": str(c["starts_on"]), "ends_on": str(c["ends_on"]), "screens": c["target_devices"],
                "screen_info": [devs[d] for d in c["target_devices"] if d in devs],
                "order": {"id": c["order_id"], "code": c["order_code"], "amount_vnd": c["amount_vnd"], "paid_at": c["paid_at"],
                          "review_due_at": c["review_due_at"]},
                "review_note": c["review_note"], "created_at": c["created_at"], "content": content,
                "slots": sl, "next": nxt, "airing_now": live, "slots_total": len(sl)}

    def load(cur, where, args):
        cur.execute(f"SELECT {CAMP_COLS} FROM partner.campaigns c JOIN partner.orders o ON o.id=c.order_id "
                    f"WHERE c.kind='go' AND {where} ORDER BY c.created_at DESC LIMIT 100", args)
        return rows(cur)

    def refresh(cur, ids):
        """Cập nhật trạng thái theo giờ thật: lên sóng khi khung đầu bắt đầu, kết thúc khi khung cuối qua."""
        if not ids:
            return
        cur.execute("""
          WITH s AS (SELECT campaign_id, min(starts_at) a, max(ends_at) z FROM partner.campaign_slots
                     WHERE campaign_id = ANY(%s) AND status='scheduled' GROUP BY campaign_id)
          SELECT c.id AS cid, o.id AS oid, o.status AS ost, c.status AS cst, (s.a <= now()) AS started, (s.z <= now()) AS ended FROM partner.campaigns c
            JOIN partner.orders o ON o.id=c.order_id JOIN s ON s.campaign_id=c.id
           WHERE c.id = ANY(%s) AND o.status IN ('scheduled','live')""", (ids, ids))
        for cid, oid, ost, cst, started, ended in cur.fetchall():
            if ended and ost in ("scheduled", "live"):
                if ost == "scheduled":
                    h.event(cur, oid, "scheduled", "live", "system", "Bắt đầu phát")
                    cur.execute("UPDATE partner.orders SET status='live', updated_at=now() WHERE id=%s", (oid,))
                h.event(cur, oid, "live", "completed", "system", "Đã phát xong lịch")
                cur.execute("UPDATE partner.orders SET status='completed', updated_at=now() WHERE id=%s", (oid,))
                cur.execute("UPDATE partner.campaigns SET status='ended', updated_at=now() WHERE id=%s", (cid,))
            elif started and ost == "scheduled":
                h.event(cur, oid, "scheduled", "live", "system", "Bắt đầu phát")
                cur.execute("UPDATE partner.orders SET status='live', updated_at=now() WHERE id=%s", (oid,))
                cur.execute("UPDATE partner.campaigns SET status='live', updated_at=now() WHERE id=%s", (cid,))

    def add_assets(cur, views):
        """Kích thước ảnh của mẫu 'Ảnh của bạn' để giao diện dựng lại hình xem trước."""
        ids = []
        for v in views:
            try:
                ids.append(uuid.UUID(str((v["content"] or {}).get("asset"))))
            except (ValueError, TypeError):
                pass
        if not ids:
            return
        cur.execute("SELECT id, width, height FROM partner.assets WHERE id = ANY(%s)", (ids,))
        wh = {str(a): (w, hh) for a, w, hh in cur.fetchall()}
        for v in views:
            a = str((v["content"] or {}).get("asset") or "")
            if a in wh:
                v["asset"] = {"id": a, "w": wh[a][0], "h": wh[a][1]}

    def list_view(cur, where, args):
        items = load(cur, where, args)
        ids = [c["id"] for c in items]
        refresh(cur, ids)
        if ids:
            items = load(cur, where, args)
        sl = slot_rows(cur, ids)
        devs = device_map([d for c in items for d in c["target_devices"]])
        out = [view(c, sl.get(c["id"], []), devs) for c in items]
        add_assets(cur, out)
        return out

    @app.route("/api/go/campaigns", methods=["POST"], endpoint=f"mod_{KEY}_go_create")
    @h.partner_required
    def create_campaign():
        d = body()
        if request.content_length and request.content_length > 60_000:
            return err("Nội dung quá lớn", 413)
        now_dt = datetime.now(timezone.utc)
        mode = "custom" if d.get("mode") == "custom" else "pre"
        p, bad = parse_plan(d, now_dt)
        if bad:
            return err(bad)
        play_now, screens, dur, days, slot_keys, first = p["play_now"], p["screens"], p["dur"], p["days"], p["slot_keys"], p["first"]
        asset_id = None
        if d.get("asset"):
            try:
                asset_id = uuid.UUID(str(d["asset"]))
            except ValueError:
                return err("Ảnh không hợp lệ")
        content, problem = gl.clean_content(d, "custom" if (d.get("utpl") or asset_id) else mode, bool(asset_id))
        if problem:
            return err(problem)
        mode = content["mode"]
        if asset_id:
            content["asset"] = str(asset_id)
        if play_now and mode != "pre":
            return err("Phát ngay chỉ dùng được với lời chúc mẫu đã duyệt sẵn")
        own = bool(asset_id or d.get("utpl"))
        if not own and any(x in go_venue.building_screens() or x == go_venue.WEB_CODE for x in screens):
            db_tag = None
            if content["tid"] >= go_venue.DB_TPL_OFFSET:
                try:
                    with tx() as cur:
                        cur.execute("SELECT tag FROM partner.go_templates WHERE id=%s", (content["tid"] - go_venue.DB_TPL_OFFSET,))
                        r = cur.fetchone()
                        db_tag = r[0] if r else None
                except Exception as e:
                    return h.db_failure("go_tpl_tag", e)
            bad = go_venue.venue_problem(screens, go_venue.is_personal(content["tid"], os.path.join(web_dir, "app.html"), db_tag), own)
            if bad:
                return err(bad)
        p["pre"] = mode == "pre"
        p["earliest"] = now_dt + gs.lead(p["pre"])
        content["start"] = first.isoformat()
        name = gl._txt(d.get("name"), 80) or content["a"]
        try:
            with tx() as cur:
                pid = go_pkg(cur)
                if not pid:
                    return err("Hệ thống chưa sẵn sàng (thiếu gói Go!)", 503)
                quote, bad = quote_plan(cur, p, now_dt)
                if bad:
                    return err(bad)
                amount, plays_est = quote["amount"], quote["plays"]
                cur.execute("SELECT count(*) FROM partner.orders o JOIN partner.campaigns c ON c.order_id=o.id "
                            "WHERE o.partner_account_id=%s AND c.kind='go' AND o.status='pending_payment'", (g.cms_user["id"],))
                if cur.fetchone()[0] >= 15:
                    return err("Bạn có quá nhiều đơn chưa thanh toán, hãy thanh toán hoặc huỷ bớt", 429)
                if asset_id:
                    cur.execute("SELECT 1 FROM partner.assets WHERE id=%s AND account_id=%s", (asset_id, g.cms_user["id"]))
                    if not cur.fetchone():
                        return err("Không tìm thấy ảnh đã tải lên")
                code = None
                for _ in range(8):
                    c0 = pl.new_order_code()
                    cur.execute("SELECT 1 FROM partner.orders WHERE code=%s", (c0,))
                    if not cur.fetchone():
                        code = c0
                        break
                if not code:
                    return err("Không tạo được mã đơn, thử lại", 503)
                cur.execute("INSERT INTO partner.orders(partner_account_id, package_id, status, amount_vnd, note, code) "
                            "VALUES (%s,%s,'pending_payment',%s,%s,%s) RETURNING id",
                            (g.cms_user["id"], pid, amount, "Xanh24 Go! · Mai" if d.get("src") == "mai" else "Xanh24 Go!", code))
                oid = cur.fetchone()[0]
                h.event(cur, oid, None, "pending_payment", f"partner:{g.cms_user['id']}", f"Tạo chiến dịch Go! {len(screens)} màn hình")
                last = first + timedelta(days=days - 1)
                cur.execute("INSERT INTO partner.campaigns(order_id, name, starts_on, ends_on, target_devices, status, kind, account_id, mode, "
                            "play_now, dur_sec, slot_keys, content, bid_tier, plays_est) VALUES (%s,%s,%s,%s,%s,'draft','go',%s,%s,%s,%s,%s,%s::jsonb,%s,%s) RETURNING id",
                            (oid, name, first, last, screens, g.cms_user["id"], mode, play_now, dur, slot_keys, json.dumps(content), p["bid"], plays_est))
                cid = cur.fetchone()[0]
                items = list_view(cur, "c.id=%s", (cid,))
        except Exception as e:
            return h.db_failure("go_create", e)
        return jsonify(ok=True, campaign=items[0]), 201

    @app.route("/api/go/campaigns", methods=["GET"], endpoint=f"mod_{KEY}_go_list")
    @h.partner_required
    def list_campaigns():
        try:
            with tx() as cur:
                items = list_view(cur, "c.account_id=%s", (g.cms_user["id"],))
        except Exception as e:
            return h.db_failure("go_list", e)
        resp = jsonify(items=items, now=ser(datetime.now(timezone.utc)))
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/api/go/campaigns/<int:cid>", methods=["GET"], endpoint=f"mod_{KEY}_go_get")
    @h.partner_required
    def get_campaign(cid):
        try:
            with tx() as cur:
                items = list_view(cur, "c.id=%s AND c.account_id=%s", (cid, g.cms_user["id"]))
        except Exception as e:
            return h.db_failure("go_get", e)
        if not items:
            return err("Không tìm thấy chiến dịch", 404)
        resp = jsonify(campaign=items[0], now=ser(datetime.now(timezone.utc)))
        resp.headers["Cache-Control"] = "no-store"
        return resp

    # ------------------------------------------------------------------ duyệt & lên lịch
    def schedule(cur, cid):
        """Sinh lịch phát và đẩy quảng cáo sang CSDL chính. Chạy một lần (ad_ids rỗng)."""
        cur.execute("SELECT status, play_now, dur_sec, slot_keys, starts_on, ends_on, target_devices, ad_ids, name, bid_tier FROM partner.campaigns "
                    "WHERE id=%s FOR UPDATE", (cid,))
        st, play_now, dur, slot_keys, d0, d1, devs, ad_ids, name, bid = cur.fetchone()
        if ad_ids:
            return
        now_dt = datetime.now(timezone.utc)
        base = (os.environ.get("XANH24_PUBLIC_URL", "").strip().rstrip("/")) + f"/go/play/{cid}"
        title = f"Go! #{cid} {name}"[:120]
        if play_now:
            idx = now_alloc(cur, cid, devs, bid, now_dt)
            if idx is None:
                raise ValueError("Hết chỗ phát ngay, hãy đặt lịch")
            s0 = gs.now_window_start(now_dt) + timedelta(seconds=idx * gs.NOW_WINDOW_SEC)
            wins = [(s0, s0 + timedelta(seconds=gs.NOW_WINDOW_SEC))]
        else:
            wins = [(s, e) for _, _, s, e in gs.windows(d0, (d1 - d0).days + 1, slot_keys, now_dt)]
        prio = gs.BID_TIERS[bid][3] if play_now else PLAYER_PRIORITY
        ids = []
        for s, e in wins:
            for dev in devs:
                cur.execute("INSERT INTO partner.campaign_slots(campaign_id, device_code, starts_at, ends_at) VALUES (%s,%s,%s,%s) "
                            "ON CONFLICT DO NOTHING", (cid, dev, s, e))
            ids.append(main_ex(
                "INSERT INTO ads(title,media_type,media_url,html,duration_sec,start_at,end_at,priority,target_devices,target_wards,status,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (title, "url", base, "", dur, int(s.timestamp()), int(e.timestamp()), prio, json.dumps(devs), "[]", "published", main_now(), main_now())))
        try:
            cur.execute("UPDATE partner.campaigns SET ad_ids=%s::jsonb, updated_at=now() WHERE id=%s", (json.dumps(ids), cid))
        except Exception:
            for aid in ids:  # không để quảng cáo mồ côi ở CSDL chính
                main_ex("UPDATE ads SET status='archived' WHERE id=?", (aid,))
            raise

    def now_alloc(cur, cid, devs, bid, now_dt, depth=0):
        """Xếp chiến dịch phát ngay vào cửa sổ 5 phút. Cửa sổ đầy mà thầu cao hơn → đẩy chiến dịch thấp nhất sang cửa sổ sau (đệ quy)."""
        if depth > 6:
            return None
        base = gs.now_window_start(now_dt)
        cur.execute("SELECT DISTINCT s.campaign_id, c.bid_tier, s.starts_at FROM partner.campaign_slots s JOIN partner.campaigns c ON c.id=s.campaign_id "
                    "WHERE c.play_now AND s.status='scheduled' AND s.device_code = ANY(%s) AND s.ends_at > %s AND c.id<>%s", (list(devs), base, cid))
        taken = {}
        for c2, b2, st in cur.fetchall():
            i = int((st - base).total_seconds() // gs.NOW_WINDOW_SEC)
            if i >= 0:
                taken.setdefault(i, {})[c2] = b2
        idx, victim = gs.allocate_now(taken, bid)
        if idx is None:
            return None
        if victim is not None:
            move_now(cur, victim, idx + 1, now_dt, depth + 1)
        return idx

    def move_now(cur, cid, idx, now_dt, depth):
        """Dời một chiến dịch phát ngay sang cửa sổ idx (hoặc sau đó nếu đầy)."""
        cur.execute("SELECT target_devices, bid_tier, ad_ids FROM partner.campaigns WHERE id=%s FOR UPDATE", (cid,))
        r = cur.fetchone()
        if not r:
            return
        devs, bid, ad_ids = r
        base = gs.now_window_start(now_dt)
        cur.execute("SELECT DISTINCT s.campaign_id, c.bid_tier, s.starts_at FROM partner.campaign_slots s JOIN partner.campaigns c ON c.id=s.campaign_id "
                    "WHERE c.play_now AND s.status='scheduled' AND s.device_code = ANY(%s) AND s.ends_at > %s AND c.id<>%s", (list(devs), base, cid))
        taken = {}
        for c2, b2, st in cur.fetchall():
            i = int((st - base).total_seconds() // gs.NOW_WINDOW_SEC)
            if i >= 0:
                taken.setdefault(i, {})[c2] = b2
        j, victim = gs.allocate_now(taken, bid, idx)
        if j is None:
            return
        if victim is not None and depth < 6:
            move_now(cur, victim, j + 1, now_dt, depth + 1)
        s0 = base + timedelta(seconds=j * gs.NOW_WINDOW_SEC)
        e0 = s0 + timedelta(seconds=gs.NOW_WINDOW_SEC)
        cur.execute("UPDATE partner.campaign_slots SET starts_at=%s, ends_at=%s WHERE campaign_id=%s AND status='scheduled'", (s0, e0, cid))
        for aid in ad_ids or []:
            main_ex("UPDATE ads SET start_at=?, end_at=?, updated_at=? WHERE id=?", (int(s0.timestamp()), int(e0.timestamp()), main_now(), int(aid)))

    def unschedule(cur, cid):
        cur.execute("SELECT ad_ids FROM partner.campaigns WHERE id=%s", (cid,))
        r = cur.fetchone()
        for aid in (r[0] if r else []) or []:
            main_ex("UPDATE ads SET status='archived', updated_at=? WHERE id=?", (main_now(), int(aid)))
        cur.execute("UPDATE partner.campaign_slots SET status='cancelled' WHERE campaign_id=%s", (cid,))

    def approve(cur, cid, oid, ost, actor, why):
        """Đơn đang chờ duyệt → đã duyệt → đã lên lịch; chiến dịch → scheduled; đẩy quảng cáo xuống kiosk."""
        if ost == "in_review":
            h.event(cur, oid, "in_review", "approved", actor, why)
            cur.execute("UPDATE partner.orders SET status='approved', updated_at=now() WHERE id=%s", (oid,))
        h.event(cur, oid, "approved", "scheduled", "system", "Đã lên lịch phát")
        cur.execute("UPDATE partner.orders SET status='scheduled', updated_at=now() WHERE id=%s", (oid,))
        cur.execute("UPDATE partner.campaigns SET status='scheduled', reviewed_by=%s, reviewed_at=now(), review_note=%s, updated_at=now() WHERE id=%s",
                    (actor, why[:300], cid))
        cur.execute("UPDATE partner.assets SET status='approved' WHERE id::text = (SELECT content->>'asset' FROM partner.campaigns WHERE id=%s)", (cid,))
        schedule(cur, cid)
        go_notify.campaign_notify(cur, cid, "approved", why)

    def after_paid(cur, oid):
        """Gọi sau khi đơn chuyển sang in_review (đã nhận tiền). Lời chúc mẫu được duyệt tự động."""
        cur.execute("SELECT id, mode, status, content ? 'utpl' OR content ? 'asset' FROM partner.campaigns WHERE order_id=%s AND kind='go' FOR UPDATE", (oid,))
        r = cur.fetchone()
        if not r:
            return
        cid, mode, cst, has_img = r
        if mode == "pre" and not has_img:
            cur.execute("SELECT status FROM partner.orders WHERE id=%s", (oid,))
            approve(cur, cid, oid, cur.fetchone()[0], "system:auto", "Lời chúc mẫu, tự động duyệt")
        else:
            cur.execute("UPDATE partner.campaigns SET status='in_review', updated_at=now() WHERE id=%s", (cid,))
    h.after_paid_hooks.append(after_paid)

    # ---- AI rà chiến dịch đang chờ duyệt (server/ad_review.py, cron 5 phút): che logo AI trên ảnh của khách, nội dung đạt thì tự duyệt
    def ai_texts(name, c):
        """Mọi chữ khách nhập (sẽ hiện trên màn hoặc trong trang quản lý) + link mã QR."""
        u = c.get("utpl") or {}
        t = {"tên chiến dịch": name, "tên": c.get("a"), "tên 2": c.get("b"), "tiêu đề": c.get("h"), "dòng phụ": c.get("sub"),
             "link mã QR": c.get("qr"), "ô chữ": c.get("lay"), "tên mẫu": u.get("name"), "thương hiệu": u.get("brand"),
             "lớp chữ": [x.get("text") for x in u.get("layers") or []], "cấu hình ảnh động": u.get("spec")}
        return json.dumps({k: v for k, v in t.items() if v}, ensure_ascii=False)

    def ai_one(cid):
        with tx() as cur:
            cur.execute("SELECT name, content, status FROM partner.campaigns WHERE id=%s", (cid,))
            r = cur.fetchone()
            if not r:
                return "gone"
            name, content, st0, img = r[0], dict(r[1] or {}), r[2], None
            if content.get("asset"):
                cur.execute("SELECT mime, data, account_id FROM partner.assets WHERE id=%s", (uuid.UUID(content["asset"]),))
                img = cur.fetchone()
        # gọi AI ngoài giao dịch, không giữ khoá CSDL trong lúc chờ
        waiting = st0 == "in_review"  # đã lên lịch/đang phát: chỉ che logo, không xét lại nội dung người đã duyệt
        res, data = ad_review.review_go(bytes(img[1]) if img else None, img[0] if img else "", ai_texts(name, content), content=waiting)
        done = False
        with tx() as cur:
            cur.execute("SELECT c.status, o.id, o.status, c.content, c.name FROM partner.campaigns c JOIN partner.orders o ON o.id=c.order_id "
                        "WHERE c.id=%s FOR UPDATE OF c, o", (cid,))
            cst, oid, ost, now_content, now_name = cur.fetchone()
            if cst != st0 or (waiting and ost != "in_review") or dict(now_content or {}) != content or now_name != name:
                return "changed"  # admin đã xử lý hoặc nội dung đã đổi trong lúc AI đọc
            if data and len(data) <= MAX_IMG * 2 and (waiting or res["logo"] == "covered"):
                # giữ bản gốc thành một dòng riêng (trạng thái rejected nên không phục vụ công khai), rồi thay ảnh đang dùng
                cur.execute("INSERT INTO partner.assets(account_id, mime, width, height, data, status) "
                            "SELECT account_id, mime, width, height, data, 'rejected' FROM partner.assets WHERE id=%s", (uuid.UUID(content["asset"]),))
                cur.execute("UPDATE partner.assets SET data=%s WHERE id=%s", (data, uuid.UUID(content["asset"])))
            if waiting and res["verdict"] == "ok" and ad_review.settings()["auto_partner"]:
                approve(cur, cid, oid, ost, "system:ai", "AI đã rà nội dung, tự động duyệt")
                done = True
        ad_review.save(f"go:{cid}", "go", res, "cron")
        return "approved" if done else "hold" if waiting else res["logo"]

    def ai_run(budget):
        t0, out = datetime.now(timezone.utc), {}
        with tx() as cur:
            cur.execute("SELECT c.id FROM partner.campaigns c JOIN partner.orders o ON o.id=c.order_id "
                        "WHERE c.kind='go' AND ((c.status='in_review' AND o.status='in_review') OR (c.status IN ('scheduled','live') AND c.content ? 'asset' AND %s)) "
                        "ORDER BY c.status='in_review' DESC, o.paid_at NULLS LAST, c.id DESC LIMIT 200", (ad_review.settings()["logo"],))
            ids = [r[0] for r in cur.fetchall()]
        for cid in ids:
            if ad_review.latest(f"go:{cid}"):
                continue  # đã rà, đang chờ người duyệt
            if ad_review.fails(f"go:{cid}") >= 3:
                continue  # lỗi 3 lần liền: thôi gọi AI (tránh tốn tiền), để người duyệt
            if (datetime.now(timezone.utc) - t0).total_seconds() > budget - 90:
                break
            try:
                out[cid] = ai_one(cid)
            except Exception as e:  # AI lỗi tạm thời, hết chỗ phát…: để nguyên chờ duyệt, lượt sau thử lại
                print(f"  (rà quảng cáo đối tác {cid}: {type(e).__name__}: {str(e)[:200]})")
                out[cid] = "error"
                ad_review.fail(f"go:{cid}", "cron")
        if "approved" in out.values():
            try:
                go_mail.flush(tx, 5)
            except Exception:
                pass
        return {"campaigns": out}
    ad_review.go_run = ai_run

    def creative(cur, cid, public):
        cur.execute("SELECT status, content, dur_sec FROM partner.campaigns WHERE id=%s AND kind='go'", (cid,))
        r = cur.fetchone()
        if not r or (public and r[0] not in ("scheduled", "live", "approved")):
            return None
        c = dict(r[1] or {})
        out = {"id": cid, "tid": c.get("tid"), "dur_sec": r[2], "art": {k: c[k] for k in (
            "a", "b", "h", "sub", "font", "color", "size", "fx", "blink", "pcol", "lay") if k in c}, "tpl": None, "photo": None}
        if c.get("qr"):
            try:
                out["qr"] = {"url": c["qr"], "m": go_qr.encode(c["qr"])}
            except ValueError:
                pass
        if c.get("utpl") and c.get("asset"):
            cur.execute("SELECT width, height FROM partner.assets WHERE id=%s", (uuid.UUID(c["asset"]),))
            wh = cur.fetchone()
            if wh:
                out["tpl"] = dict(c["utpl"], id=10_000_000 + cid, kind="photo", pid=f"c{cid}", user=True)
                if c["utpl"].get("spec"):
                    out["tpl"]["spec"] = dict(c["utpl"]["spec"], src=f"asset:{c['asset']}")
                    out["tpl"]["fmt"] = "video"
                out["photo"] = {"url": f"/api/public/go/asset/{c['asset']}", "w": wh[0], "h": wh[1], "pid": f"c{cid}"}
        return out

    @app.route("/api/public/go/creative/<int:cid>", endpoint=f"mod_{KEY}_go_creative")
    def public_creative(cid):
        try:
            with tx() as cur:
                out = creative(cur, cid, True)
        except Exception:
            return err("Tạm thời không khả dụng", 503)
        if not out:
            return err("Không có nội dung", 404)
        resp = jsonify(out)
        resp.headers["Cache-Control"] = "public, max-age=30"
        return resp

    # ------------------------------------------------------------------ thẻ quảng cáo trên web (Nền tảng Xanh24 Go!)
    _card_cache = {}

    def web_card(cid):
        """Thẻ nhỏ cho vùng quảng cáo trên web (server/web_ads.py): tiêu đề, dòng phụ, màu, nền, ảnh, link QR.
        Không tải cả trình phát /go/play (nặng vài MB) cho mỗi trang web: chỉ cần chữ và ảnh của chiến dịch."""
        t = datetime.now(timezone.utc).timestamp()
        hit = _card_cache.get(cid)
        if hit and t - hit[0] < 60:
            return hit[1]
        if len(_card_cache) > 500:
            _card_cache.clear()
        with tx() as cur:
            out = creative(cur, cid, True)
            if not out:
                _card_cache[cid] = (t, None)
                return None
            cur.execute("SELECT name, content FROM partner.campaigns WHERE id=%s", (cid,))
            name, content = cur.fetchone()
            content = dict(content or {})
            dbt = None
            if (out.get("tid") or 0) >= go_venue.DB_TPL_OFFSET:
                cur.execute("SELECT name, spec FROM partner.go_templates WHERE id=%s", (int(out["tid"]) - go_venue.DB_TPL_OFFSET,))
                dbt = cur.fetchone()
        art = out.get("art") or {}
        tpl = {}
        try:
            tpl = go_venue.builtin_templates(os.path.join(web_dir, "app.html")).get(int(out.get("tid") or 0)) or {}
        except (TypeError, ValueError):
            pass
        a, b = str(art.get("a") or ""), str(art.get("b") or "")
        fill = lambda x: str(x or "").replace("{a}", a).replace("{b}", b).strip()
        title = fill(art.get("h")) or fill(tpl.get("head")) or (name or "")
        sub = fill(art.get("sub")) if art.get("sub") is not None else fill(tpl.get("sub"))
        img = (out.get("photo") or {}).get("url") or ""
        bg = tpl.get("bg") or ""
        color = art.get("color") or tpl.get("col") or "#ffffff"
        if dbt:
            spec = dbt[1] or {}
            title = fill(art.get("h")) or str((spec.get("text") or {}).get("title") or "").replace("*", "") or title
            src = str(spec.get("src") or "")
            if not img and (src.startswith("/") or src.startswith("https://")):
                img = src
            if spec.get("accent"):
                bg = bg or f"linear-gradient(150deg,{spec['accent']},#12396b)"
        card = {"title": gl._txt(title, 90), "sub": gl._txt(sub, 140), "brand": gl._txt(a, 60) if tpl.get("type") == "biz" or not tpl else "",
                "emoji": tpl.get("emoji") or "", "bg": bg if re.fullmatch(r"[#(),.%\w\s-]{3,200}", bg or "") else "",
                "color": color if re.fullmatch(r"#[0-9a-fA-F]{3,8}", str(color)) else "#ffffff", "img": img,
                "link": (out.get("qr") or {}).get("url") or content.get("qr") or "", "ratio": tpl.get("ratio") or "9/16"}
        _card_cache[cid] = (t, card)
        return card

    try:
        import web_ads
        web_ads.go_card_sink = web_card
    except Exception:
        pass

    # ------------------------------------------------------------------ link quán → nội dung (đọc trang công khai)
    _link_use = {}

    def _check_host(host, port):
        import ipaddress
        import socket
        allow = os.environ.get("GO_LINK_ALLOW_PRIVATE") == "1"  # chỉ để thử trên máy dev
        if port not in (80, 443) and not allow:
            raise ValueError("Chỉ đọc được link http/https thông thường")
        for ai in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
            if not allow and not ipaddress.ip_address(ai[4][0].split("%")[0]).is_global:
                raise ValueError("Link này không được phép đọc")

    def _fetch(url, maxb, ua):
        import urllib.error
        import urllib.parse
        import urllib.request

        class NoRedir(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        op = urllib.request.build_opener(NoRedir)
        for _ in range(5):
            pu = urllib.parse.urlparse(url)
            if pu.scheme not in ("http", "https") or not pu.hostname:
                raise ValueError("Link không hợp lệ")
            _check_host(pu.hostname, pu.port or (443 if pu.scheme == "https" else 80))
            req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Language": "vi,en;q=0.8", "Accept": "text/html,image/*;q=0.8,*/*;q=0.5"})
            try:
                r = op.open(req, timeout=8)
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                    url = urllib.parse.urljoin(url, e.headers["Location"])
                    continue
                raise ValueError("Trang trả về lỗi %s" % e.code)
            data = r.read(maxb + 1)
            if len(data) > maxb:
                raise ValueError("Trang hoặc ảnh quá lớn")
            return data, r.headers.get("Content-Type", ""), r.geturl()
        raise ValueError("Link chuyển hướng quá nhiều lần")

    class _Meta(__import__("html.parser", fromlist=["HTMLParser"]).HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.m, self.title, self._t, self._ld, self.ld = {}, "", False, False, []

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == "meta":
                k = (a.get("property") or a.get("name") or "").lower()
                if k and a.get("content") and k not in self.m:
                    self.m[k] = a["content"]
            elif tag == "title":
                self._t = True
            elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
                self._ld = True
                self.ld.append("")

        def handle_endtag(self, tag):
            if tag == "title":
                self._t = False
            elif tag == "script":
                self._ld = False

        def handle_data(self, d):
            if self._t and len(self.title) < 200:
                self.title += d
            if self._ld and self.ld:
                self.ld[-1] += d

    def _ld_find(o, keys):
        if isinstance(o, dict):
            for k in keys:
                if k in o and o[k]:
                    return o[k]
            for v in o.values():
                r = _ld_find(v, keys)
                if r:
                    return r
        elif isinstance(o, list):
            for v in o:
                r = _ld_find(v, keys)
                if r:
                    return r
        return None

    def _norm(s):
        import unicodedata
        s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
        return re.sub(r"[^a-z0-9 ]+", " ", "".join(ch for ch in s if unicodedata.category(ch) != "Mn")).strip()

    def screen_points(codes):
        rows_ = main_q("SELECT code,lat,lng FROM devices WHERE active=1 AND code LIKE 'CG-%' AND lat IS NOT NULL")
        pts = [(r["lat"], r["lng"]) for r in rows_ if not codes or r["code"] in codes]
        return pts or [(r["lat"], r["lng"]) for r in rows_]

    def nearest_place(name, codes=None):
        """Chi nhánh/địa điểm của thương hiệu gần màn hình nhất (tìm theo tên, chọn điểm có khoảng cách nhỏ nhất đến một màn hình)."""
        pts = screen_points(codes)
        name = gl._txt(name, 60)
        if not pts or len(name) < 2:
            return None
        clat = sum(p[0] for p in pts) / len(pts)
        clng = sum(p[1] for p in pts) / len(pts)
        try:
            res = geocode.search(all_settings(), name, clat, clng, "vi", 10)
        except Exception:
            res = []
        key = _norm(name).split(" ")[0] if _norm(name) else ""
        best = None
        for it in res:
            if not it.get("address") and not it.get("name"):
                continue
            if key and key not in _norm((it.get("name") or "") + " " + (it.get("address") or "")):
                continue
            dist = min(geoutil.haversine_m(p[0], p[1], it["lat"], it["lng"]) for p in pts)
            if best is None or dist < best[0]:
                best = (dist, it)
        if not best or best[0] > 8000:
            return None
        addr = gl._txt(best[1].get("address") or best[1].get("name"), 80)
        if not addr or gl.has_contact(addr):
            return None
        return {"address": addr, "dist_m": int(round(best[0], -1)), "name": gl._txt(best[1].get("name"), 60)}

    @app.route("/api/go/near", methods=["POST"], endpoint=f"mod_{KEY}_go_near")
    @h.partner_required
    def near():
        d = body()
        codes = [str(c)[:20] for c in (d.get("dev") or [])[:12]] if isinstance(d.get("dev"), list) else []
        return jsonify(ok=True, near=nearest_place(d.get("name"), codes))

    @app.route("/api/go/qr", methods=["POST"], endpoint=f"mod_{KEY}_go_qr")
    @h.partner_required
    def qr_matrix():
        """Ma trận mã QR cho bản xem trước ở trình duyệt (trình phát của trạm nhận sẵn ma trận trong creative)."""
        url, e = gl.clean_qr(body().get("url"))
        if e or not url:
            return err(e or "Chưa có link")
        return jsonify(ok=True, url=url, m=go_qr.encode(url))

    @app.route("/api/go/link-import", methods=["POST"], endpoint=f"mod_{KEY}_go_link_import")
    @h.partner_required
    def link_import():
        """Đọc trang công khai của quán (Facebook, website): tên, mô tả, địa chỉ, ảnh đại diện. Chỉ đọc thẻ meta công khai, không đăng nhập."""
        d = body()
        url = str(d.get("url") or "").strip()[:500]
        if not re.match(r"^https?://[^\s]+\.[^\s]+$", url, re.I):
            return err("Hãy dán link bắt đầu bằng http:// hoặc https://")
        day = datetime.now(timezone.utc).strftime("%Y%m%d")
        k = (g.cms_user["id"], day)
        if _link_use.get(k, 0) >= 30:
            return err("Hôm nay bạn đã thử nhiều link, thử lại ngày mai", 429)
        if len(_link_use) > 2000:
            _link_use.clear()
        _link_use[k] = _link_use.get(k, 0) + 1
        fb = bool(re.search(r"(facebook|fb)\.(com|me)|instagram\.com", url, re.I))
        ua = "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)" if fb else "Mozilla/5.0 (compatible; Xanh24Bot/1.0; +https://www.xanh24.com)"
        try:
            raw, ctype, final = _fetch(url, 900_000, ua)
        except ValueError as e:
            return err(str(e))
        except Exception:
            return err("Không mở được link này. Kiểm tra lại link hoặc thử website của quán")
        pr = _Meta()
        try:
            pr.feed(raw[:700_000].decode("utf-8", "replace"))
        except Exception:
            pass
        m = pr.m
        ld = []
        for t in pr.ld[:5]:
            try:
                ld.append(json.loads(t))
            except Exception:
                pass
        title = m.get("og:title") or m.get("twitter:title") or pr.title
        title = re.sub(r"\s*[|\-–—·]\s*(Facebook|Instagram|Trang chủ).*$", "", title or "", flags=re.I)
        name = gl._txt(m.get("og:site_name") if (m.get("og:site_name") or "").lower() not in ("facebook", "instagram") else "", 40) or gl._txt(_ld_find(ld, ["name"]) if isinstance(_ld_find(ld, ["name"]), str) else "", 40) or gl._txt(title.split("|")[0], 40)
        desc = gl._txt(m.get("og:description") or m.get("twitter:description") or m.get("description"), 160)
        addr = _ld_find(ld, ["address"])
        if isinstance(addr, dict):
            addr = ", ".join(str(addr.get(x)) for x in ("streetAddress", "addressLocality", "addressRegion") if addr.get(x))
        addr = gl._txt(addr if isinstance(addr, str) else m.get("business:contact_data:street_address") or m.get("og:street-address") or "", 90)
        clean = lambda v, n: "" if gl.has_contact(v) else gl._txt(v, n)
        import urllib.parse as _up
        fu = _up.urlparse(final)
        home = final if fb else f"{fu.scheme}://{fu.netloc}/"
        out = {"name": clean(name, 30), "title": clean(gl._txt(title, 80), 40), "desc": clean(desc, 140), "address": clean(addr, 60), "image": None,
               "url": final[:300], "home": home[:140], "near": None}
        codes = [str(c)[:20] for c in (d.get("dev") or [])[:12]] if isinstance(d.get("dev"), list) else []
        out["near"] = nearest_place(out["name"] or out["title"], codes)
        img = m.get("og:image") or m.get("twitter:image") or ""
        if img:
            import urllib.parse
            try:
                data, ct, _ = _fetch(urllib.parse.urljoin(final, img), 3_000_000, ua)
                mime = _sniff(data)
                if mime and len(data) > 3000:
                    out["image"] = f"data:{mime};base64," + base64.b64encode(data).decode()
            except Exception:
                pass
        if not (out["name"] or out["title"] or out["image"]):
            return err("Không đọc được thông tin từ link này (trang có thể yêu cầu đăng nhập). Hãy thử website của quán hoặc dùng mục Ảnh của bạn")
        return jsonify(ok=True, **out)

    # ------------------------------------------------------------------ bằng chứng phát & báo cáo
    _proof_seen = {}

    @app.route("/api/public/go/proof", methods=["POST"], endpoint=f"mod_{KEY}_go_proof")
    def proof():
        """Trình phát gửi một dòng mỗi lần nội dung hiển thị. event_id do trình phát sinh nên gửi lại không bị tính đôi."""
        if request.content_length and request.content_length > 2000:
            return Response(status=413)
        d = request.get_json(silent=True) or {}
        try:
            cid = int(d.get("cid"))
        except (TypeError, ValueError):
            return err("Thiếu mã chiến dịch")
        ev = str(d.get("event") or "")[:60]
        dev = str(d.get("dev") or "")[:20]
        if not re.fullmatch(r"[A-Za-z0-9:_.-]{6,60}", ev):
            return err("Mã sự kiện không hợp lệ")
        now_t = datetime.now(timezone.utc).timestamp()
        if len(_proof_seen) > 5000:
            _proof_seen.clear()
        if _proof_seen.get(ev):
            return jsonify(ok=True, dup=True)
        _proof_seen[ev] = now_t
        try:
            with tx() as cur:
                cur.execute("SELECT target_devices, status FROM partner.campaigns WHERE id=%s AND kind='go'", (cid,))
                r = cur.fetchone()
                if not r or r[1] not in ("scheduled", "live"):
                    return err("Chiến dịch không đang phát", 404)
                if dev not in r[0]:
                    dev = r[0][0] if len(r[0]) == 1 else "unknown"
                dur_ms = int(gl._num(d.get("ms"), 0, 600000, 0))
                cur.execute("INSERT INTO partner.play_logs(event_id, campaign_id, device_code, played_at, duration_ms) VALUES (%s,%s,%s,now(),%s) "
                            "ON CONFLICT (event_id) DO NOTHING", (f"go:{cid}:{ev}", cid, dev, dur_ms))
        except Exception:
            return Response(status=503)
        return jsonify(ok=True)

    def report_for(cur, cid, acct):
        """Báo cáo một chiến dịch: lượt phát thực (kiosk gửi về) so với kế hoạch, theo ngày và theo màn hình, chi phí."""
        items = list_view(cur, "c.id=%s AND c.account_id=%s", (cid, acct))
        if not items:
            return None
        c = items[0]
        cur.execute("SELECT plays_est, bid_tier FROM partner.campaigns WHERE id=%s", (cid,))
        est, bid = cur.fetchone()
        cur.execute("SELECT day, device_code, plays, total_ms FROM partner.v_daily_plays WHERE campaign_id=%s ORDER BY day", (cid,))
        by_day, by_dev, total, ms = {}, {}, 0, 0
        for day, dev, n, t in cur.fetchall():
            by_day[str(day)] = by_day.get(str(day), 0) + n
            by_dev[dev] = by_dev.get(dev, 0) + n
            total += n
            ms += t or 0
        # kế hoạch đến hiện tại: mỗi giờ của khung đã trôi qua × lượt/giờ (chỉ để so sánh, không phải số đã phát)
        now_dt = datetime.now(timezone.utc)
        per_hour = gs.PLAYS_PER_HOUR if not c["play_now"] else gs.BID_TIERS[bid][2] * 12 // 1
        due = 0.0
        for sl in c["slots"]:
            a, z = dt(sl["starts_at"]), dt(sl["ends_at"])
            if now_dt > a:
                due += (min(now_dt, z) - a).total_seconds() / 3600 * (per_hour if not c["play_now"] else gs.BID_TIERS[bid][2] * 12)
        due = int(round(due)) if not c["play_now"] else min(est, int(round(due)))
        c["report"] = {"plays_actual": total, "plays_due": due, "plays_est": est, "total_ms": ms, "by_day": by_day, "by_device": by_dev,
                       "spent_vnd": c["order"]["amount_vnd"] if c["order"]["paid_at"] else 0, "bid_tier": bid,
                       "has_proof": total > 0}
        return c

    @app.route("/api/go/campaigns/<int:cid>/report", endpoint=f"mod_{KEY}_go_report")
    @h.partner_required
    def campaign_report(cid):
        try:
            with tx() as cur:
                c = report_for(cur, cid, g.cms_user["id"])
        except Exception as e:
            return h.db_failure("go_report", e)
        if not c:
            return err("Không tìm thấy chiến dịch", 404)
        resp = jsonify(campaign=c)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/api/go/campaigns/<int:cid>/shots", endpoint=f"mod_{KEY}_go_shots")
    @h.partner_required
    def campaign_shots(cid):
        """Bằng chứng phát: ảnh màn hình do app chụp đúng lúc quảng cáo của khách đang hiển thị."""
        try:
            with tx() as cur:
                cur.execute("SELECT target_devices, ad_ids, starts_on, ends_on FROM partner.campaigns WHERE id=%s AND kind='go' AND account_id=%s",
                            (cid, g.cms_user["id"]))
                r = cur.fetchone()
        except Exception as e:
            return h.db_failure("go_shots", e)
        if not r:
            return err("Không tìm thấy chiến dịch", 404)
        devs, ad_ids, d0, d1 = r
        ad_ids = ad_ids if isinstance(ad_ids, list) else json.loads(ad_ids or "[]")
        try:
            import screen_shots
            items = screen_shots.campaign_shots(list(devs or []), ad_ids, d0, d1)
            keep = screen_shots.SHOT_KEEP_DAYS
        except Exception as e:  # noqa
            print(f"  (go shots: đọc kho lỗi: {type(e).__name__}: {str(e)[:200]})")
            return err("Chưa tải được ảnh, thử lại sau", 502)
        devm = device_map([i["device"] for i in items])
        for i in items:
            i["name"] = devm.get(i["device"], {}).get("name", i["device"])
        resp = jsonify(items=items, keep_days=keep)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/api/go/report", endpoint=f"mod_{KEY}_go_report_all")
    @h.partner_required
    def report_all():
        """Tổng hợp mọi chiến dịch của khách: chi tiêu, lượt phát thực/ước tính theo chiến dịch."""
        try:
            with tx() as cur:
                cur.execute("SELECT id FROM partner.campaigns WHERE kind='go' AND account_id=%s ORDER BY created_at DESC LIMIT 50", (g.cms_user["id"],))
                out = [x for x in (report_for(cur, r[0], g.cms_user["id"]) for r in cur.fetchall()) if x]
        except Exception as e:
            return h.db_failure("go_report_all", e)
        tot = {"spent_vnd": sum(x["report"]["spent_vnd"] for x in out), "plays_actual": sum(x["report"]["plays_actual"] for x in out),
               "plays_est": sum(x["report"]["plays_est"] for x in out), "campaigns": len(out)}
        resp = jsonify(items=out, totals=tot)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    # ------------------------------------------------------------------ admin
    @app.route(f"/api/modules/{KEY}/admin/go/campaigns", endpoint=f"mod_{KEY}_go_admin_list")
    @ctx.require("users.manage")
    def admin_list():
        st = request.args.get("status", "in_review")
        where, args = ("TRUE", ()) if st == "all" else ("c.status=%s", (st,))
        try:
            with tx() as cur:
                items = load(cur, where, args)
                ids = [c["id"] for c in items]
                refresh(cur, ids)
                sl = slot_rows(cur, ids)
                devs = device_map([d for c in items for d in c["target_devices"]])
                cur.execute("SELECT account_id, company_name, contact_name, phone, email FROM partner.profiles")
                prof = {r[0]: r[1:] for r in cur.fetchall()}
                cur.execute("SELECT id, account_id FROM partner.campaigns WHERE id = ANY(%s)", (ids,))
                acc = dict(cur.fetchall())
        except Exception as e:
            return h.db_failure("go_admin_list", e)
        out = []
        for c in items:
            v = view(c, sl.get(c["id"], []), devs)
            p = prof.get(acc.get(c["id"]), ("", "", "", ""))
            v["partner"] = {"company": p[0], "contact": p[1], "phone": p[2], "email": p[3]}
            rv = ad_review.latest(f"go:{c['id']}") if ad_review.enabled() else None
            v["ai_review"] = ad_review.pub(rv) if rv else None
            out.append(v)
        try:
            with tx() as cur:
                add_assets(cur, out)
        except Exception as e:
            return h.db_failure("go_admin_assets", e)
        try:  # ý kiến của Ban quản lý toà nhà (Trung tâm điều hành), Xanh24 vẫn là bên duyệt cuối
            import console
            ops = console.opinions([v["id"] for v in out])
            for v in out:
                v["building_opinions"] = ops.get(v["id"], [])
        except Exception as e:
            print(f"    (go: không đọc được ý kiến toà nhà: {type(e).__name__})")
        return jsonify(items=out)

    @app.route(f"/api/modules/{KEY}/admin/go/campaigns/<int:cid>/creative", endpoint=f"mod_{KEY}_go_admin_creative")
    @ctx.require("users.manage")
    def admin_creative(cid):
        try:
            with tx() as cur:
                out = creative(cur, cid, False)
        except Exception as e:
            return h.db_failure("go_admin_creative", e)
        return jsonify(out) if out else err("Không có nội dung", 404)

    @app.route(f"/api/modules/{KEY}/admin/go/campaigns/<int:cid>/review", methods=["POST"], endpoint=f"mod_{KEY}_go_admin_review")
    @ctx.require("users.manage")
    def admin_review(cid):
        d = body()
        decision, note = d.get("decision"), gl._txt(d.get("note"), 300)
        if decision not in ("approve", "reject"):
            return err("Chọn duyệt hoặc từ chối")
        if decision == "reject" and not note:
            return err("Cần ghi lý do từ chối để khách sửa nội dung")
        actor = f"admin:{g.user['username']}"
        try:
            with tx() as cur:
                cur.execute("SELECT c.status AS cst, o.id AS oid, o.status AS ost FROM partner.campaigns c JOIN partner.orders o ON o.id=c.order_id "
                            "WHERE c.id=%s AND c.kind='go' FOR UPDATE OF c, o", (cid,))
                r = cur.fetchone()
                if not r:
                    return err("Không tìm thấy chiến dịch", 404)
                if r[0] != "in_review" or r[2] != "in_review":
                    return err("Chiến dịch không ở trạng thái chờ duyệt", 409)
                if decision == "approve":
                    approve(cur, cid, r[1], r[2], actor, note or "Đã duyệt nội dung")
                else:
                    cur.execute("UPDATE partner.campaigns SET status='rejected', review_note=%s, reviewed_by=%s, reviewed_at=now(), updated_at=now() WHERE id=%s",
                                (note, actor, cid))
                    cur.execute("UPDATE partner.payments SET status='refunded', updated_at=now() WHERE order_id=%s AND status='succeeded'", (r[1],))
                    cur.execute("UPDATE partner.orders SET status='refunded', updated_at=now() WHERE id=%s", (r[1],))
                    cur.execute("UPDATE partner.assets SET status='rejected' WHERE id::text = (SELECT content->>'asset' FROM partner.campaigns WHERE id=%s)", (cid,))
                    h.event(cur, r[1], "in_review", "refunded", actor, f"Từ chối nội dung: {note}. Hoàn tiền 100% về tài khoản đã chuyển")
                    go_notify.campaign_notify(cur, cid, "rejected", note)
        except Exception as e:
            return h.db_failure("go_review", e)
        ctx.audit("partner.go_review", "partner_campaign", str(cid), {"decision": decision})
        try:
            go_mail.flush(tx, 5)
        except Exception:
            pass  # thư còn trong hàng đợi, lần chạy định kỳ sẽ gửi tiếp
        return jsonify(ok=True)

    h.unschedule = unschedule
    go_notify.register(app, ctx, h, refresh)

    # ------------------------------------------------------------------ studio: ảnh gốc + mẫu động (admin)
    SPEC_ENUM = {
        "ratio": ("9/16", "16/9", "1/1", "4/5"), "motion": ("zin", "zout", "panl", "panr", "drift"),
        "layout": ("top", "bottom", "mid", "topleft", "botleft", "ribbon", "frame", "poster"),
        "font": ("mont", "lora", "anton", "fira", "serif", "cond", "script", "brush", "formal", "round"), "fit": ("cover", "contain"),
        "tone": ("light", "dark"), "fx": ("none", "hearts", "sparkle", "snow", "petal", "bokeh", "confetti"),
    }
    TAGS = ("sang", "tinh", "sn", "le", "kt", "food", "fit", "beauty", "sale", "sk")

    def clean_spec(d):
        """Chỉ giữ các trường bộ render biết; chặn nguồn ảnh lạ (chỉ asset:<uuid> hoặc pid:pNN)."""
        if not isinstance(d, dict):
            return None
        src = str(d.get("src") or "")
        m = re.match(r"^(asset:[0-9a-f-]{36}|pid:p\d{2})$", src)
        if not m:
            return None
        out = {"v": 1, "src": src}
        for k, vals in SPEC_ENUM.items():
            v = d.get(k)
            out[k] = v if v in vals else vals[0]
        f = d.get("focus")
        out["focus"] = [round(gl._num(f[0], 0, 1, .5), 3), round(gl._num(f[1], 0, 1, .5), 3)] if isinstance(f, list) and len(f) == 2 else [.5, .5]
        out["accent"] = d.get("accent") if re.match(r"^#[0-9a-fA-F]{6}$", str(d.get("accent") or "")) else "#ff4d8d"
        out["shine"] = bool(d.get("shine"))
        out["dur"] = gl._num(d.get("dur"), 4, 20, 10)
        out["seed"] = int(gl._num(d.get("seed"), 0, 2**31, 1))
        out["size"] = gl._num(d.get("size"), .5, 1.6, 1)
        t = d.get("text") if isinstance(d.get("text"), dict) else {}
        out["text"] = {k: gl._txt(t.get(k), 140) for k in ("title", "sub", "sig")}
        if isinstance(d.get("zone"), str) and d["zone"] in ("top", "mid", "bot"):
            out["zone"] = d["zone"]
        if d.get("mk") is not None:
            out["mk"] = gl._num(d.get("mk"), 0, .3, .13)
        if out["layout"] == "poster":
            po = clean_poster(d.get("poster"))
            if not po:
                out["layout"] = "bottom"
            else:
                out["poster"] = po
        return out

    def _style(s, acc=False):
        if not isinstance(s, dict):
            return None
        o = {"font": s.get("font") if s.get("font") in go_design.FONT_CLASSES else "sans_heavy",
             "color": s.get("color") if re.match(r"^#[0-9a-fA-F]{6}$", str(s.get("color") or "")) else "#ffffff",
             "weight": int(gl._num(s.get("weight"), 0, 900, 0)), "italic": None if s.get("italic") is None else bool(s.get("italic")),
             "upper": bool(s.get("upper"))}
        if not acc:
            b = s.get("box")
            if not (isinstance(b, list) and len(b) == 4):
                return None
            o["box"] = [round(gl._num(b[0], 0, 1, 0), 4), round(gl._num(b[1], 0, 1, 0), 4), round(gl._num(b[2], .005, 1, .1), 4), round(gl._num(b[3], .004, 1, .05), 4)]
            o["track"] = round(gl._num(s.get("track"), 0, .6, 0), 3)
            o["align"] = s.get("align") if s.get("align") in ("left", "center", "right") else "center"
            o["lines"] = int(gl._num(s.get("lines"), 1, 4, 1))
        return o

    def clean_poster(p):
        """spec.poster do studio sinh ra từ 'đọc thiết kế': phong cách chữ của từng ổ chữ (không chứa nội dung của khách)."""
        if not isinstance(p, dict):
            return None
        head, acc = _style(p.get("head")), _style(p.get("acc"), True)
        if not head or not acc:
            return None
        pal = p.get("pal") if isinstance(p.get("pal"), dict) else {}
        hx = lambda v, d: v if re.match(r"^#[0-9a-fA-F]{6}$", str(v or "")) else d
        return {"head": head, "acc": acc, "sub": _style(p.get("sub")), "sig": _style(p.get("sig")),
                "pal": {"bg": hx(pal.get("bg"), "#111111"), "text": hx(pal.get("text"), "#ffffff"), "accent": hx(pal.get("accent"), "#ffc83d")},
                "veil": round(gl._num(p.get("veil"), 0, .6, 0), 3)}

    def src_view(r):
        clean = str(r[11]) if len(r) > 11 and r[11] else None
        return {"id": r[0], "asset": str(r[1]), "url": f"/api/public/go/asset/{r[1]}", "name": r[2], "tag": r[3], "focus": r[4],
                "copy": r[5] or {}, "active": r[6], "w": r[7], "h": r[8], "templates": r[9], "design": (r[10] if len(r) > 10 else None),
                "clean_asset": clean, "clean_url": f"/api/public/go/asset/{clean}" if clean else None, "ai": go_design.configured()}

    def tpl_view(r):
        return {"id": 50000 + r[0], "db_id": r[0], "source_id": r[1], "name": r[2], "tag": r[3], "kw": list(r[4] or []),
                "spec": r[5], "active": r[6], "sort": r[7], "kind": "anim", "ratio": (r[5] or {}).get("ratio", "9/16")}

    @app.route(f"/api/modules/{KEY}/admin/go/sources", methods=["GET"], endpoint=f"mod_{KEY}_go_src_list")
    @ctx.require("users.manage")
    def src_list():
        try:
            with tx() as cur:
                cur.execute("SELECT s.id, s.asset_id, s.name, s.tag, s.focus, s.copy, s.active, a.width, a.height, "
                            "(SELECT count(*) FROM partner.go_templates t WHERE t.source_id=s.id), s.design, s.clean_asset_id "
                            "FROM partner.go_sources s JOIN partner.assets a ON a.id=s.asset_id ORDER BY s.id DESC")
                items = [src_view(r) for r in cur.fetchall()]
        except Exception as e:
            return h.db_failure("go_src_list", e)
        return jsonify(items=items)

    @app.route(f"/api/modules/{KEY}/admin/go/sources", methods=["POST"], endpoint=f"mod_{KEY}_go_src_add")
    @ctx.require("users.manage")
    def src_add():
        if request.content_length and request.content_length > MAX_IMG * 1.5:
            return err("Ảnh quá lớn (tối đa ~900KB sau nén)", 413)
        d = body()
        m = re.match(r"^data:image/[a-z+]+;base64,(.+)$", str(d.get("data") or ""), re.S)
        if not m:
            return err("Cần ảnh dạng data URL")
        try:
            raw = base64.b64decode(m.group(1), validate=False)
        except Exception:
            return err("Không đọc được ảnh")
        mime = _sniff(raw)
        if not mime or not 1000 < len(raw) <= MAX_IMG:
            return err("Ảnh phải là JPEG/PNG/WebP, tối đa 900KB")
        w, hh = int(gl._num(d.get("w"), 16, 6000, 0)), int(gl._num(d.get("h"), 16, 6000, 0))
        if not w or not hh:
            return err("Thiếu kích thước ảnh")
        name = gl._txt(d.get("name"), 80) or "Ảnh gốc"
        tag = d.get("tag") if d.get("tag") in TAGS else "le"
        c = d.get("copy") if isinstance(d.get("copy"), dict) else {}
        copy = {k: gl._txt(c.get(k), 140) for k in ("title", "sub", "sig")}
        f = d.get("focus")
        focus = [round(gl._num(f[0], 0, 1, .5), 3), round(gl._num(f[1], 0, 1, .5), 3)] if isinstance(f, list) and len(f) == 2 else None
        try:
            with tx() as cur:
                cur.execute("INSERT INTO partner.assets(account_id, mime, width, height, data, status) VALUES (0,%s,%s,%s,%s,'approved') RETURNING id",
                            (mime, w, hh, raw))
                aid = cur.fetchone()[0]
                cur.execute("INSERT INTO partner.go_sources(asset_id, name, tag, focus, copy, created_by) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                            (aid, name, tag, json.dumps(focus) if focus else None, json.dumps(copy), f"admin:{g.user['username']}"))
                sid = cur.fetchone()[0]
        except Exception as e:
            return h.db_failure("go_src_add", e)
        ctx.audit("partner.go_source_add", "go_source", str(sid), {"name": name})
        return jsonify(ok=True, id=sid, asset=str(aid), url=f"/api/public/go/asset/{aid}"), 201

    @app.route(f"/api/modules/{KEY}/admin/go/sources/<int:sid>", methods=["PATCH", "DELETE"], endpoint=f"mod_{KEY}_go_src_one")
    @ctx.require("users.manage")
    def src_one(sid):
        try:
            with tx() as cur:
                if request.method == "DELETE":
                    cur.execute("SELECT count(*) FROM partner.go_templates WHERE source_id=%s", (sid,))
                    if cur.fetchone()[0]:
                        return err("Ảnh này còn mẫu đang dùng — xoá mẫu trước (hoặc tắt ảnh để ẩn)", 409)
                    cur.execute("DELETE FROM partner.go_sources WHERE id=%s RETURNING asset_id, clean_asset_id", (sid,))
                    r = cur.fetchone()
                    if not r:
                        return err("Không tìm thấy", 404)
                    cur.execute("DELETE FROM partner.assets WHERE id=ANY(%s::uuid[]) AND account_id=0", ([str(x) for x in r if x],))
                else:
                    d = body()
                    sets, args = [], []
                    if "name" in d:
                        sets.append("name=%s"); args.append(gl._txt(d.get("name"), 80) or "Ảnh gốc")
                    if d.get("tag") in TAGS:
                        sets.append("tag=%s"); args.append(d["tag"])
                    if "active" in d:
                        sets.append("active=%s"); args.append(bool(d["active"]))
                    if isinstance(d.get("copy"), dict):
                        sets.append("copy=%s"); args.append(json.dumps({k: gl._txt(d["copy"].get(k), 140) for k in ("title", "sub", "sig")}))
                    if "focus" in d:
                        f = d.get("focus")
                        ok = isinstance(f, list) and len(f) == 2
                        sets.append("focus=%s"); args.append(json.dumps([round(gl._num(f[0], 0, 1, .5), 3), round(gl._num(f[1], 0, 1, .5), 3)]) if ok else None)
                    if "design" in d:
                        dz = go_design.sanitize(d.get("design"), 1) if d.get("design") else None
                        sets.append("design=%s"); args.append(json.dumps(dz) if dz else None)
                    if d.get("clean_asset", 0) is None:
                        sets.append("clean_asset_id=NULL")
                    if not sets:
                        return err("Không có gì để sửa")
                    cur.execute(f"UPDATE partner.go_sources SET {', '.join(sets)} WHERE id=%s", (*args, sid))
                    if not cur.rowcount:
                        return err("Không tìm thấy", 404)
        except Exception as e:
            return h.db_failure("go_src_one", e)
        return jsonify(ok=True)

    @app.route(f"/api/modules/{KEY}/admin/go/sources/<int:sid>/read", methods=["POST"], endpoint=f"mod_{KEY}_go_src_read")
    @ctx.require("users.manage")
    def src_read(sid):
        """Đọc thiết kế bằng AI: nhận ra từng khối chữ + kiểu chữ + màu + vị trí; lưu vào go_sources.design."""
        if not go_design.configured():
            return err("Chưa cấu hình ANTHROPIC_API_KEY trên máy chủ — hãy khoanh vùng chữ bằng tay hoặc thêm khoá rồi thử lại", 503, code="no_ai_key")
        try:
            with tx() as cur:
                cur.execute("SELECT a.mime, a.data FROM partner.go_sources s JOIN partner.assets a ON a.id=s.asset_id WHERE s.id=%s", (sid,))
                r = cur.fetchone()
        except Exception as e:
            return h.db_failure("go_src_read", e)
        if not r:
            return err("Không tìm thấy", 404)
        rep = {}
        try:
            dz = go_design.read(bytes(r[1]), r[0], report=rep)
        except go_design.AIError as e:
            ctx.audit("partner.go_source_read_failed", "go_source", str(sid), _read_stats(rep, str(e)))
            return err(str(e), 502, code="ai_failed")
        try:
            with tx() as cur:
                cur.execute("UPDATE partner.go_sources SET design=%s WHERE id=%s", (json.dumps(dz), sid))
        except Exception as e:
            return h.db_failure("go_src_read_save", e)
        stats = _read_stats(rep)
        ctx.audit("partner.go_source_read", "go_source", str(sid), {"blocks": len(dz["blocks"]), **stats})
        return jsonify(ok=True, design=dz, read_stats=stats)

    @app.route(f"/api/modules/{KEY}/admin/go/sources/<int:sid>/clean", methods=["PUT"], endpoint=f"mod_{KEY}_go_src_clean")
    @ctx.require("users.manage")
    def src_clean(sid):
        """Nhận bản ảnh đã xoá chữ cũ (studio vá ở trình duyệt) + thiết kế đã chỉnh; ảnh gốc giữ nguyên."""
        if request.content_length and request.content_length > MAX_IMG * 1.5:
            return err("Ảnh quá lớn (tối đa ~900KB sau nén)", 413)
        d = body()
        m = re.match(r"^data:image/[a-z+]+;base64,(.+)$", str(d.get("data") or ""), re.S)
        if not m:
            return err("Cần ảnh dạng data URL")
        try:
            raw = base64.b64decode(m.group(1), validate=False)
        except Exception:
            return err("Không đọc được ảnh")
        mime = _sniff(raw)
        if not mime or not 1000 < len(raw) <= MAX_IMG:
            return err("Ảnh phải là JPEG/PNG/WebP, tối đa 900KB")
        w, hh = int(gl._num(d.get("w"), 16, 6000, 0)), int(gl._num(d.get("h"), 16, 6000, 0))
        if not w or not hh:
            return err("Thiếu kích thước ảnh")
        dz = go_design.sanitize(d.get("design"), 1) if d.get("design") else None
        try:
            with tx() as cur:
                cur.execute("SELECT clean_asset_id FROM partner.go_sources WHERE id=%s FOR UPDATE", (sid,))
                r = cur.fetchone()
                if not r:
                    return err("Không tìm thấy", 404)
                old = r[0]
                cur.execute("INSERT INTO partner.assets(account_id, mime, width, height, data, status) VALUES (0,%s,%s,%s,%s,'approved') RETURNING id", (mime, w, hh, raw))
                aid = cur.fetchone()[0]
                cur.execute("UPDATE partner.go_sources SET clean_asset_id=%s, design=COALESCE(%s::jsonb, design) WHERE id=%s", (aid, json.dumps(dz) if dz else None, sid))
                if old:  # bản cũ chỉ xoá khi chưa mẫu nào dùng
                    cur.execute("DELETE FROM partner.assets WHERE id=%s AND account_id=0 AND NOT EXISTS (SELECT 1 FROM partner.go_templates WHERE spec->>'src'=%s)", (old, f"asset:{old}"))
        except Exception as e:
            return h.db_failure("go_src_clean", e)
        ctx.audit("partner.go_source_clean", "go_source", str(sid), {})
        return jsonify(ok=True, asset=str(aid), url=f"/api/public/go/asset/{aid}"), 201

    TPL_COLS = "id, source_id, name, tag, kw, spec, active, sort"

    @app.route(f"/api/modules/{KEY}/admin/go/templates", methods=["GET"], endpoint=f"mod_{KEY}_go_tpl_list")
    @ctx.require("users.manage")
    def tpl_list():
        try:
            with tx() as cur:
                cur.execute(f"SELECT {TPL_COLS} FROM partner.go_templates ORDER BY sort, id DESC")
                items = [tpl_view(r) for r in cur.fetchall()]
        except Exception as e:
            return h.db_failure("go_tpl_list", e)
        return jsonify(items=items)

    @app.route(f"/api/modules/{KEY}/admin/go/templates", methods=["POST"], endpoint=f"mod_{KEY}_go_tpl_add")
    @ctx.require("users.manage")
    def tpl_add():
        d = body()
        lst = d.get("items") if isinstance(d.get("items"), list) else []
        if not 0 < len(lst) <= 12:
            return err("Gửi 1–12 mẫu mỗi lần")
        sid = d.get("source_id")
        sid = int(sid) if isinstance(sid, (int, float)) and sid > 0 else None
        made = []
        try:
            with tx() as cur:
                for it in lst:
                    spec = clean_spec(it.get("spec"))
                    if not spec:
                        return err("Mẫu không hợp lệ (nguồn ảnh hoặc cấu hình)")
                    tag = it.get("tag") if it.get("tag") in TAGS else "le"
                    kw = [gl._txt(x, 40) for x in (it.get("kw") or [])[:12] if isinstance(x, str)]
                    cur.execute("INSERT INTO partner.go_templates(source_id, name, tag, kw, spec, created_by) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                                (sid, gl._txt(it.get("name"), 90) or "Mẫu động", tag, kw, json.dumps(spec), f"admin:{g.user['username']}"))
                    made.append(50000 + cur.fetchone()[0])
        except Exception as e:
            return h.db_failure("go_tpl_add", e)
        ctx.audit("partner.go_template_add", "go_template", ",".join(map(str, made)), {"n": len(made)})
        return jsonify(ok=True, ids=made), 201

    @app.route(f"/api/modules/{KEY}/admin/go/templates/<int:tid>", methods=["PATCH", "DELETE"], endpoint=f"mod_{KEY}_go_tpl_one")
    @ctx.require("users.manage")
    def tpl_one(tid):
        tid = tid - 50000 if tid >= 50000 else tid
        try:
            with tx() as cur:
                if request.method == "DELETE":
                    cur.execute("DELETE FROM partner.go_templates WHERE id=%s", (tid,))
                else:
                    d = body()
                    sets, args = [], []
                    if "active" in d:
                        sets.append("active=%s"); args.append(bool(d["active"]))
                    if "name" in d:
                        sets.append("name=%s"); args.append(gl._txt(d.get("name"), 90) or "Mẫu động")
                    if d.get("tag") in TAGS:
                        sets.append("tag=%s"); args.append(d["tag"])
                    if "sort" in d:
                        sets.append("sort=%s"); args.append(int(gl._num(d.get("sort"), -9999, 9999, 0)))
                    if "spec" in d:
                        sp = clean_spec(d["spec"])
                        if not sp:
                            return err("Cấu hình mẫu không hợp lệ")
                        sets.append("spec=%s"); args.append(json.dumps(sp))
                    if not sets:
                        return err("Không có gì để sửa")
                    cur.execute(f"UPDATE partner.go_templates SET {', '.join(sets)} WHERE id=%s", (*args, tid))
                if not cur.rowcount:
                    return err("Không tìm thấy", 404)
        except Exception as e:
            return h.db_failure("go_tpl_one", e)
        return jsonify(ok=True)

    @app.route("/api/public/go/templates", endpoint=f"mod_{KEY}_go_tpl_public")
    def tpl_public():
        try:
            with tx() as cur:
                cur.execute(f"SELECT {TPL_COLS} FROM partner.go_templates ORDER BY active DESC, sort, id DESC LIMIT 600")
                items = [tpl_view(r) for r in cur.fetchall()]
        except Exception:
            return jsonify(items=[])
        resp = jsonify(items=items)
        resp.headers["Cache-Control"] = "public, max-age=60"
        return resp


    # ------------------------------------------------------------------ trang web
    def page(name):
        resp = send_from_directory(web_dir, name)
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Robots-Tag"] = "noindex"
        return resp

    @app.route("/go/app", endpoint=f"mod_{KEY}_go_page_app")
    @app.route("/go/app/", endpoint=f"mod_{KEY}_go_page_app2")
    def page_app():
        # Cổng đặt quảng cáo đã gộp vào /partner; giữ link cũ (kèm ?screen=...)
        qs = request.query_string.decode()
        return redirect("/partner/" + ("?" + qs if qs else ""), 302)

    @app.route("/go/play/<int:cid>", endpoint=f"mod_{KEY}_go_page_play")
    def page_play(cid):
        return page("app.html")

    @app.route("/go/review", endpoint=f"mod_{KEY}_go_page_review")
    @app.route("/go/review/", endpoint=f"mod_{KEY}_go_page_review2")
    def page_review():
        # Duyệt quảng cáo đối tác đã gộp vào /admin → Lịch phát & Báo cáo; giữ địa chỉ cũ để link/bookmark vẫn chạy
        return redirect("/admin/#/plays/review", 302)

    @app.route("/go/studio", endpoint=f"mod_{KEY}_go_page_studio")
    @app.route("/go/studio/", endpoint=f"mod_{KEY}_go_page_studio2")
    def page_studio():
        return page("studio.html")

    @app.route("/go/render.js", endpoint=f"mod_{KEY}_go_render_js")
    def go_render_js():
        resp = send_from_directory(web_dir, "render.js")
        resp.headers["Cache-Control"] = "public, max-age=300"
        return resp

    @app.route("/go/clean.js", endpoint=f"mod_{KEY}_go_clean_js")
    def go_clean_js():
        resp = send_from_directory(web_dir, "clean.js")
        resp.headers["Cache-Control"] = "public, max-age=300"
        return resp

    @app.route("/go/fonts-poster.css", endpoint=f"mod_{KEY}_go_fonts_poster_css")
    def go_fonts_poster_css():
        resp = send_from_directory(web_dir, "fonts-poster.css")
        resp.headers["Cache-Control"] = "public, max-age=86400"
        return resp

    @app.route("/go/fonts.css", endpoint=f"mod_{KEY}_go_fonts_css")
    def go_fonts_css():
        resp = send_from_directory(web_dir, "fonts.css")
        resp.headers["Cache-Control"] = "public, max-age=86400"
        return resp
