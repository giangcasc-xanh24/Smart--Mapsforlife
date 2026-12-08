"""Đọc thiết kế mẫu (go_design): chuẩn hoá đầu ra của AI, gọi API (giả lập), lỗi khi thiếu khoá."""
import io
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import go_design  # noqa: E402

RAW = {"summary": "Poster khai trương", "palette": {"bg": "#101010", "text": "#fff", "accent": "#ffc83d"}, "head": "b2", "acc": "zz",
       "blocks": [
           {"id": "B1", "text": "Good Coffee", "role": "script", "box": [100, 90, 460, 120], "color": "#ffffff", "font": "serif_italic", "lines": 2, "shadow": True},
           {"id": "b2", "text": "GRAND OPENING", "role": "headline", "box": [50, 400, 900, 200], "color": "#f3e3c0", "font": "nope", "upper": True, "track": 9},
           {"id": "bad", "box": [0, 0, 0, 0]}, {"id": "bad2", "box": "x"}, "junk"]}


def test_sanitize_normalizes():
    d = go_design.sanitize(RAW)
    assert [b["id"] for b in d["blocks"]] == ["b1", "b2"]
    b1, b2 = d["blocks"]
    assert b1["box"] == [.1, .09, .46, .12] and b1["font"] == "serif_italic" and b1["shadow"] is True
    assert b2["font"] == "sans_heavy" and b2["track"] == .6 and b2["upper"] is True
    assert d["head"] == "b2" and "acc" not in d          # id lạ bị bỏ
    assert d["palette"]["accent"] == "#ffc83d" and d["palette"]["text"] == "#ffffff"


def test_sanitize_empty_and_scale():
    assert go_design.sanitize({"blocks": []}) is None and go_design.sanitize("x") is None
    d = go_design.sanitize({"blocks": [{"id": "a", "box": [.1, .2, .3, .1]}], "clean": {"masked": 5}}, 1)
    assert d["blocks"][0]["box"] == [.1, .2, .3, .1] and d["clean"]["masked"] == 1


def test_read_requires_key(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "GO_AI_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert not go_design.configured()
    try:
        go_design.read(b"x", "image/png")
        assert False
    except go_design.AIError as e:
        assert "ANTHROPIC_API_KEY" in str(e)


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_read_with_mock(monkeypatch):
    monkeypatch.setenv("GO_AI_KEY", "k")
    seen = {}

    def fake(req, timeout=0):
        seen["body"] = json.loads(req.data)
        return _Resp(json.dumps({"content": [{"type": "tool_use", "name": go_design.TOOL["name"], "input": RAW}]}).encode())
    monkeypatch.setattr(go_design.urllib.request, "urlopen", fake)
    d = go_design.read(b"\x89PNG", "image/png")
    assert len(d["blocks"]) == 2
    assert seen["body"]["tool_choice"]["name"] == go_design.TOOL["name"]
    assert seen["body"]["messages"][0]["content"][0]["source"]["media_type"] == "image/png"
    try:
        go_design.read(b"x", "image/gif")
        assert False
    except go_design.AIError:
        pass


def test_read_http_errors(monkeypatch):
    monkeypatch.setenv("GO_AI_KEY", "k")

    def boom(code):
        def f(req, timeout=0):
            raise urllib.error.HTTPError("u", code, "e", {}, None)
        return f
    for code, word in ((401, "không hợp lệ"), (429, "quá tải"), (500, "500")):
        monkeypatch.setattr(go_design.urllib.request, "urlopen", boom(code))
        try:
            go_design.read(b"x", "image/png")
            assert False
        except go_design.AIError as e:
            assert word in str(e)


def test_sanitize_recovers_box_shapes_and_reports():
    """Các dạng box mô hình hay trả sai trước đây bị bỏ im lặng; giờ đọc lại được và báo trong report."""
    raw = {"blocks": [
        {"id": "s", "text": "Good Coffee Better Vibes", "box": "[120, 300, 760, 140]"},          # chuỗi JSON
        {"id": "d", "text": "GRAND OPENING", "box": {"x": 80, "y": 120, "width": 840, "height": 160}},  # đối tượng
        {"id": "f", "text": "Visit Us!", "box": [.3, .8, .4, .06]},                               # toạ độ 0..1
        {"id": "c", "text": "Corners", "box": [100, 900, 900, 960]},                              # [x1,y1,x2,y2]
        {"id": "p", "text": "Pairs", "box": [[100, 100], [300, 150]]},
        {"id": "ok", "text": "ok", "box": [10, 10, 100, 30]},
        {"id": "tiny", "text": "dot", "box": [10, 10, 2, 2]},
        {"id": "bad", "text": "?", "box": {"foo": 1}},
    ]}
    rep = {}
    d = go_design.sanitize(raw, report=rep)
    got = {b["id"]: b["box"] for b in d["blocks"]}
    assert got["s"] == [.12, .3, .76, .14] and got["d"] == [.08, .12, .84, .16] and got["f"] == [.3, .8, .4, .06]
    assert got["c"] == [.1, .9, .8, .06] and got["p"] == [.1, .1, .2, .05] and got["ok"] == [.01, .01, .1, .03]
    assert rep["raw"] == 8 and rep["kept"] == 6
    reasons = {x["id"]: x["reason"] for x in rep["dropped"]}
    assert reasons["tiny"].startswith("too_small") and reasons["bad"].startswith("box_dict_keys")
    fixes = {x["id"]: x["fix"] for x in rep["fixed"]}
    assert fixes == {"d": "box_dict", "f": "box_fraction", "c": "box_corners", "p": "box_pairs"}


def test_sanitize_stringified_blocks():
    d = go_design.sanitize({"blocks": json.dumps([{"id": "a", "box": [0, 0, 500, 100]}])})
    assert d and d["blocks"][0]["box"] == [0, 0, .5, .1]


def test_sanitize_keeps_overflowing_xywh():
    """Khối x,y,w,h hơi tràn mép (không phải dạng góc) vẫn giữ nguyên kiểu x,y,w,h, chỉ cắt ở mép."""
    rep = {}
    d = go_design.sanitize({"blocks": [{"id": "a", "box": [100, 900, 800, 150]}]}, report=rep)
    assert d["blocks"][0]["box"] == [.1, .9, .8, .1] and not rep["fixed"]


def test_read_logs_counts(monkeypatch, caplog):
    monkeypatch.setenv("GO_AI_KEY", "k")
    go_design.log.propagate = True

    def fake(req, timeout=0):
        return _Resp(json.dumps({"stop_reason": "tool_use", "model": "m", "content": [
            {"type": "tool_use", "name": go_design.TOOL["name"], "input": RAW}]}).encode())
    monkeypatch.setattr(go_design.urllib.request, "urlopen", fake)
    rep = {}
    with caplog.at_level("INFO", logger="xanh24.go_design"):
        go_design.read(b"\x89PNG", "image/png", report=rep)
    go_design.log.propagate = False
    assert rep["raw"] == 5 and rep["kept"] == 2 and len(rep["dropped"]) == 3 and rep["stop"] == "tool_use"
    msgs = " ".join(r.getMessage() for r in caplog.records)
    assert "raw_blocks=5 kept=2 dropped=3" in msgs and "too_small" in msgs and "box_shape" in msgs


def test_engine_survives_studio_resave():
    """Thiết kế AI đọc (engine=claude) khi studio lưu lại qua PATCH/clean (sanitize scale=1) giữ nguyên engine và số khối."""
    d = go_design.sanitize(RAW)
    d2 = go_design.sanitize(json.loads(json.dumps(d)), 1)
    assert d2["engine"] == "claude" and len(d2["blocks"]) == len(d["blocks"]) and d2["blocks"] == d["blocks"]
    m = go_design.sanitize({"engine": "manual", "blocks": [{"id": "m1", "box": [.1, .1, .3, .1]}]}, 1)
    assert m["engine"] == "manual"
