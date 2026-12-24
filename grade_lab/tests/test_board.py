"""반 상담 진행판, 로그인 전 첫 화면, 학급 들어가기. 학생은 모두 가상."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import board  # noqa: E402
import records  # noqa: E402
import store  # noqa: E402
import test_records  # noqa: E402


def counsel(day, target="학생", nxt=""):
    return {"day": day, "target": target, "method": "대면", "topic": "주제", "content": "비밀 내용", "agreed": "", "next_day": nxt}


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.con = store.connect(Path(self.tmp.name) / "t.db")
        records.ensure(self.con)
        store.import_roster(self.con, 2026, [{"hakbun": f"210{i}", "name": f"가상{i}", "prev_hakbun": ""} for i in range(1, 5)])
        self.ms = [{"uid": u, "name": n, "number": k} for u, n, k in
                   self.con.execute("SELECT uid, name, number FROM enrollments ORDER BY number")]

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_counts(self):
        a, b, c, _ = (m["uid"] for m in self.ms)
        records.save_counsel(self.con, a, counsel("2026-04-02"))
        records.save_counsel(self.con, a, counsel("2026-04-20", "학생과 학부모", "2026-06-01"))
        records.save_counsel(self.con, b, counsel("2026-06-10", nxt="2026-06-20"))
        records.save_counsel(self.con, c, counsel("2026-02-20"))                    # 지난 학년도: 세지 않는다
        k = records.save_counsel(self.con, c, counsel("2026-05-01"))
        records.delete_counsel(self.con, c, k)                                       # 지운 것: 세지 않는다
        d = board.build(self.con, self.ms, 2026, today=date(2026, 6, 15))
        self.assertEqual((d["n"], d["met"], d["parent"], d["due"], d["long"], d["total"]), (4, 2, 1, 1, 1, 3))
        r = d["rows"][0]
        self.assertEqual((r["n"], r["parent"], r["last"], r["since"], r["left"], r["by_month"]), (2, 1, "2026-04-20", 56, -14, {4: ["s", "p"]}))
        self.assertEqual(d["rows"][1]["left"], 5)
        self.assertEqual((d["rows"][2]["n"], d["rows"][2]["since"]), (0, None))
        h = board.render(d, 2026, 2, 1)
        self.assertIn("14일 지남", h)
        self.assertIn("5일 뒤", h)
        self.assertEqual(h.count("아직 못 만남</span>"), 2)
        self.assertNotIn("비밀 내용", h)                                             # 상담 내용은 싣지 않는다
        only = board.render(d, 2026, 2, 1, "due")
        self.assertIn("가상1", only)
        self.assertNotIn("가상2", only)
        old = board.render(d, 2026, 2, 1, "all", "old")
        self.assertLess(old.index("가상3"), old.index("가상1"))                       # 못 만난 학생이 먼저
        self.assertLess(old.index("가상1"), old.index("가상2"))


class Web(unittest.TestCase):
    setUpClass, tearDownClass = classmethod(test_records.Server.setUpClass.__func__), classmethod(test_records.Server.tearDownClass.__func__)
    raw, login_as = classmethod(test_records.Server.raw.__func__), classmethod(test_records.Server.login_as.__func__)
    post, get, count = test_records.Server.post, test_records.Server.get, test_records.Server.count

    def test_board_is_for_counsel_level_only(self):
        self.post(self.hr, "/counsel", dict(counsel(date.today().isoformat()), uid=self.uid))
        st, h, _ = self.get(self.hr, "/board?y=2026&g=2&c=1")
        self.assertEqual(st, 200)
        self.assertIn("상담 진행판", h)
        self.assertIn("오늘", h)
        self.assertNotIn("비밀 내용", h)
        self.assertEqual(self.get(self.boss, "/board?y=2026&g=2&c=1")[0], 200)
        self.assertEqual(self.get(self.math, "/board?y=2026&g=2&c=1")[0], 403)      # 교과 선생님은 못 본다
        self.assertEqual(self.get(self.hr, "/board?y=2026&g=2&c=2")[0], 403)        # 남의 반
        self.assertIn("/board?y=2026&amp;g=2&amp;c=1".replace("&amp;", "&"), self.get(self.hr, "/")[1])
        self.assertNotIn("/board?", self.get(self.math, "/class?y=2026&g=2&c=1")[1])

    def test_intro_and_class_picker_without_login(self):
        st, h, _ = self.get(None, "/")
        self.assertEqual(st, 200)
        self.assertIn("학급 들어가기", h)
        self.assertNotIn("name='token'", h)
        st, h, _ = self.get(None, "/classes")
        self.assertEqual(st, 200)
        self.assertIn("2학년 1반", h)
        self.assertIn("2학년 2반", h)
        self.assertNotIn("1학년 1반", h)                                             # 지난 학년도 반은 로그인 뒤에만
        self.assertNotIn("명</span>", h)                                             # 학생 수도 싣지 않는다
        for name in ("가", "나"):
            self.assertNotIn(f">{name}<", h)
        st, _, loc = self.get(None, "/class?y=2026&g=2&c=1")                         # 들어가려면 로그인
        self.assertEqual(st, 303)
        self.assertTrue(loc.startswith("/login?next="))
        self.assertEqual(self.get(None, "/board?y=2026&g=2&c=1")[0], 303)
        # 로그인하면 맡지 않은 반은 점선으로 보이고 들어가지지 않는다
        h = self.get(self.hr11, "/classes")[1]
        self.assertIn('class="lock"', h)
        self.assertEqual(self.get(self.hr11, "/class?y=2026&g=2&c=1")[0], 403)

    def test_print_whole_class(self):
        st, h, _ = self.get(self.hr, "/brief/all?y=2026&g=2&c=1")
        self.assertEqual(st, 200)
        self.assertEqual(h.count("class='paper-wrap sheet'"), 1)                    # 2-1반 학생 한 명
        self.assertEqual(h.count("상담 한 장 · 선생님용"), 1)
        self.assertNotIn("id='paper'", h)
        self.assertIn("모두 인쇄하기", h)
        self.assertIn("/brief/all?y=2026&g=2&c=1", self.get(self.hr, "/class?y=2026&g=2&c=1")[1])
        self.assertEqual(self.get(self.hr11, "/brief/all?y=2026&g=2&c=1")[0], 403)
        self.assertEqual(self.get(None, "/brief/all?y=2026&g=2&c=1")[0], 303)
        self.assertGreaterEqual(self.count("SELECT COUNT(*) FROM audit WHERE action='brief_all'"), 1)

    def test_long_upload_report_is_folded(self):
        import app
        user = {"csrf": "t", "is_admin": True, "name": "관리자", "assignments": []}
        res = [{"ok": True, "name": "a.xlsx", "title": "시험", "summary": "요약", "problems": [],
                "held": [f"{i}줄: 2025학년도 명부에 1학년 1반 {i}번이 없음" for i in range(1, 41)]}]
        h = app.view_upload(user, res)
        self.assertIn("저장하지 않은 나머지 37건 보기", h)
        self.assertLess(h.index("<details>"), h.index("1학년 1반 4번이 없음"))        # 넷째 줄부터는 접힌 안에
        self.assertLess(h.index("1학년 1반 3번이 없음"), h.index("<details>"))
        self.assertIn("꺼진 채로", h)
        on = __import__("uploads")._Results(True)
        on += res
        h2 = app.view_upload(user, on)                                              # 켜고 올렸는데도 남았으면 다시 올리라고 하지 않는다
        self.assertIn("켜고 올렸지만", h2)
        self.assertNotIn("꺼진 채로", h2)
        self.assertIn("href='#upform'", h)
        self.assertIn("name='make_roster' value='1' style='width:auto;margin-top:3px' checked", h)

    def test_admin_sets_school_name(self):
        self.assertEqual(self.post(self.hr, "/admin/school", {"name": "몰래고"})[0], 403)
        self.assertEqual(self.post(self.boss, "/admin/school", {"name": " 가상 <b>고등학교 ", "line": "함께 자라는 학교"})[0], 303)
        h = self.get(None, "/")[1]
        self.assertIn("가상 &lt;b&gt;고등학교", h)
        self.assertIn("함께 자라는 학교", h)
        self.post(self.boss, "/admin/school", {"name": "", "line": ""})


if __name__ == "__main__":
    unittest.main()
