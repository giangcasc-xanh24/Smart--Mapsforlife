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

import go_logic as gl
import partner_logic as pl
from db import ex as main_ex, now as main_now, q as main_q

KEY = "partner"
MAX_IMG = 900_000
PLAYER_PRIORITY_NOW, PLAYER_PRIORITY = 90, 50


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
        play_now = d.get("date") == "now"
        screens = d.get("screens")
        if not isinstance(screens, list) or not 1 <= len(screens) <= gl.MAX_SCREENS or not all(isinstance(x, str) for x in screens):
            return err("Chọn từ 1 đến 21 màn hình")
        screens = sorted(set(screens))
        known = {r["code"] for r in main_q("SELECT code FROM devices WHERE active=1 AND code LIKE 'CG-%'")}
        if any(s not in known for s in screens):
            return err("Có màn hình không tồn tại hoặc đã tắt")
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
        dur = 30 if play_now else int(d.get("dur") or 0)
        days = 1 if play_now else int(d.get("days") or 0)
        if dur not in gl.DURS or not 1 <= days <= gl.MAX_DAYS:
            return err("Thời lượng hoặc số ngày không hợp lệ")
        slot_keys = [] if play_now else [k for k in gl.SLOTS if k in (d.get("slots") or [])]
        if not play_now and not slot_keys:
            return err("Chọn ít nhất một khung giờ")
        if play_now:
            first = now_dt.astimezone(gl.ICT).date()
        else:
            first = gl.start_day(d.get("start"), now_dt)
            if not first:
                return err("Ngày bắt đầu không hợp lệ (từ hôm nay đến 60 ngày tới)")
            if not gl.windows(first, days, slot_keys, now_dt):
                return err("Các khung giờ đã chọn đã qua, hãy chọn ngày hoặc khung giờ khác")
        _, amount, _ = gl.price(len(screens), play_now, dur, len(slot_keys), days)
        content["start"] = first.isoformat()
        name = gl._txt(d.get("name"), 80) or content["a"]
        try:
            with tx() as cur:
                pid = go_pkg(cur)
                if not pid:
                    return err("Hệ thống chưa sẵn sàng (thiếu gói Go!)", 503)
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
                            (g.cms_user["id"], pid, amount, "Xanh24 Go!", code))
                oid = cur.fetchone()[0]
                h.event(cur, oid, None, "pending_payment", f"partner:{g.cms_user['id']}", f"Tạo chiến dịch Go! {len(screens)} màn hình")
                last = first + timedelta(days=days - 1)
                cur.execute("INSERT INTO partner.campaigns(order_id, name, starts_on, ends_on, target_devices, status, kind, account_id, mode, "
                            "play_now, dur_sec, slot_keys, content) VALUES (%s,%s,%s,%s,%s,'draft','go',%s,%s,%s,%s,%s,%s::jsonb) RETURNING id",
                            (oid, name, first, last, screens, g.cms_user["id"], mode, play_now, dur, slot_keys, json.dumps(content)))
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
        cur.execute("SELECT status, play_now, dur_sec, slot_keys, starts_on, ends_on, target_devices, ad_ids, name FROM partner.campaigns "
                    "WHERE id=%s FOR UPDATE", (cid,))
        st, play_now, dur, slot_keys, d0, d1, devs, ad_ids, name = cur.fetchone()
        if ad_ids:
            return
        now_dt = datetime.now(timezone.utc)
        if play_now:
            wins = [(now_dt, now_dt + timedelta(seconds=gl.NOW_WINDOW_SEC))]
        else:
            wins = gl.windows(d0, (d1 - d0).days + 1, slot_keys, now_dt)
            wins = [(max(s, now_dt), e) for s, e in wins]
        ids = []
        for s, e in wins:
            for dev in devs:
                cur.execute("INSERT INTO partner.campaign_slots(campaign_id, device_code, starts_at, ends_at) VALUES (%s,%s,%s,%s) "
                            "ON CONFLICT DO NOTHING", (cid, dev, s, e))
            ids.append(main_ex(
                "INSERT INTO ads(title,media_type,media_url,html,duration_sec,start_at,end_at,priority,target_devices,target_wards,status,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (f"Go! #{cid} {name}"[:120], "url", f"{os.environ.get('XANH24_PUBLIC_URL', '').strip().rstrip('/')}/go/play/{cid}", "", dur, int(s.timestamp()), int(e.timestamp()),
                 PLAYER_PRIORITY_NOW if play_now else PLAYER_PRIORITY, json.dumps(devs), "[]", "published", main_now(), main_now())))
        try:
            cur.execute("UPDATE partner.campaigns SET ad_ids=%s::jsonb, updated_at=now() WHERE id=%s", (json.dumps(ids), cid))
        except Exception:
            for aid in ids:  # không để quảng cáo mồ côi ở CSDL chính
                main_ex("UPDATE ads SET status='archived' WHERE id=?", (aid,))
            raise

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

    def creative(cur, cid, public):
        cur.execute("SELECT status, content, dur_sec FROM partner.campaigns WHERE id=%s AND kind='go'", (cid,))
        r = cur.fetchone()
        if not r or (public and r[0] not in ("scheduled", "live", "approved")):
            return None
        c = dict(r[1] or {})
        out = {"id": cid, "tid": c.get("tid"), "dur_sec": r[2], "art": {k: c[k] for k in (
            "a", "b", "h", "sub", "font", "color", "size", "fx", "blink", "pcol", "lay") if k in c}, "tpl": None, "photo": None}
        if c.get("utpl") and c.get("asset"):
            cur.execute("SELECT width, height FROM partner.assets WHERE id=%s", (uuid.UUID(c["asset"]),))
            wh = cur.fetchone()
            if wh:
                out["tpl"] = dict(c["utpl"], id=10_000_000 + cid, kind="photo", pid=f"c{cid}", user=True)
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
            out.append(v)
        try:
            with tx() as cur:
                add_assets(cur, out)
        except Exception as e:
            return h.db_failure("go_admin_assets", e)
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
        except Exception as e:
            return h.db_failure("go_review", e)
        ctx.audit("partner.go_review", "partner_campaign", str(cid), {"decision": decision})
        return jsonify(ok=True)

    h.unschedule = unschedule

    # ------------------------------------------------------------------ studio: ảnh gốc + mẫu động (admin)
    SPEC_ENUM = {
        "ratio": ("9/16", "16/9", "1/1", "4/5"), "motion": ("zin", "zout", "panl", "panr", "drift"),
        "layout": ("top", "bottom", "mid", "topleft", "botleft", "ribbon", "frame"), "font": ("mont", "lora", "anton", "fira"),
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
        return out

    def src_view(r):
        return {"id": r[0], "asset": str(r[1]), "url": f"/api/public/go/asset/{r[1]}", "name": r[2], "tag": r[3], "focus": r[4],
                "copy": r[5] or {}, "active": r[6], "w": r[7], "h": r[8], "templates": r[9]}

    def tpl_view(r):
        return {"id": 50000 + r[0], "db_id": r[0], "source_id": r[1], "name": r[2], "tag": r[3], "kw": list(r[4] or []),
                "spec": r[5], "active": r[6], "sort": r[7], "kind": "anim", "ratio": (r[5] or {}).get("ratio", "9/16")}

    @app.route(f"/api/modules/{KEY}/admin/go/sources", methods=["GET"], endpoint=f"mod_{KEY}_go_src_list")
    @ctx.require("users.manage")
    def src_list():
        try:
            with tx() as cur:
                cur.execute("SELECT s.id, s.asset_id, s.name, s.tag, s.focus, s.copy, s.active, a.width, a.height, "
                            "(SELECT count(*) FROM partner.go_templates t WHERE t.source_id=s.id) "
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
                    cur.execute("DELETE FROM partner.go_sources WHERE id=%s RETURNING asset_id", (sid,))
                    r = cur.fetchone()
                    if not r:
                        return err("Không tìm thấy", 404)
                    cur.execute("DELETE FROM partner.assets WHERE id=%s AND account_id=0", (r[0],))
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
                    if not sets:
                        return err("Không có gì để sửa")
                    cur.execute(f"UPDATE partner.go_sources SET {', '.join(sets)} WHERE id=%s", (*args, sid))
                    if not cur.rowcount:
                        return err("Không tìm thấy", 404)
        except Exception as e:
            return h.db_failure("go_src_one", e)
        return jsonify(ok=True)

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
        return page("admin.html")

    @app.route("/go/studio", endpoint=f"mod_{KEY}_go_page_studio")
    @app.route("/go/studio/", endpoint=f"mod_{KEY}_go_page_studio2")
    def page_studio():
        return page("studio.html")

    @app.route("/go/render.js", endpoint=f"mod_{KEY}_go_render_js")
    def go_render_js():
        resp = send_from_directory(web_dir, "render.js")
        resp.headers["Cache-Control"] = "public, max-age=300"
        return resp

    @app.route("/go/fonts.css", endpoint=f"mod_{KEY}_go_fonts_css")
    def go_fonts_css():
        resp = send_from_directory(web_dir, "fonts.css")
        resp.headers["Cache-Control"] = "public, max-age=86400"
        return resp
