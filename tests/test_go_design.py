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
