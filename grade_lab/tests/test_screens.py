"""화면 흐름 점검에서 찾은 문제와 새 기능(상담 한 장, 관심 대학, 학생 찾기). 모두 가상 자료."""
import re
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import accounts  # noqa: E402
import backup  # noqa: E402
import store  # noqa: E402
import test_records  # noqa: E402
import uploads  # noqa: E402

PW = test_records.PW
R = lambda hb, nm: {"hakbun": hb, "name": nm, "prev_hakbun": ""}  # noqa: E731
HIDDEN = r"<input type='hidden' form='login' name='(carry_\w+)' value='([^']*)'>"


class Flow(unittest.TestCase):
    setUpClass, tearDownClass = classmethod(test_records.Server.setUpClass.__func__), classmethod(test_records.Server.tearDownClass.__func__)
    raw, login_as = classmethod(test_records.Server.raw.__func__), classmethod(test_records.Server.login_as.__func__)
    post, get, count = test_records.Server.post, test_records.Server.get, test_records.Server.count

    # --- 로그인이 끝난 사이에 쓴 글 ---
    def test_text_survives_an_ended_login(self):
        form = dict(test_records.counsel_form(content="길게 쓴 <상담> 글"), uid=self.uid, token="예전")
        st, html_, _, _ = self.raw("POST", "/counsel", form, {"Cookie": "x=y"})
        self.assertEqual(st, 403)
        self.assertIn("쓴 글은 그대로", html_)
        import html as h
        carry = {k: h.unescape(v) for k, v in re.findall(HIDDEN, html_)}
        self.assertNotIn("carry_token", carry)
        # 비밀번호를 한 번 틀려도 글은 남는다
        st, html_, _, _ = self.raw("POST", "/login", dict(carry, login="hr21", password="틀림"))
        self.assertEqual((st, dict((k, h.unescape(v)) for k, v in re.findall(HIDDEN, html_))), (401, carry))
        n = self.count("SELECT COUNT(*) FROM counsels")
        st, html_, _, ck = self.raw("POST", "/login", dict(carry, login="hr21", password=PW))
        self.assertEqual(st, 200)
        self.assertTrue(ck)
        self.assertIn("길게 쓴 &lt;상담&gt; 글", html_)
        self.assertIn("아직 저장되지 않았습니다", html_)
        self.assertEqual(self.count("SELECT COUNT(*) FROM counsels"), n)       # 저절로 저장하지는 않는다
        # 권한 없는 선생님이 로그인하면 자기가 쓴 글만 돌려받고 학생 카드는 열리지 않는다
        st, html_, _, _ = self.raw("POST", "/login", dict(carry, login="pw2", password=PW))
        self.assertIn("길게 쓴", html_)
        self.assertNotIn("의견 · 상담", html_)

    def test_errors_are_korean_pages(self):
        st, html_, _ = self.get(self.hr, "/nowhere")
        self.assertEqual(st, 404)
        self.assertIn("처음으로", html_)
        self.assertNotIn("Error code", html_)

    # --- 기록 ---
    def test_audit_only_logs_what_happened(self):
        op = {"uid": self.uid, "year": 2026, "semester": 1, "kind": "담임", "subject": "", "text": "같은 글"}
        self.post(self.hr, "/opinion", op)
        n = self.count("SELECT COUNT(*) FROM audit WHERE action='opinion'")
        self.post(self.hr, "/opinion", op)
        self.assertEqual(self.count("SELECT COUNT(*) FROM audit WHERE action='opinion'"), n)
        st, html_, _ = self.post(self.hr, "/counsel/delete", {"uid": self.uid, "id": "99999"})
        self.assertIn("찾지 못했습니다", html_)
        self.assertEqual(self.count("SELECT COUNT(*) FROM audit WHERE action='counsel_delete' AND uid='%s'" % self.uid), 0)
        self.assertEqual(self.post(self.math, "/counsel", dict(test_records.counsel_form(), uid=self.uid))[0], 403)
        self.assertGreaterEqual(self.count("SELECT COUNT(*) FROM audit WHERE action='save_denied'"), 1)
        self.get(self.hr, "/class?y=2026&g=2&c=1")
        self.assertGreaterEqual(self.count("SELECT COUNT(*) FROM audit WHERE action='class'"), 1)

    def test_bad_assignment_saves_nothing(self):
        uid = self.count("SELECT id FROM users WHERE login='pw2'")
        n = self.count("SELECT COUNT(*) FROM assignments")
        for f in ({"class": "1,2,x"}, {"class": "-5"}, {"class": "1", "year": ""}):
            st, html_, _ = self.post(self.boss, "/admin/assign", dict({"user_id": uid, "year": "2026", "grade": "2", "kind": "담임"}, **f))
            self.assertEqual(st, 400)
            self.assertNotIn("invalid literal", html_)
        self.assertEqual(self.count("SELECT COUNT(*) FROM assignments"), n)

    def test_subject_name_is_shown_as_text(self):
        """과목 이름에 화면 코드가 섞여도 글자로만 보인다."""
        bad = "수<img src=x onerror=alert(1)>"
        def run(sql, *v):
            con = sqlite3.connect(self.db)
            con.execute(sql, v)
            con.commit()
            con.close()
        run("INSERT INTO opinions (uid, school_year, semester, text, created_at, kind, subject, author_id) VALUES (?,2026,2,'글','2026-11-01','교과',?,1)", self.uid, bad)
        try:
            html_ = self.get(self.boss, f"/student?uid={self.uid}")[1]
            self.assertIn("수&lt;img", html_)
            self.assertNotIn("<img src=x", html_)
        finally:
            run("DELETE FROM opinions WHERE subject=?", bad)

    def test_too_big_number_is_a_bad_request(self):
        self.assertEqual(self.get(self.boss, "/class?y=" + "9" * 30 + "&g=2&c=1")[0], 400)

    # --- 새 기능 ---
    def test_brief_shows_last_promise_only_to_those_allowed(self):
        self.post(self.hr, "/counsel", dict(test_records.counsel_form(agreed="매일 단어 서른 개"), uid=self.uid))
        st, html_, _ = self.get(self.hr, f"/brief?uid={self.uid}")
        self.assertEqual(st, 200)
        self.assertIn("매일 단어 서른 개", html_)
        st, html_, _ = self.get(self.math, f"/brief?uid={self.uid}")
        self.assertEqual(st, 200)
        self.assertNotIn("매일 단어", html_)
        self.assertNotIn("지난 상담에서", html_)
        pw2 = self.login_as("gone")                       # 맡은 일이 없는 선생님
        self.assertEqual(self.get(pw2, f"/brief?uid={self.uid}")[0], 403)

    def test_targets_saved_by_homeroom_only(self):
        form = {"uid": self.uid, "memo": "간호학과"}
        body = [("univ", "부산대"), ("univ", "경북대"), ("univ", "없는대")]
        from urllib.parse import urlencode
        import http.client

        def send(who):
            c = http.client.HTTPConnection("127.0.0.1", self.port)
            c.request("POST", "/target", urlencode(body + list(dict(form, token=who["token"]).items())),
                      {"Content-Type": "application/x-www-form-urlencoded", "Cookie": who["Cookie"]})
            return c.getresponse().status
        self.assertEqual(send(self.math), 403)
        self.assertEqual(send(self.hr), 303)
        _, html_, _ = self.get(self.hr, f"/student?uid={self.uid}")
        self.assertEqual(len(set(re.findall(r"name='univ' value='[^']+' aria-label='[^']+' checked", html_))), 2)
        _, html_, _ = self.get(self.math, f"/student?uid={self.uid}")        # 교과 선생님은 보기만
        self.assertNotIn("name='univ'", html_)
        self.assertIn("★", html_)
        self.assertIn("간호학과", self.get(self.hr, f"/brief?uid={self.uid}")[1])

    def test_find_only_shows_visible_students(self):
        from urllib.parse import quote
        self.assertIn(self.uid, self.get(self.hr, "/find?q=" + quote("가"))[1])
        self.assertIn("0명", self.get(self.login_as("gone"), "/find?q=" + quote("가"))[1])
        self.assertIn(self.uid, self.get(self.hr, "/find?q=2101")[1])

    def test_letter_without_scores_has_no_praise(self):
        _, html_, _ = self.get(self.hr, f"/letter?uid={self.uid}")
        self.assertIn("아직 저장된 성적 자료가 없습니다", html_)
        self.assertNotIn("꾸준히 공부하고 있습니다", html_)
        self.assertNotIn("이어 가면 좋겠습니다", html_)


class Data(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.t.name) / "t.db"
        self.con = store.connect(self.db)

    def tearDown(self):
        self.con.close()
        self.t.cleanup()

    def test_rename_link_twice_and_unlink(self):
        store.import_roster(self.con, 2025, [R("1101", "가"), R("1102", "나"), R("1103", "가")])
        self.assertEqual(len(store.import_roster(self.con, 2025, [R("1102", "너")])["pending"]), 1)
        self.assertEqual(store.pending(self.con)[0]["seat"], "나")
        store.link(self.con, 2025, "1102", "rename")
        self.assertEqual(self.con.execute("SELECT name FROM enrollments WHERE hakbun='1102'").fetchone()[0], "너")
        self.assertEqual(store.pending(self.con), [])
        store.import_roster(self.con, 2026, [R("2101", "가"), R("2102", "가")])
        a = self.con.execute("SELECT uid FROM enrollments WHERE hakbun='1101'").fetchone()[0]
        store.link(self.con, 2026, "2101", a)
        with self.assertRaises(ValueError):
            store.link(self.con, 2026, "2102", a)
        self.assertEqual(self.con.execute("SELECT uid FROM enrollments WHERE hakbun='2101'").fetchone()[0], a)
        store.unlink(self.con, 2026, "2101")
        self.assertEqual({p["hakbun"] for p in store.pending(self.con)}, {"2101", "2102"})
        with self.assertRaises(ValueError):
            store.unlink(self.con, 2025, "1102")          # 한 해뿐인 학생은 뗄 것이 없다

    def test_upload_messages(self):
        adm = {"id": accounts.add_user(self.con, "a", "관리", "pass-word-1", is_admin=True), "is_admin": 1, "assignments": []}
        up = lambda name, data: uploads.handle(self.con, self.db, adm, {"year": "2026"}, [(name, data)])[0]  # noqa: E731
        r = up("m.csv", "이름,번호\n가,1\n".encode())
        self.assertFalse(r["ok"])
        self.assertIn("읽은 학생이 없습니다", r["problems"][0])
        for name in ("x.pdf", "x.xlsx"):
            r = up(name, b"broken")
            self.assertFalse(r["ok"])
            self.assertNotRegex(r["problems"][0], "Root|zip file|--replace")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM audit WHERE action='upload_fail'").fetchone()[0], 3)

    def test_same_duty_once(self):
        i = accounts.add_user(self.con, "t", "선생", "pass-word-1")
        for _ in range(2):
            accounts.assign(self.con, i, 2026, "담임", 1, 2)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM assignments").fetchone()[0], 1)
        self.con.execute("DROP INDEX assignments_once")      # 예전 저장 파일에 이미 두 줄이 있던 경우
        self.con.execute("INSERT INTO assignments (user_id, school_year, kind, grade, class, subject) VALUES (?,2026,'담임',1,2,NULL)", (i,))
        self.con.commit()
        accounts.ensure(self.con)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM assignments").fetchone()[0], 1)

    def test_backup_keeps_days_and_reads_korean_notepad(self):
        out = Path(self.t.name) / "나스"
        out.mkdir()
        (Path(self.t.name) / backup.EXTRA_FILE).write_bytes(str(out).encode("cp949"))
        self.assertTrue(backup.backup(self.db, now=datetime(2026, 12, 1, 9))["extra"])
        for m in range(5):
            backup.backup(self.db, now=datetime(2026, 12, 2, 9, m), force=True, keep=3)
        backup.backup(self.db, now=datetime(2026, 12, 3, 9), keep=3)
        days = [p.name[7:17] for p in sorted(backup.backup_dir(self.db).glob("school_*.db"))]
        self.assertEqual(days, ["2026-12-01", "2026-12-02", "2026-12-03"])


if __name__ == "__main__":
    unittest.main()
