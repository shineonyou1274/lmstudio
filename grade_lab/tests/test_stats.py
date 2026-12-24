"""반 통계, 글꼴, 말과 숫자가 어긋나지 않는지. 모두 가상 자료."""
import http.client
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import admissions as ad  # noqa: E402
import app  # noqa: E402
import demo_data  # noqa: E402
import overview  # noqa: E402
import overview_html  # noqa: E402
import stats  # noqa: E402
import store  # noqa: E402
import test_records  # noqa: E402
import visuals  # noqa: E402


class Words(unittest.TestCase):
    def test_last_term_drop_is_not_called_steady(self):
        self.assertEqual(overview.naesin_words([1.8, 1.5, 1.85]), "지난 학기보다 내려감")     # 처음과는 비슷해도
        self.assertEqual(overview.naesin_words([2.5, 2.4, 2.0]), "지난 학기보다 오름")
        self.assertEqual(overview.naesin_words([1.8, 1.6, 1.7]), "꾸준함")
        self.assertEqual(overview.naesin_words([2.5, 2.1]), "오르는 중")
        self.assertIsNone(overview.naesin_words([2.0]))

    def test_small_change_is_gray(self):
        self.assertIn("class='c'>▼ 0.20", overview_html._delta(1.5, 1.7))
        self.assertIn("class='down'>▼ 0.35", overview_html._delta(1.5, 1.85))
        self.assertIn("고1 2학기 1.48과 비슷", overview_html._delta(1.48, 1.52, 2, "고1 2학기"))
        self.assertIn("class='c'>▲ 0.4", overview_html._delta(3.9, 3.5, 1, "고1 3월", 0.5))     # 모의는 0.5부터 색

    def test_position_is_text_not_tiny_svg(self):
        o = {"pos": {"top": 9.0, "n": 40}, "mock_pos": {"top": 14.0, "n": 40}, "last_mock": {"label": "고2 10월", "pct": 75.0}}
        h = visuals.position(o)
        self.assertNotIn("<svg", h)
        for x in ("상위 9%", "모의 · 교내", "모의 · 전국", "상위 25%"):
            self.assertIn(x, h)


class Web(unittest.TestCase):
    setUpClass, tearDownClass = classmethod(test_records.Server.setUpClass.__func__), classmethod(test_records.Server.tearDownClass.__func__)
    raw, login_as = classmethod(test_records.Server.raw.__func__), classmethod(test_records.Server.login_as.__func__)
    post, get, count = test_records.Server.post, test_records.Server.get, test_records.Server.count

    def test_page_and_permission(self):
        st, h = self.get(self.hr, "/stats?y=2026&g=2&c=1")[:2]
        self.assertEqual(st, 200)
        self.assertIn("저장된 모의고사가 아직 없습니다", h)                      # 이 시험용 자료에는 모의고사가 없다
        self.assertEqual(self.post(self.hr, "/survey", {"uid": self.uid, "year": "2026", "home": "기숙사", "worry": "비밀고민"})[0], 303)
        h = self.get(self.hr, "/stats?y=2026&g=2&c=1")[1]
        self.assertIn("학생 조사 모아 보기", h)
        self.assertNotIn("비밀고민", h)                                         # 글로 적은 답은 모아 보기에 나오지 않는다
        m = self.get(self.math, "/stats?y=2026&g=2&c=1")
        self.assertEqual(m[0], 200)
        self.assertNotIn("학생 조사", m[1])                                     # 교과 선생님에게는 조사 집계가 없다
        self.assertIn("/stats?y=2026&g=2&c=1", self.get(self.hr, "/class?y=2026&g=2&c=1")[1])
        self.assertEqual(self.get(self.hr, "/stats?y=2026&g=3&c=1")[0], 403)    # 맡지 않은 학년

    def test_fonts(self):
        def get(path):
            c = http.client.HTTPConnection("127.0.0.1", self.port)
            c.request("GET", path)
            r = c.getresponse()
            return r.status, r.read(), r.getheader("Content-Type")
        st, body, ct = get("/fonts/Pretendard-Regular.subset.woff2")            # 로그인 없이
        self.assertEqual((st, ct, body[:4]), (200, "font/woff2", b"wOF2"))
        self.assertEqual(get("/fonts/../app.py")[0], 404)
        self.assertEqual(get("/fonts/OFL-Pretendard.txt")[0], 404)
        self.assertIn("font-src 'self'", app.SECURITY_HEADERS["Content-Security-Policy"])


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.db = demo_data.build(Path(cls.tmp.name) / "d.db")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_counts_add_up(self):
        con = store.connect(self.db)
        d = stats.build(con, 2026, 2, 1)
        self.assertTrue(d["dist"])
        for x in d["dist"]:
            self.assertEqual(sum(x["counts"].values()), x["n"])
            self.assertLessEqual(x["n"], d["n"])
        ex = d["last"]["exam_id"]
        for m, rule in zip(d["mins"], stats.COMMON):
            ok = 0
            for s in d["members"]:
                g = dict(con.execute("SELECT area, grade FROM mock_scores WHERE exam_id=? AND uid=? AND grade IS NOT NULL", (ex, s["uid"])))
                ok += ad.judge(rule, g)[0] is True
            self.assertEqual(m["ok"], ok, m["name"])
            self.assertEqual(m["n"] + m["unknown"], d["n"])
            self.assertLessEqual(m["ok"] + len(m["near"]), m["n"])
        loose, tight = d["mins"][2], d["mins"][0]            # 2개 합 6은 2개 합 4보다 적을 수 없다
        self.assertGreaterEqual(loose["ok"], tight["ok"])
        self.assertIsNone(d["survey"])
        h = stats.render(d, "y=2026&g=2&c=1")
        for x in ("과목별 등급 분포", "수능 최저를 맞추는 학생", "반이 함께 약한 영역", "반끼리 순위는 매기지 않습니다"):
            self.assertIn(x, h)
        self.assertNotIn("학생 조사", h)



if __name__ == "__main__":
    unittest.main()
