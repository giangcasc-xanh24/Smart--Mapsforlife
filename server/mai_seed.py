"""Nạp sẵn tài liệu đào tạo cho Mai từ mã nguồn (Giang 15/12/2026).

Mỗi tệp server/mai_docs/*.json là một tài liệu đã tách thành các cặp hỏi–đáp:
    {"doc": "tên hiện trong Tài liệu đào tạo", "also": ["tên tệp gốc khác"], "source": "...", "items": [{t, q, v, k, a}]}
(cùng khuôn với server/hn_places/mai_qa.json). Dùng cho tài liệu không tải lên được qua /admin #/mai — VD sách quét
hàng trăm trang (quá 4 MB, không có lớp chữ) hoặc tài liệu dài hơn 60 cặp hỏi–đáp mà đường tải lên cắt bớt.

Khi máy chủ khởi động (cần XANH24_MAI=1): tệp nào chưa nạp (settings mai_docs_seed lưu {tên tệp: mã băm}) thì thêm vào Dữ liệu
chung (building "_chung") + một dòng tài liệu trong "Tài liệu đào tạo" để quản trị xoá / đổi phạm vi như tài liệu tải lên.
- Đã có tài liệu cùng tên (doc hoặc also) do người tải lên → bỏ qua, không nạp trùng.
- Tệp được sửa (mã băm đổi) mà dòng tài liệu cũ còn → thay các cặp hỏi–đáp cũ của tài liệu đó bằng bộ mới.
- Quản trị đã xoá dòng tài liệu → không nạp lại (trừ khi tệp đổi nội dung).
"""
import glob
import hashlib
import json
import os

from db import ex, get_setting, now, q, set_setting

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mai_docs")
KEY = "mai_docs_seed"
ACTOR = "Xanh24"


def files():
    return sorted(glob.glob(os.path.join(DIR, "*.json")))


def load(path):
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    d = json.loads(raw)
    return d, hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _clean(it):
    qq, aa = str(it.get("q") or "").strip(), str(it.get("a") or "").strip()
    if not qq or not aa:
        return None
    return {"q": qq, "a": aa, "v": [str(v).strip() for v in it.get("v") or [] if str(v).strip()][:6],
            "k": [str(k).strip() for k in it.get("k") or [] if str(k).strip()][:8], "t": str(it.get("t") or "")[:60]}


def _remove_doc(did, name):
    import sb_mai
    for aid in sb_mai._doc_answer_ids(did, name):
        ex("DELETE FROM sb_mai_answers WHERE id=?", (aid,))
    ex("DELETE FROM sb_mai_questions WHERE doc_id=? AND kind='doc'", (did,))
    ex("DELETE FROM sb_mai_docs WHERE id=?", (did,))


def seed_one(path, done, log=print):
    import sb_mai
    fname = os.path.basename(path)
    d, h = load(path)
    name = str(d.get("doc") or fname)[:160]
    prev = done.get(fname)
    if prev == h:
        return 0
    own = q("SELECT id FROM sb_mai_docs WHERE name=? AND created_by=? AND status<>'error' ORDER BY id DESC LIMIT 1", (name, ACTOR), one=True)
    if prev and not own:
        done[fname] = h  # quản trị đã xoá tài liệu → tôn trọng, chỉ ghi nhận phiên bản mới
        return 0
    if not prev:
        names = [name] + [str(x) for x in d.get("also") or []]
        dup = None
        for nm in names:
            dup = dup or q("SELECT id FROM sb_mai_docs WHERE name=? AND status<>'error' AND created_by<>? LIMIT 1",
                           (nm, ACTOR), one=True)
        if dup:
            done[fname] = h
            log(f"  (mai_seed: '{name}' đã có trong Tài liệu đào tạo (#{dup['id']}), bỏ qua)")
            return 0
    if own:
        _remove_doc(own["id"], name)  # tệp đã sửa → thay bộ cũ
    items = [x for x in (_clean(it) for it in d.get("items") or []) if x]
    if not items:
        done[fname] = h
        return 0
    t, slug = now(), sb_mai.GENERAL
    did = ex("INSERT INTO sb_mai_docs(building,name,size,items,status,error,created_at,created_by) VALUES(?,?,?,?,?,?,?,?)",
             (slug, name, os.path.getsize(path), len(items), "approved", "", t, ACTOR))
    if did is None:
        did = q("SELECT id FROM sb_mai_docs WHERE name=? ORDER BY id DESC LIMIT 1", (name,), one=True)["id"]
    src = f"tài liệu: {name}"
    for it in items:
        aid = sb_mai.save_answer(slug, [it["q"]] + it["v"], it["k"], it["a"], "", it["t"], src, ACTOR)
        meta = {"answer": it["a"], "variants": it["v"], "keywords": it["k"], "topic": it["t"], "sources": [],
                "confidence": "high", "note": f"Từ tài liệu: {name}", "at": t}
        ex("INSERT INTO sb_mai_questions(building,kind,question,qnorm,lang,hits,status,draft,draft_meta,doc_id,answer_id,created_at,last_at,updated_at,updated_by) "
           "VALUES(?,?,?,?,?,1,?,?,?,?,?,?,?,?,?)", (slug, "doc", it["q"], sb_mai.norm(it["q"]), "vi", "approved", it["a"],
                                                    json.dumps(meta, ensure_ascii=False), did, aid, t, t, t, ACTOR))
    done[fname] = h
    log(f"  (mai_seed: nạp {len(items)} cặp hỏi–đáp từ '{name}' vào Dữ liệu chung của Mai)")
    return len(items)


def seed(log=print):
    import sb_mai
    if not sb_mai.enabled():
        return 0
    done = dict(get_setting(KEY, {}) or {})
    n = 0
    for path in files():
        try:
            n += seed_one(path, done, log=log)
        except Exception as e:
            log(f"  (mai_seed: lỗi nạp {os.path.basename(path)}: {type(e).__name__}: {e})")
        set_setting(KEY, done)
    return n
