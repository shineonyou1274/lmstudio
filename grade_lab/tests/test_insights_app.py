"""학생 카드(눈에 띄는 점)와 화면 검증. 실행:  python -m unittest discover -s grade_lab/tests -v"""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
import demo_data  # noqa: E402
import diagnosis  # noqa: E402
import insights  # noqa: E402


def ex(label, areas=None, items=None, subareas=None):
    return {"label": label, "areas": areas or {}, "items": items or {}, "subareas": subareas or {}}


def g(grade, raw=None):
    return {"grade": grade, "raw": raw, "max": 100, "percentile": None}


# 관리자(모든 학생을 볼 수 있음)로 화면을 그려 본다
ADMIN = {"id": None, "name": "관리자", "is_admin": 1, "must_change": 0, "active": 1, "assignments": [], "csrf": "t"}


class Trend(unittest.TestCase):
    def t(self, gs):
        return insights._trend([(str(i), x) for i, x in enumerate(gs)])

    def test_cases(self):
        self.assertEqual(self.t([5, 4, 3]), ("상승", 2, [5, 4, 3]))
        self.assertEqual(self.t([3, 4, 3]), ("상승", 1, [4, 3]))
        self.assertEqual(self.t([1, 3, 5, 6]), ("하락", 3, [1, 3, 5, 6]))
        self.assertEqual(self.t([2, 2, 2]), ("유지", 3, [2, 2, 2]))
        self.assertIsNone(self.t([2, 2]))
        self.assertIsNone(self.t([4]))


class Facts(unittest.TestCase):
    def texts(self, exams):
        return {f["text"]: f["tone"] for f in insights.facts(exams)}

    def test_grade_changes_tone(self):
        f = self.texts([ex("a", {"수학": g(3), "국어": g(3)}), ex("b", {"수학": g(4), "국어": g(5)})])
        self.assertEqual(f["수학 지난 시험보다 1등급 하락 (3→4등급)"], "info")   # 한 번 1등급 하락은 참고
        self.assertEqual(f["국어 지난 시험보다 2등급 하락 (3→5등급)"], "down")

    def test_absolute_boundaries(self):
        f = self.texts([ex("a", {"영어": g(3, 78), "한국사": g(2, 35)})])
        self.assertIn("영어 78점: 2등급(80점)까지 2점", f)
        self.assertIn("한국사 35점: 2등급 최저점(35점)과 같음", f)
        f = self.texts([ex("a", {"영어": g(2, 81)})])
        self.assertIn("영어 81점: 2등급 기준(80점)보다 1점 높음", f)
        self.assertFalse(any("영어" in t for t in self.texts([ex("a", {"영어": g(2, 85)})])))

    def test_easy_items_and_blanks(self):
        def items(n_a, wrong_a, blank=0):
            return {"wrong": [{"no": i, "band": "A"} for i in range(1, wrong_a + 1)], "blank": blank, "double": 0,
                    "n": 45, "n_A": n_a}
        f = self.texts([ex("a", items={"영어": items(8, 3, blank=1), "국어": items(12, 3), "수학": items(5, 1, blank=2)})])
        self.assertIn("영어 전국 정답률 80% 이상(A) 문항 8개 중 3개 틀림 (1, 2, 3번)", f)   # 3/8 = 38% → 알림
        self.assertFalse(any(t.startswith("국어 전국") for t in f))                          # 3/12 = 25% → 알리지 않음
        self.assertIn("답을 표시하지 않은 문항: 수학 2, 영어 1개", f)

    def test_subarea_moved_to_diagnosis(self):
        sub = {"영어": [{"name": "듣기", "max": 37, "got": 37, "national": 28},     # +24%p
                        {"name": "쓰기", "max": 24, "got": 6, "national": 12},      # -25%p
                        {"name": "읽기", "max": 39, "got": 20, "national": 26}],    # -15.4%p
               "국어": [{"name": "어휘·개념", "max": 2, "got": 0, "national": 1.5}]}  # 배점이 작아 제외
        exams = [ex("a", subareas=sub)]
        # 세부영역은 이제 diagnosis가 여러 회 흐름으로 판단한다(시험이 한 번뿐이면 그 한 번으로)
        self.assertFalse(any("전국 평균" in t for t in self.texts(exams)))
        labels, rows = diagnosis.subarea_trend(exams, "영어")
        weak, strong = diagnosis.subarea_flags(labels, rows)
        self.assertEqual([w[1] for w in weak], ["쓰기", "읽기"])
        self.assertEqual([x[1] for x in strong], ["듣기"])
        labels, rows = diagnosis.subarea_trend(exams, "국어")
        self.assertEqual(diagnosis.subarea_flags(labels, rows), ([], []))


class Screens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.db = demo_data.build(Path(cls.tmp.name) / "demo.db")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.con = sqlite3.connect(self.db)

    def tearDown(self):
        self.con.close()

    def test_pages_render(self):
        self.assertIn("2026학년도", app.view_home(self.con, ADMIN))
        cls = app.view_class(self.con, 2026, 2, 1, ADMIN)
        self.assertEqual(cls.count("<a class='row' href='/student?uid="), 20)   # 반 성적 지도에 20명
        for part in ("반 성적 지도", "먼저 볼 학생", "살펴볼 순서", "반 평균"):
            self.assertIn(part, cls)
        by_no = app.view_class(self.con, 2026, 2, 1, ADMIN, "no")
        first = by_no.index("<a class='row'")
        self.assertIn("'>1. ", by_no[first:first + 200])                        # 번호 순이면 1번이 맨 위
        uid = insights.class_members(self.con, 2026, 2, 1)[0]["uid"]
        card = app.view_student(self.con, uid, ADMIN)
        for part in ("눈에 띄는 점", "모의고사", "세부영역", "고2 10월", "고1 3월",
                     "내신과 모의고사 나란히", "학점을 반영한 평균 석차등급", "학기말 자료가 아직 없어"):
            self.assertIn(part, card)

    def test_overview_numbers(self):
        import overview
        uid = insights.class_members(self.con, 2026, 2, 1)[0]["uid"]
        o = overview.build(self.con, uid)
        self.assertTrue(1 <= o["overall"] <= 5)
        self.assertEqual([t["label"] for t in o["table"]], ["고1 1학기", "고1 2학기", "고2 1학기", "고2 2학기"])
        self.assertIsNone(o["table"][-1]["avg"])                        # 2학기는 학기말 전
        self.assertTrue(set(o["table"][0]["areas"]) >= {"국어", "수학", "영어", "사회", "과학"})
        p = o["pos"]
        self.assertTrue(1 <= p["rank"] <= p["n"] == 40)
        self.assertTrue(1 <= o["last_mock"]["avg"] <= 9 and 0 < o["last_mock"]["pct"] < 100)
        card = app.view_student(self.con, uid, ADMIN)
        for part in ("내신 전체 평균", "모의 평균 등급", "교과별 · 학기별 성적표", "강점 교과", "학년 평균", "상담 준비", "과목별 진단"):
            self.assertIn(part, card)

    def test_family_letter_has_only_this_student(self):
        members = insights.class_members(self.con, 2026, 2, 1)
        uid = members[0]["uid"]
        out = app.view_letter(self.con, uid, ADMIN)
        for part in ("가정 통신문", "교과별 성적", "가정에서 이렇게 도와주세요", "담임 의견", "학부모 확인"):
            self.assertIn(part, out)
        for other in members[1:]:
            self.assertNotIn(other["name"], out)                        # 다른 학생 이름은 없다
        self.assertNotIn("상담 기록", out.split("class='paper'")[1])     # 종이에는 상담 기록이 없다
        self.assertNotIn("합격선", out)

    def test_promotion_history_on_card(self):
        uid = insights.class_members(self.con, 2026, 2, 1)[0]["uid"]
        pf = insights.profile(self.con, uid)
        self.assertEqual([e["year"] for e in pf["enrollments"]], [2025, 2026])
        self.assertEqual(len(insights.student_exams(self.con, uid)), 8 - (1 if uid in self._absent() else 0))

    def _absent(self):
        rows = self.con.execute("SELECT uid FROM students WHERE uid NOT IN "
                                "(SELECT uid FROM mock_sheets GROUP BY uid HAVING COUNT(*) = 8)").fetchall()
        return {r[0] for r in rows}

    def test_absence_shown(self):
        uid = next(iter(self._absent()))
        self.assertIn("결시", app.view_student(self.con, uid, ADMIN))

    def test_names_are_escaped(self):
        self.con.execute("UPDATE enrollments SET name='<script>x</script>' WHERE school_year=2026 AND hakbun='2101'")
        self.con.execute("UPDATE students SET name='<script>x</script>' WHERE uid=(SELECT uid FROM enrollments WHERE school_year=2026 AND hakbun='2101')")
        out = app.view_class(self.con, 2026, 2, 1, ADMIN)
        self.assertNotIn("<script>x", out)
        self.assertIn("&lt;script&gt;", out)

    def test_server_listens_only_on_this_computer_unless_shared(self):
        src = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn('host = "0.0.0.0" if SHARED else "127.0.0.1"', src)
        self.assertIn("open_server(host, port,", src)

    def test_busy_port_is_not_shared(self):
        # 다른 프로그램이 이미 연 포트는 함께 열지 않고 다음 번호로 옮긴다
        import socket
        other = socket.socket()
        other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        other.bind(("127.0.0.1", 0))
        other.listen()
        busy = other.getsockname()[1]
        try:
            srv, port = app.open_server("127.0.0.1", busy, app.make_handler(str(self.db)))
            srv.server_close()
            self.assertNotEqual(port, busy)
        finally:
            other.close()


if __name__ == "__main__":
    unittest.main()
