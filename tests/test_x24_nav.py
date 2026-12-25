"""Dẫn đường từng chỗ rẽ (web/js/x24-nav.js): đi đúng thì đọc trước chỗ rẽ, đi lạc thì báo tìm lại đường, tới nơi thì dừng."""
import json, os, shutil, subprocess, tempfile, unittest
JS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "js", "x24-nav.js")
RUN = r"""
import {Track, near} from './nav.mjs';
// đi 1000 m về hướng bắc, rẽ phải đi 500 m về hướng đông
const A = [105.85, 21.02], k = 1 / 111194.9, kx = k / Math.cos(21.02 * Math.PI / 180), P = (e, n) => [A[0] + e * kx, A[1] + n * k];
const route = {duration: 300, geometry: {coordinates: [P(0, 0), P(0, 500), P(0, 1000), P(500, 1000)]}, steps: [
  {type: 'depart', text: 'Bắt đầu đi', location: P(0, 0)}, {type: 'turn', modifier: 'right', text: 'Rẽ phải vào phố Tràng Tiền', location: P(0, 1000)}, {type: 'arrive', text: 'Tới nơi', location: P(500, 1000)}]};
const go = (mode, pts, acc) => { const t = new Track(route, mode), l = []; for (const p of pts) { const s = t.move(P(...p), acc || 10); if (s.say) l.push([p, s.say]); if (s.lost) { l.push([p, 'LOST']); t.lost = 0; } } return {l, d: Math.round(t.d), done: t.done}; };
const line = []; for (let n = 0; n <= 1000; n += 20) line.push([5, n]); for (let e = 20; e <= 500; e += 20) line.push([e, 1005]);
const off = []; for (let n = 0; n <= 400; n += 20) off.push([0, n]); for (let e = 20; e <= 300; e += 20) off.push([-e, 400]);
console.log(JSON.stringify({car: go('driving', line), foot: go('foot', line), off: go('driving', off), jitter: go('driving', [[0, 100], [45, 120], [0, 140]], 60), near: [near(7), near(284), near(998), near(2350)]}));
"""

@unittest.skipUnless(shutil.which("node"), "cần node")
class Nav(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(JS, os.path.join(d, "nav.mjs"))
            with open(os.path.join(d, "run.mjs"), "w", encoding="utf-8") as f:
                f.write(RUN)
            r = subprocess.run(["node", "run.mjs"], cwd=d, capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr
        cls.r = json.loads(r.stdout)

    def test_lai_xe(self):
        s = [x[1] for x in self.r["car"]["l"]]
        self.assertTrue(s[0].startswith("Đi thẳng"), s)
        self.assertEqual(s[1:], ["Còn 280 mét, rẽ phải vào phố Tràng Tiền", "Rẽ phải vào phố Tràng Tiền", "Tới nơi rồi ạ"])
        self.assertTrue(self.r["car"]["done"])

    def test_di_bo_bao_gan_hon(self):
        far = [x for x in self.r["foot"]["l"] if x[1].startswith("Còn")]
        self.assertEqual(len(far), 1)
        self.assertGreaterEqual(far[0][0][1], 920)

    def test_di_lac(self):
        lost = [x for x in self.r["off"]["l"] if x[1] == "LOST"]
        self.assertTrue(lost)
        self.assertLessEqual(lost[0][0][0], -80)
        self.assertFalse(self.r["off"]["done"])

    def test_vi_tri_nhay_khong_bao_lac(self):
        self.assertFalse([x for x in self.r["jitter"]["l"] if x[1] == "LOST"])

    def test_doc_khoang_cach(self):
        self.assertEqual(self.r["near"], ["10 mét", "280 mét", "1 cây số", "2,4 cây số"])

class BanDoThat(unittest.TestCase):
    """Bản đồ chạy trên xanh24.com là bản React (frontend/), không phải web/js/app.js: tính năng bản đồ phải có ở đó."""
    def test_ban_react_co_du(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        rd = lambda *p: open(os.path.join(root, *p), encoding="utf-8").read()
        js, css, srv = rd("frontend", "src", "features", "map", "controller", "app.js"), rd("frontend", "src", "styles", "map.css"), rd("server", "app.py")
        for k in ("/js/x24-nav.js", "navGo", "openFind", "geoHelp", "mini=1", "data-act=\"nav\""):
            self.assertIn(k, js)
        self.assertIn(".nav-top", css)
        self.assertIn(".in-mai", css)
        self.assertIn('<script src="/js/x24-app.js"></script>', srv)


if __name__ == "__main__":
    unittest.main()
