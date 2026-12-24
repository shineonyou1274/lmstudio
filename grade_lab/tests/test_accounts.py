"""선생님 계정·권한 검증. 실행:  python -m unittest discover -s grade_lab/tests -v"""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import accounts  # noqa: E402
import records  # noqa: E402
import store  # noqa: E402


class Accounts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.con = store.connect(Path(self.tmp.name) / "t.db")
        # 같은 학생이 2025년 1학년 1반 → 2026년 2학년 3반
        store.import_roster(self.con, 2025, [{"hakbun": "1101", "name": "가", "prev_hakbun": ""},
                                             {"hakbun": "1201", "name": "나", "prev_hakbun": ""}])
        store.import_roster(self.con, 2026, [{"hakbun": "2301", "name": "가", "prev_hakbun": "1101"},
                                             {"hakbun": "2401", "name": "나", "prev_hakbun": "1201"}])
        self.ga = self.con.execute("SELECT uid FROM enrollments WHERE hakbun='2301'").fetchone()[0]
        self.na = self.con.execute("SELECT uid FROM enrollments WHERE hakbun='2401'").fetchone()[0]

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def user(self, jobs, admin=False):
        i = accounts.add_user(self.con, f"u{len(accounts.users(self.con))}", "선생님", "pass-word-1", is_admin=admin)
        for j in jobs:
            accounts.assign(self.con, i, *j)
        return accounts.get_user(self.con, i)

    def test_password_is_not_stored_plain(self):
        u = self.user([])
        stored = self.con.execute("SELECT pw_hash FROM users WHERE id=?", (u["id"],)).fetchone()[0]
        self.assertNotIn("pass-word-1", stored)
        self.assertTrue(accounts.check_pw("pass-word-1", stored))
        self.assertFalse(accounts.check_pw("pass-word-2", stored))
        with self.assertRaises(ValueError):
            accounts.add_user(self.con, "x", "x", "short")

    def test_permissions(self):
        hr_now = self.user([(2026, "담임", 2, 3)])
        hr_last = self.user([(2025, "담임", 1, 1)])           # 작년 담임
        math = self.user([(2026, "교과", 2, 3, "수학")])
        head = self.user([(2026, "학년", 2)])
        admin = self.user([], admin=True)
        other = self.user([])                                  # 맡은 반이 없는 선생님
        V, C, W = accounts.can_view_student, accounts.can_see_counsels, accounts.can_write_counsels
        grade1 = self.user([(2026, "담임", 1, 1)])               # 올해 1학년 담임(이 학생들은 올해 2학년)
        # 학년별(기본): 맡은 (학년도, 학년)의 학생 전체 + 지난해 맡았던 학년의 학생
        self.assertEqual(accounts.get_scope(self.con), "grade")
        for u in (hr_now, hr_last, math, head, admin):
            self.assertTrue(V(self.con, u, self.ga) and V(self.con, u, self.na))
        for u in (other, grade1):
            self.assertFalse(V(self.con, u, self.ga) or V(self.con, u, self.na))
        VC = accounts.can_view_class
        self.assertTrue(VC(hr_now, 2026, 2, 4) and VC(math, 2026, 2, 1) and VC(hr_last, 2025, 1, 2))
        self.assertFalse(VC(hr_now, 2026, 1, 1) or VC(hr_now, 2025, 1, 1) or VC(other, 2026, 2, 3))
        self.assertTrue(VC(admin, 2026, 1, 1))
        self.assertFalse(V(self.con, None, self.ga))
        self.assertFalse(V(self.con, admin, "없는학생"))
        # 전교생으로 바꾸면 모두 본다(바로 적용: 새로 읽은 계정에 범위가 들어 있다)
        accounts.set_scope(self.con, "all")
        other2, g1 = (accounts.get_user(self.con, u["id"]) for u in (other, grade1))
        self.assertTrue(V(self.con, other2, self.ga) and V(self.con, g1, self.na) and VC(other2, 2026, 1, 1))
        with self.assertRaises(ValueError):
            accounts.set_scope(self.con, "아무나")
        accounts.set_scope(self.con, "grade")
        # 상담 기록: 지금 담임·학년부장·관리자만 보고, 지금 담임만 쓴다
        self.assertTrue(C(self.con, hr_now, self.ga) and W(self.con, hr_now, self.ga))
        self.assertFalse(C(self.con, hr_now, self.na))
        self.assertTrue(C(self.con, head, self.ga) and C(self.con, head, self.na) and not W(self.con, head, self.ga))
        self.assertTrue(C(self.con, admin, self.na) and not W(self.con, admin, self.na))
        for u in (hr_last, math, other):
            self.assertFalse(C(self.con, u, self.ga) or W(self.con, u, self.ga))
        # 의견: 그 학년도에 맡은 학생에게만
        self.assertEqual(accounts.opinion_roles(self.con, hr_now, self.ga, 2026), [("담임", None)])
        self.assertEqual(accounts.opinion_roles(self.con, hr_now, self.ga, 2025), [])
        self.assertEqual(accounts.opinion_roles(self.con, hr_last, self.ga, 2025), [("담임", None)])
        self.assertEqual(accounts.opinion_roles(self.con, math, self.ga, 2026), [("교과", "수학")])
        self.assertEqual(accounts.opinion_roles(self.con, head, self.ga, 2026), [])
        self.assertEqual(accounts.opinion_roles(self.con, other, self.ga, 2026), [])

    def test_opinion_carries_over_to_next_homeroom(self):
        hr_last = self.user([(2025, "담임", 1, 1)])
        records.save_opinion(self.con, self.ga, 2025, 2, "작년 담임 의견", author_id=hr_last["id"])
        records.save_opinion(self.con, self.ga, 2026, 1, "수학 의견", kind="교과", subject="수학", author_id=hr_last["id"])
        tl = records.latest_opinions(self.con, self.ga)
        self.assertEqual([(h["year"], h["kind"]) for h in tl], [(2025, "담임"), (2026, "교과")])
        self.assertEqual(tl[0]["author"], "선생님")
        with self.assertRaises(ValueError):
            records.save_opinion(self.con, self.ga, 2026, 1, "x", kind="교과")      # 과목 없음

    def test_teacher_csv_import(self):
        rows = [{"아이디": "kim", "이름": "김", "학년도": "2026", "구분": "담임", "학년": "2", "반": "3", "과목": ""},
                {"아이디": "kim", "이름": "김", "학년도": "2026", "구분": "교과", "학년": "2", "반": "3, 4", "과목": "영어"},
                {"아이디": "lee", "이름": "이", "학년도": "2026", "구분": "교과", "학년": "2", "반": "1", "과목": ""},
                {"아이디": "park", "이름": "박", "학년도": "2026", "구분": "부장", "학년": "2", "반": "", "과목": ""}]
        rep = accounts.import_teachers(self.con, rows)
        self.assertEqual(rep["assigned"], 3)
        self.assertEqual(len(rep["problems"]), 2)               # 과목 빠짐, 없는 구분
        self.assertEqual({c["아이디"] for c in rep["created"]}, {"kim"})   # 틀린 줄(lee·park)로는 계정을 만들지 않는다
        kim = accounts.get_user(self.con, self.con.execute("SELECT id FROM users WHERE login='kim'").fetchone()[0])
        self.assertTrue(kim["must_change"])
        self.assertEqual(len(kim["assignments"]), 3)
        self.assertEqual(len(accounts.import_teachers(self.con, rows[:1])["created"]), 0)   # 다시 넣어도 계정은 하나
        self.assertIsNone(self.con.execute("SELECT 1 FROM users WHERE login='park'").fetchone() and None)
        bad = accounts.import_teachers(self.con, [{"아이디": "nobody", "이름": "x", "학년도": "2026", "구분": "교장", "학년": "2", "반": "", "과목": ""}])
        self.assertEqual(bad["created"], [])                     # 틀린 줄로는 계정을 만들지 않는다
        self.assertIsNone(self.con.execute("SELECT 1 FROM users WHERE login='nobody'").fetchone())

    def test_sessions_expire(self):
        t = [0.0]
        s = accounts.Sessions(clock=lambda: t[0])
        self.user([])
        sid, _ = s.login(self.con, "u0", "pass-word-1")
        self.assertIsNotNone(s.get(sid))
        t[0] += accounts.IDLE_SECONDS + 1
        self.assertIsNone(s.get(sid))

    def test_old_database_gets_new_columns(self):
        db = Path(self.tmp.name) / "old.db"
        con = sqlite3.connect(db)
        con.executescript("CREATE TABLE opinions (id INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL, school_year INTEGER NOT NULL, "
                          "semester INTEGER NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL);"
                          "INSERT INTO opinions (uid, school_year, semester, text, created_at) VALUES ('x', 2025, 2, '예전 글', '2025-12-01');")
        con.commit()
        con.close()
        con = store.connect(db)
        try:
            self.assertEqual(records.latest_opinion(con, "x", 2025, 2)["text"], "예전 글")   # 예전 글은 담임 의견으로 이어짐
        finally:
            con.close()


if __name__ == "__main__":
    unittest.main()
