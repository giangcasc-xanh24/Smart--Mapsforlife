"""KPI xưởng game: hôm sau phải tốt hơn hôm trước 100% (Giang 26/12/2026), và mỗi tuần 3 game hoàn thiện.

"Tốt hơn 100%" được tính cho từng loại số:
- up  : số không có trần (người chơi, phút chơi, Xu): mục tiêu = gấp đôi hôm trước.
- cap : điểm và tỷ lệ có trần 100: không thể gấp đôi mãi, nên phần còn thiếu tới 100 phải giảm một nửa (80 → 90 → 95).
- plan: làm đủ kế hoạch ngày (50 kịch bản, 5 game).
Mục tiêu là +100%, mức tối thiểu là +50% (Giang 26/12/2026, lời thứ hai): dưới 50% là ngày không đạt, ngày sau chạy chế độ siết.
Mỗi ngày một con số chung: `better` = trung bình nhân có trọng số của mức cải thiện từng trụ cột so với hôm trước, tính ra %. Đồ hoạ và độ mượt nặng nhất,
rồi tới rút kinh nghiệm; riêng đồ hoạ cũng phải tự đạt mức tối thiểu, không được lấy số khác bù. Điểm từ 95 trở lên coi như đã đạt trần.
KPI thấp nhất tự biến thành lệnh trong đề bài của AI ngày hôm sau; 5 kịch bản đầu bảng chưa hơn hôm trước thì AI phải nghĩ thêm.
Lưu ở game_meta kpi:<ngày>, không cần bảng riêng.
"""
import json
import math
from datetime import datetime, timedelta

from flask import Blueprint, jsonify

import game_studio as S
from auth import require
from db import now, q

gkpi = Blueprint("game_kpi", __name__)
# khoá, tên, mô tả, trọng số trong điểm chung (cộng đúng 100), sức nặng khi tính tốt hơn bao nhiêu
PILLARS = [("art", "Đồ hoạ và độ mượt", "hình chỉn chu, chuyển động không giật", 35, 3), ("learn", "Rút kinh nghiệm", "làm theo bài học, ít phải sửa", 15, 2), ("idea", "Kịch bản", "đủ số, điểm cao, đa dạng", 15, 1),
           ("make", "Làm game", "ra đủ game mỗi ngày", 10, 1), ("play", "Người chơi", "đông, chơi lâu, quay lại", 15, 1), ("xu", "Xu", "người chơi thấy đáng để tiêu", 10, 1)]
FULL = 95
# khoá, trụ cột, tên, đơn vị, kiểu, mức khởi điểm
KPIS = [("look", "art", "Điểm hình của game mới", "", "cap", 72), ("neat", "art", "Độ chỉn chu: bố cục, chữ, đồng bộ", "", "cap", 72), ("smooth", "art", "Độ mượt trên máy yếu giả lập", "", "cap", 75),
        ("kept", "learn", "Bài học được làm theo", "%", "cap", 80), ("pass1", "learn", "Game đạt ngay lần chơi thử đầu", "%", "cap", 40),
        ("ideas", "idea", "Kịch bản đã nghĩ và chấm", "", "plan", 0), ("top", "idea", "Điểm trung bình 5 kịch bản được chọn", "", "cap", 70), ("avg", "idea", "Điểm trung bình cả ngày", "", "cap", 60),
        ("hook", "idea", "Độ cuốn hút của 5 kịch bản", "", "cap", 70), ("xuidea", "idea", "Khả năng tiêu Xu của 5 kịch bản", "", "cap", 65), ("mix", "idea", "Kiểu chơi khác nhau trong ngày", "%", "cap", 60),
        ("made", "make", "Game mới vào Game test", "", "plan", 0),
        ("players", "play", "Người chơi", "", "up", 20), ("minutes", "play", "Tổng phút chơi", "phút", "up", 100), ("stay", "play", "Phút chơi mỗi người", "phút", "up", 5), ("back", "play", "Người chơi quay lại", "", "up", 5),
        ("xu", "xu", "Xu tiêu trong game", "Xu", "up", 100), ("payers", "xu", "Người có tiêu Xu", "", "up", 3)]
ART_KEYS = ("look", "neat", "smooth")
PLAY = {"players", "minutes", "stay", "back", "xu", "payers"}      # chỉ tính khi đã có game ra mắt
DO = {
    "top": "Kịch bản đầu bảng chưa vượt hôm qua: mỗi ý phải có một điều chưa từng thấy trong game Việt, bỏ các ý chỉ thay hình.",
    "avg": "Quá nhiều ý lấp chỗ: trước khi viết tự hỏi người chơi có mở lại vào ngày mai không, không thì bỏ.",
    "hook": "Chưa đủ cuốn: mỗi ván kết thúc phải để lại một mục tiêu gần (thiếu một sao, sắp mở món mới, suýt thắng).",
    "xuidea": "Vật phẩm chưa đáng Xu: tả rõ khoảnh khắc người chơi bí và món đồ giải đúng chỗ bí đó, thấy tác dụng ngay.",
    "mix": "Các ý còn trùng kiểu chơi: hôm nay phải phủ ít nhất 15 kiểu chơi khác nhau.",
    "pass1": "Mã hay lỗi: viết đơn giản, tự giải thử đề trước khi giao, bot chỉ đi nước chắc chắn hợp lệ.",
    "look": "Hình chưa đẹp: đồ vật to từ 90 điểm ảnh, có nền panel sáng phía sau, chừa khoảng thở, không để đồ chồng lên nhau.",
    "neat": "Chưa chỉn chu: mọi món nằm trên lưới đều nhau, lề trái bằng lề phải, chữ không chạm mép panel, cùng loại thì cùng cỡ.",
    "smooth": "Chưa mượt: dưới 120 lần vẽ ảnh mỗi khung, không tạo mảng hay đối tượng mới trong draw(), mọi di chuyển qua G.tween 0,15 đến 0,45 giây.",
    "kept": "Bài học cũ bị bỏ qua: trước khi viết mã, ghi một dòng chú thích cho từng bài học, nói rõ sẽ làm theo ở chỗ nào.",
    "players": "Ít người chơi: chọn đề tài ai cũng nhận ra trong 3 giây, tên game gợi đúng việc quen thuộc.",
    "minutes": "Chơi chưa lâu: ván ngắn hơn, vào ván kế ngay, mỗi 5 ván có điều mới.", "stay": "Người chơi bỏ sớm: ván 1 và 2 phải dễ hơn, có phần thưởng ngay trong 20 giây đầu.",
    "back": "Ít người quay lại: thêm lý do cho ngày mai (chuỗi ngày, thử thách của ngày).", "xu": "Ít Xu: đặt lúc cần vật phẩm vào giữa ván khi người chơi đã bỏ công, giá thấp, hiệu quả thấy rõ.",
    "payers": "Ít người thử mua: lượt tặng đầu tiên phải cho thấy món đồ hữu ích thật.",
}


def bounds(day):
    a = datetime.fromisoformat(day).replace(tzinfo=S.ICT)
    return int(a.timestamp()), int((a + timedelta(days=1)).timestamp())


def rec(day):
    return S._jl(S.meta("kpi:" + day), {})


def _avg(xs):
    xs = [x for x in xs if isinstance(x, (int, float)) and x > 0]
    return round(sum(xs) / len(xs), 1) if xs else None


def week_of(day):
    d = datetime.fromisoformat(day)
    a = (d - timedelta(days=d.weekday())).date().isoformat()
    return a, S.day_add(a, 7)


def measure(day):
    a, b = bounds(day)
    m = {}
    sc = q("SELECT mech, score, scores, status FROM game_scripts WHERE day=? AND score>0", (day,))
    top = [S._jl(r["scores"], {}) for r in sc if r["status"] == "picked"]
    m["ideas"] = len(sc)
    m["avg"], m["top"] = _avg([r["score"] for r in sc]), _avg([r["score"] for r in sc if r["status"] == "picked"])
    m["hook"], m["xuidea"] = _avg([s.get("hook") for s in top]), _avg([s.get("xu") for s in top])
    m["mix"] = round(100 * len({r["mech"] for r in sc}) / len(S.MECH)) if sc else None
    gs = [S._jl(r["qc"], {}) for r in q("SELECT qc FROM games WHERE built_at>=? AND built_at<?", (a, b))]
    m["made"] = len(gs)
    kept = [x["kept"] for x in gs if isinstance(x.get("kept"), (int, float))]
    m["kept"] = round(sum(kept) / len(kept), 1) if kept else None
    m["neat"], m["smooth"] = _avg([x.get("neat") for x in gs]), _avg([x.get("smooth") for x in gs])
    m["pass1"] = round(100 * sum(x.get("pass1") or 0 for x in gs) / len(gs)) if gs else None
    m["look"] = _avg([x.get("look") for x in gs])
    if q("SELECT 1 x FROM games WHERE live_at>0 AND live_at<? LIMIT 1", (b,), one=True):
        p = q("SELECT COUNT(DISTINCT who) w, COALESCE(SUM(sec),0) s FROM game_plays WHERE day=? AND who NOT LIKE 't%'", (day,), one=True)
        m["players"], m["minutes"] = p["w"], round(p["s"] / 60)
        m["stay"] = round(p["s"] / 60 / p["w"], 1) if p["w"] else 0
        m["back"] = q("SELECT COUNT(DISTINCT who) n FROM game_plays WHERE day=? AND who NOT LIKE 't%' AND who IN (SELECT who FROM game_plays WHERE day<?)", (day, day), one=True)["n"]
        import tui_xu
        if tui_xu.enabled():
            x = q("SELECT COALESCE(SUM(amount),0) s, COUNT(DISTINCT account_id) n FROM xu_ledger WHERE kind='game' AND created_at>=? AND created_at<?", (a, b), one=True)
            m["xu"], m["payers"] = -int(x["s"] or 0), x["n"]
    return m


def prev_metrics(day, back=7):
    out = {}
    for i in range(1, back + 1):
        for k, v in (rec(S.day_add(day, -i)).get("m") or {}).items():
            if v is not None:
                out.setdefault(k, v)
    return out


def targets(prev):
    c, out = S.cfg(), {}
    f = 1 + c["growth"] / 100
    for k, _, _, _, kind, base in KPIS:
        y = prev.get(k)
        if kind == "plan":
            out[k] = c["ideas"] if k == "ideas" else c["pick"]
        elif not y:
            out[k] = base
        elif kind == "cap":
            out[k] = min(FULL, round(100 - (100 - y) / f, 1))
        else:
            out[k] = math.ceil(y * f) if k != "stay" else round(y * f, 1)
    return out


def _pct(xs):
    """[(gấp mấy lần, sức nặng)] → tốt hơn bao nhiêu %."""
    return round(100 * (math.exp(sum(math.log(x) * w for x, w in xs) / sum(w for _, w in xs)) - 1)) if xs else None


def better(m, prev):
    """Tốt hơn hôm trước bao nhiêu % (chung, riêng đồ hoạ), và từng KPI gấp mấy lần. None nếu chưa có hôm trước để so."""
    r = {}
    for k, _, _, _, kind, _ in KPIS:
        v, y = m.get(k), prev.get(k)
        if kind == "plan" or v is None or not y:
            continue
        x = v / y if kind == "up" else max(2.0, (100 - y) / max(100 - v, .5)) if v >= FULL else (100 - y) / (100 - v)
        r[k] = round(max(.1, min(10, x)), 2)
    ps = {}
    for pk, _, _, _, w in PILLARS:
        xs = [(r[k[0]], 1) for k in KPIS if k[1] == pk and k[0] in r]
        if xs:
            ps[pk] = (math.exp(sum(math.log(x) for x, _ in xs) / len(xs)), w)
    return _pct(list(ps.values())), r, _pct([ps["art"]] if "art" in ps else [])


def grade(m, t):
    ks = {k: round(min(100, 100 * m[k] / t[k])) for k, *_ in KPIS if m.get(k) is not None and t.get(k)}
    ps = {}
    for pk, *_ in PILLARS:
        xs = [ks[k[0]] for k in KPIS if k[1] == pk and k[0] in ks]
        if xs:
            ps[pk] = round(sum(xs) / len(xs))
    return {"kpi": ks, "pillar": ps, "total": round(sum(ps[p[0]] * p[3] for p in PILLARS if p[0] in ps) / sum(p[3] for p in PILLARS if p[0] in ps)) if ps else None}


def refresh():
    today = S.day_of()
    y = S.day_add(today, -1)
    if not rec(y).get("final") and (rec(y) or q("SELECT 1 x FROM game_scripts WHERE day=? LIMIT 1", (y,), one=True)):
        _one(y, True)
    return _one(today, False)


def _one(day, final):
    prev, m = prev_metrics(day), measure(day)
    b, each, art = better(m, prev)
    fl = S.cfg()["floor"]
    r = {"m": m, "t": targets(prev), "better": b, "art": art, "each": each, "floor": fl, "ok": None if b is None else int(b >= fl and (art is None or art >= fl)), "at": now()}
    r["s"] = grade(m, r["t"])
    if final:
        r["final"] = 1
    S.set_meta("kpi:" + day, json.dumps(r, ensure_ascii=False))
    return r


def redo(day):
    """Tính lại một ngày đã qua khi vừa có thêm số (chấm bù hình của 5 game đầu)."""
    return _one(day, day < S.day_of())


def missed(day, n=6):
    """KPI của một ngày chưa đạt mức tối thiểu, đồ hoạ và độ mượt đứng trước: mỗi KPI này bắt buộc sinh ra một bài học."""
    r = rec(day)
    m, t, each, need = r.get("m") or {}, r.get("t") or {}, r.get("each") or {}, 1 + S.cfg()["floor"] / 100
    return [k for k, *_ in KPIS if k in DO and m.get(k) is not None and (each[k] < need if k in each else m[k] < (t.get(k) or 0))][:n]


def strict():
    """Hôm trước không đạt mức tối thiểu → hôm nay siết: thêm một lượt sửa hình, lệnh nặng hơn."""
    return rec(S.day_add(S.day_of(), -1)).get("ok") == 0


def weak(n=5):
    """Các KPI cần kéo lên nhất: số của ngày gần nhất so với mục tiêu hôm nay."""
    pm = prev_metrics(S.day_of())
    s = grade(pm, targets(pm))["kpi"] if pm else {}
    return [k for k in sorted((k for k in s if k in DO and s[k] < 100), key=lambda k: (k not in ART_KEYS, s[k]))][:n]


def directive():
    try:
        w = weak()
    except Exception as e:
        print(f"  (KPI game: {type(e).__name__}: {e})")
        return ""
    return (f"\n\nKPI HÔM NAY PHẢI TỐT HƠN HÔM QUA {S.cfg()['growth']}%, TỐI THIỂU {S.cfg()['floor']}%. Đồ hoạ chỉn chu và chuyển động mượt nặng nhất. KÉO LÊN CÁC ĐIỂM NÀY\n" + ("HÔM QUA KHÔNG ĐẠT MỨC TỐI THIỂU: hôm nay siết chặt, sai lại lỗi cũ là bị loại.\n" if strict() else "")) + "\n".join("- " + DO[k] for k in w) if w else ""


def need_more(day):
    """5 kịch bản điểm cao nhất hôm nay chưa đạt mục tiêu điểm → nghĩ thêm trước khi chốt."""
    top = q("SELECT score FROM game_scripts WHERE day=? AND status='scored' ORDER BY score DESC LIMIT ?", (day, max(1, S.cfg()["pick"])))
    return bool(top) and sum(r["score"] for r in top) / len(top) < targets(prev_metrics(day))["top"]


def week(day):
    a, b = week_of(day)
    A, B = bounds(a)[0], bounds(b)[0]
    done = q("SELECT title, status FROM games WHERE deep_at>=? AND deep_at<? AND status IN ('ready','live','hidden') ORDER BY deep_at", (A, B))
    n = lambda *st: q("SELECT COUNT(*) n FROM games WHERE status IN (" + ",".join("?" * len(st)) + ")", st, one=True)["n"]
    return {"from": a, "to": S.day_add(b, -1), "target": S.cfg()["per_week"], "done": len(done), "names": [r["title"] for r in done], "doing": n("deep", "deepcheck"), "wait": n("test"),
            "left": (datetime.fromisoformat(b) - datetime.fromisoformat(day)).days}


@gkpi.route("/api/admin/games/kpi")
@require("users.manage")
def admin_kpi():
    if not S.enabled():
        return jsonify(enabled=False)
    today = S.day_of()
    r = refresh()
    days = [dict(rec(d), day=d) for d in (S.day_add(today, -i) for i in range(29, -1, -1)) if rec(d)]
    return jsonify(enabled=True, today=today, now=r, days=days, week=week(today), growth=S.cfg()["growth"], floor=S.cfg()["floor"], strict=strict(), pillars=[{"key": k, "name": n, "desc": d, "w": w} for k, n, d, w, _ in PILLARS],
                   kpis=[{"key": k, "pillar": p, "name": n, "unit": u, "kind": kd, "play": k in PLAY} for k, p, n, u, kd, _ in KPIS], weak=[{"key": k, "do": DO[k]} for k in weak()])
