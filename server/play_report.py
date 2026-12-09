"""Lịch phát & Báo cáo (quản trị): nhật ký lượt phát từ app (dv_plays, có chữ ký) và lịch phát theo từng màn.

- GET /api/admin/plays            tổng hợp + nhật ký lượt phát theo khoảng thời gian, màn, quảng cáo (?format=csv để tải về)
- GET /api/admin/schedule         quảng cáo nào phát trên màn nào, từ khi nào đến khi nào (cùng luật lọc với danh sách phát)
Không tạo bảng mới: chỉ đọc ads, devices và dv_plays (dv_plays có khi bật XANH24_DEVICE_V1).
"""
import csv
import io
import json
from datetime import datetime, timedelta, timezone

from flask import Blueprint, Response, jsonify, request

from auth import require
from db import now, q

play_report = Blueprint("play_report", __name__)
VN = timezone(timedelta(hours=7))
MAX_RANGE_DAYS = 92
LOG_LIMIT = 1000


def _day(ts):
    return datetime.fromtimestamp(int(ts), VN).strftime("%Y-%m-%d")


def _parse_day(s, end=False):
    try:
        d = datetime.strptime(str(s or "")[:10], "%Y-%m-%d").replace(tzinfo=VN)
    except ValueError:
        return None
    return int((d + timedelta(days=1)).timestamp()) - 1 if end else int(d.timestamp())


def _has_plays():
    try:
        q("SELECT 1 FROM dv_plays LIMIT 1")
        return True
    except Exception:
        return False


def _sb_codes():
    try:
        import sb
        return {s["code"] for b in sb.buildings().values() for s in b.get("screens") or [] if s.get("code")}
    except Exception:
        return set()


def _ad_kind(r):
    url = r["media_url"] or ""
    if "/go/play/" in url:
        return "partner"
    return "internal"


@play_report.route("/api/admin/plays")
@require("stats.read")
def plays():
    t = now()
    start = _parse_day(request.args.get("from")) or (_parse_day(_day(t)) - 6 * 86400)
    end = _parse_day(request.args.get("to"), end=True) or t
    if end < start:
        start, end = end, start
    start = max(start, end - MAX_RANGE_DAYS * 86400)
    dev = (request.args.get("device") or "").strip()[:20]
    try:
        ad = int(request.args.get("ad") or 0)
    except ValueError:
        ad = 0
    if not _has_plays():
        return jsonify(enabled=False, error="Chưa bật nhật ký phát (XANH24_DEVICE_V1)")
    where, args = ["p.started_at BETWEEN ? AND ?"], [start, end]
    if dev:
        where.append("p.device_code=?"); args.append(dev)
    if ad:
        where.append("p.ad_id=?"); args.append(ad)
    rows = q("SELECT p.device_code, p.ad_id, p.campaign_id, p.started_at, p.duration_ms, p.offline, p.received_at, p.event_id "
             f"FROM dv_plays p WHERE {' AND '.join(where)} ORDER BY p.started_at DESC", tuple(args))
    ads = {r["id"]: r for r in q("SELECT id, title, media_type, media_url FROM ads")}
    names = {r["code"]: r["name"] for r in q("SELECT code, name FROM devices")}

    def ad_title(i):
        a = ads.get(i)
        return a["title"] if a else (f"#{i} (đã xoá)" if i else "—")

    if request.args.get("format") == "csv":
        buf = io.StringIO()
        buf.write("﻿")  # Excel đọc đúng tiếng Việt
        w = csv.writer(buf)
        w.writerow(["Thời điểm phát", "Mã màn", "Tên màn", "Mã quảng cáo", "Quảng cáo", "Chiến dịch đối tác", "Thời lượng (giây)", "Ghi khi mất mạng", "Máy chủ nhận lúc"])
        for r in rows:
            w.writerow([datetime.fromtimestamp(r["started_at"], VN).strftime("%Y-%m-%d %H:%M:%S"), r["device_code"], names.get(r["device_code"], ""),
                        r["ad_id"] or "", ad_title(r["ad_id"]), r["campaign_id"] or "", round((r["duration_ms"] or 0) / 1000, 1),
                        "có" if r["offline"] else "", datetime.fromtimestamp(r["received_at"], VN).strftime("%Y-%m-%d %H:%M:%S")])
        fn = f"nhat-ky-phat_{_day(start)}_{_day(end)}{'_' + dev if dev else ''}.csv"
        return Response(buf.getvalue(), mimetype="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename={fn}"})

    by_day, by_dev, by_ad = {}, {}, {}
    total_ms = 0
    for r in rows:
        d = _day(r["started_at"])
        ms = r["duration_ms"] or 0
        total_ms += ms
        by_day[d] = by_day.get(d, 0) + 1
        x = by_dev.setdefault(r["device_code"], {"code": r["device_code"], "name": names.get(r["device_code"], ""), "plays": 0, "ms": 0, "last": 0})
        x["plays"] += 1; x["ms"] += ms; x["last"] = max(x["last"], r["started_at"])
        k = r["ad_id"] or 0
        y = by_ad.setdefault(k, {"ad_id": k, "title": ad_title(k), "kind": _ad_kind(ads[k]) if k in ads else "", "plays": 0, "ms": 0, "devices": set()})
        y["plays"] += 1; y["ms"] += ms; y["devices"].add(r["device_code"])
    days = []
    cur = start
    while cur <= end and len(days) <= MAX_RANGE_DAYS:
        days.append({"day": _day(cur), "plays": by_day.get(_day(cur), 0)})
        cur += 86400
    ad_list = sorted(by_ad.values(), key=lambda v: -v["plays"])
    for v in ad_list:
        v["devices"] = sorted(v["devices"])
    log = [{"at": r["started_at"], "device": r["device_code"], "ad_id": r["ad_id"], "title": ad_title(r["ad_id"]), "campaign_id": r["campaign_id"],
            "ms": r["duration_ms"] or 0, "offline": bool(r["offline"]), "received_at": r["received_at"]} for r in rows[:LOG_LIMIT]]
    return jsonify(enabled=True, start=start, end=end, total=len(rows), total_ms=total_ms, days=days,
                   by_device=sorted(by_dev.values(), key=lambda v: -v["plays"]), by_ad=ad_list, log=log, log_truncated=len(rows) > LOG_LIMIT)


@play_report.route("/api/admin/schedule")
@require("poi.read")
def schedule():
    """Lịch phát: với mỗi màn, các quảng cáo (nội bộ + đối tác) đã duyệt hoặc chờ duyệt, kèm khung thời gian hiệu lực."""
    t = now()
    sb_codes = _sb_codes()
    devices = [dict(r) for r in q("SELECT code, name, ward_slug, address, active FROM devices ORDER BY code")]
    ads = q("SELECT id, title, media_type, media_url, duration_sec, start_at, end_at, priority, target_devices, target_wards, status "
            "FROM ads WHERE status IN ('published','pending') AND (end_at IS NULL OR end_at=0 OR end_at>?) ORDER BY priority DESC, id", (t - 86400,))
    plays24 = {}
    if _has_plays():
        plays24 = {(r["device_code"], r["ad_id"]): r["n"] for r in
                   q("SELECT device_code, ad_id, COUNT(*) AS n FROM dv_plays WHERE started_at>? GROUP BY device_code, ad_id", (t - 86400,))}
    out = []
    for dv in devices:
        items = []
        for r in ads:
            td = json.loads(r["target_devices"] or "[]")
            tw = json.loads(r["target_wards"] or "[]")
            if td and dv["code"] not in td:
                continue
            if dv["code"] in sb_codes and not td:
                continue  # màn toà nhà chỉ phát quảng cáo đặt riêng cho màn
            if tw and dv["ward_slug"] not in tw:
                continue
            items.append({"id": r["id"], "title": r["title"], "kind": _ad_kind(r), "media_type": r["media_type"], "duration_sec": r["duration_sec"],
                          "start_at": r["start_at"] or None, "end_at": r["end_at"] or None, "priority": r["priority"] or 0, "status": r["status"],
                          "targeted": bool(td), "plays_24h": plays24.get((dv["code"], r["id"]), 0),
                          "live": r["status"] == "published" and (not r["start_at"] or r["start_at"] <= t) and (not r["end_at"] or r["end_at"] > t)})
        dv["building"] = dv["code"] in sb_codes
        dv["active"] = bool(dv["active"])
        dv["items"] = items
        out.append(dv)
    return jsonify(server_time=t, devices=out)
