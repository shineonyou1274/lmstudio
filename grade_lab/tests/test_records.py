"""담임·교과 의견, 상담 기록, 로그인·권한 검증. 실행:  python -m unittest discover -s grade_lab/tests -v"""
import http.client
import re
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import accounts  # noqa: E402
import app  # noqa: E402
import records  # noqa: E402
import store  # noqa: E402


def counsel_form(**kw):
    f = {"day": "2026-11-20", "target": "학생", "method": "대면", "topic": "기말 준비", "content": "쉬운 문항 다시 풀기 약속", "agreed": "", "next_day": ""}
    f.update(kw)
    return f


class Records(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.con = store.connect(Path(self.tmp.name) / "t.db")
        store.import_roster(self.con, 2026, [{"hakbun": "2101", "name": "가", "prev_hakbun": ""}])
        self.uid = self.con.execute("SELECT uid FROM students").fetchone()[0]

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_opinion_versions_are_kept(self):
        with self.assertRaises(ValueError):          # 빈 칸으로 저장 단추를 눌러도 빈 의견을 만들지 않는다
            records.save_opinion(self.con, self.uid, 2026, 2, "  ")
        self.assertIsNotNone(records.save_opinion(self.con, self.uid, 2026, 2, "첫 글"))
        self.assertIsNone(records.save_opinion(self.con, self.uid, 2026, 2, "첫 글"))     # 같으면 새 판을 만들지 않음
        records.save_opinion(self.con, self.uid, 2026, 2, "고친 글")
        self.assertEqual(records.latest_opinion(self.con, self.uid, 2026, 2)["text"], "고친 글")
        self.assertEqual([h["text"] for h in records.opinion_history(self.con, self.uid)], ["고친 글", "첫 글"])
        self.assertIsNone(records.latest_opinion(self.con, self.uid, 2026, 1))
        with self.assertRaises(ValueError):
            records.save_opinion(self.con, self.uid, 2026, 3, "x")
        with self.assertRaises(ValueError):
            records.save_opinion(self.con, self.uid, 2026, 2, "가" * 5001)

    def test_counsel_validate_edit_delete_restore(self):
        for bad in ({"target": "선생님"}, {"method": "문자"}, {"day": "11/20"}, {"topic": ""}, {"next_day": "다음주"}, {"day": "2026-11-20", "next_day": "2026-11-01"}):
            with self.assertRaises(ValueError, msg=bad):
                records.save_counsel(self.con, self.uid, counsel_form(**bad))
        cid = records.save_counsel(self.con, self.uid, counsel_form())
        records.save_counsel(self.con, self.uid, counsel_form(topic="진로"), cid)
        self.assertEqual(records.counsels(self.con, self.uid)[0]["topic"], "진로")
        records.delete_counsel(self.con, self.uid, cid)
        self.assertEqual(records.counsels(self.con, self.uid), [])
        self.assertEqual(len(records.counsels(self.con, self.uid, include_deleted=True)), 1)   # 지워도 남아 있음
        records.delete_counsel(self.con, self.uid, cid, restore=True)
        self.assertEqual(len(records.counsels(self.con, self.uid)), 1)

    def test_due_followups(self):
        today = date(2026, 11, 28)
        records.save_counsel(self.con, self.uid, counsel_form(next_day=(today + timedelta(days=3)).isoformat()))
        due = records.due_followups(self.con, [self.uid], today)
        self.assertEqual(due[0]["days_left"], 3)
        self.assertEqual(records.due_followups(self.con, [self.uid], today - timedelta(days=10)), [])

    def test_current_term(self):
        self.assertEqual(records.current_term(date(2026, 4, 1)), (2026, 1))
        self.assertEqual(records.current_term(date(2026, 11, 28)), (2026, 2))
        self.assertEqual(records.current_term(date(2027, 2, 10)), (2026, 2))


PW = "pass-word-123"


class Server(unittest.TestCase):
    """실제 화면 프로그램을 띄워 로그인하고 저장 요청을 보내 본다."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        db = Path(cls.tmp.name) / "t.db"
        con = store.connect(db)
        store.import_roster(con, 2026, [{"hakbun": "2101", "name": "가", "prev_hakbun": ""},
                                        {"hakbun": "2201", "name": "나", "prev_hakbun": ""}])
        cls.uid = con.execute("SELECT uid FROM enrollments WHERE hakbun='2101'").fetchone()[0]
        cls.uid2 = con.execute("SELECT uid FROM enrollments WHERE hakbun='2201'").fetchone()[0]
        hr = accounts.add_user(con, "hr21", "담임", PW, must_change=False)
        accounts.assign(con, hr, 2026, "담임", 2, 1)
        m = accounts.add_user(con, "math", "수학", PW, must_change=False)
        accounts.assign(con, m, 2026, "교과", 2, 1, "수학")
        accounts.add_user(con, "new", "새 선생님", PW, must_change=True)
        accounts.add_user(con, "lock", "잠김", PW, must_change=False)
        accounts.add_user(con, "boss", "정보부장", PW, is_admin=True, must_change=False)
        accounts.add_user(con, "gone", "떠날 선생님", PW, must_change=False)
        accounts.add_user(con, "pw2", "비번바꿈", PW, must_change=False)
        # 지난해 명부(가·나는 작년 1학년 1반) + 작년 1-1 담임
        store.import_roster(con, 2025, [{"hakbun": "1101", "name": "가", "prev_hakbun": ""},
                                        {"hakbun": "1102", "name": "나", "prev_hakbun": ""}])
        h11 = accounts.add_user(con, "hr11", "작년담임", PW, must_change=False)
        accounts.assign(con, h11, 2025, "담임", 1, 1)
        con.close()
        cls.db = db
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(str(db)))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.hr = cls.login_as("hr21")
        cls.math = cls.login_as("math")
        cls.boss = cls.login_as("boss")
        cls.hr11 = cls.login_as("hr11")

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    @classmethod
    def raw(cls, method, path, form=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", cls.port)
        h = {"Content-Type": "application/x-www-form-urlencoded"}
        h.update(headers or {})
        c.request(method, path, urlencode(form) if form is not None else None, h)
        r = c.getresponse()
        return r.status, r.read().decode("utf-8"), r.getheader("Location"), r.getheader("Set-Cookie")

    @classmethod
    def login_as(cls, login, pw=PW):
        st, _, _, ck = cls.raw("POST", "/login", {"login": login, "password": pw})
        assert st == 303, st
        sid = ck.split(";")[0]
        # 화면에서 저장 요청용 비밀값을 읽는다
        _, html_, _, _ = cls.raw("GET", "/", headers={"Cookie": sid})
        tok = re.search(r"name='token' value='([^']+)'", html_).group(1)
        return {"Cookie": sid, "token": tok}

    def post(self, who, path, form, headers=None):
        st, html_, loc, _ = self.raw("POST", path, dict(form, token=who["token"]), dict({"Cookie": who["Cookie"]}, **(headers or {})))
        return st, html_, loc

    def get(self, who, path):
        st, html_, loc, _ = self.raw("GET", path, headers={"Cookie": who["Cookie"]} if who else {})
        return st, html_, loc

    def count(self, sql):
        con = sqlite3.connect(self.db)
        try:
            return con.execute(sql).fetchone()[0]
        finally:
            con.close()

    def test_must_log_in(self):
        st, _, loc = self.get(None, f"/student?uid={self.uid}")
        self.assertEqual(st, 303)
        self.assertTrue(loc.startswith("/login"))
        st, html_, _, _ = self.raw("POST", "/login", {"login": "hr21", "password": "틀림"})
        self.assertEqual(st, 401)
        self.assertIn("맞지 않습니다", html_)

    def test_every_teacher_sees_every_student(self):
        st, html_, _ = self.get(self.hr, "/")
        self.assertIn("내가 맡은 반", html_)
        self.assertIn("2학년 2반", self.get(self.hr, "/classes")[1])
        self.assertEqual(self.get(self.hr, f"/student?uid={self.uid2}")[0], 200)
        self.assertEqual(self.get(self.math, "/class?y=2026&g=2&c=2")[0], 200)
        self.assertGreaterEqual(self.count("SELECT COUNT(*) FROM audit WHERE action='view'"), 1)
        _, html_, _ = self.get(self.hr, f"/student?uid={self.uid2}")
        self.assertNotIn("<b>상담 기록</b>", html_)           # 다른 반 학생의 상담 기록은 보이지 않음
        self.assertEqual(self.post(self.hr, "/counsel", dict(counsel_form(), uid=self.uid2))[0], 403)

    def test_save_opinion_and_counsel(self):
        st, _, loc = self.post(self.hr, "/opinion", {"uid": self.uid, "year": 2026, "semester": 2, "kind": "담임", "subject": "", "text": "성실함"})
        self.assertEqual(st, 303)
        self.assertIn("#records", loc)
        st, html_, _ = self.get(self.hr, loc.split("#")[0])
        self.assertIn("성실함", html_)
        self.assertIn("담임 의견을 저장했습니다", html_)
        st, _, _ = self.post(self.hr, "/counsel", dict(counsel_form(), uid=self.uid))
        self.assertEqual(st, 303)
        self.assertGreaterEqual(self.count("SELECT COUNT(*) FROM counsels WHERE author_id IS NOT NULL"), 1)

    def test_subject_teacher_writes_subject_opinion_only(self):
        st, _, _ = self.post(self.math, "/opinion", {"uid": self.uid, "year": 2026, "semester": 2, "kind": "교과", "subject": "수학", "text": "풀이 과정이 꼼꼼함"})
        self.assertEqual(st, 303)
        before = self.count("SELECT COUNT(*) FROM opinions")
        self.assertEqual(self.post(self.math, "/opinion", {"uid": self.uid, "year": 2026, "semester": 2, "kind": "담임", "subject": "", "text": "x"})[0], 403)
        self.assertEqual(self.post(self.math, "/opinion", {"uid": self.uid, "year": 2026, "semester": 2, "kind": "교과", "subject": "영어", "text": "x"})[0], 403)
        self.assertEqual(self.post(self.math, "/counsel", dict(counsel_form(), uid=self.uid))[0], 403)
        self.assertEqual(self.count("SELECT COUNT(*) FROM opinions"), before)
        _, html_, _ = self.get(self.math, f"/student?uid={self.uid}")
        self.assertNotIn("<b>상담 기록</b>", html_)          # 교과 선생님에게는 상담 기록이 보이지 않음
        self.assertIn("교과 · 수학", html_)
        _, html_, _ = self.get(self.hr, f"/student?uid={self.uid}")
        self.assertIn("풀이 과정이 꼼꼼함", html_)          # 담임은 교과 의견을 함께 본다

    def test_other_sites_cannot_save(self):
        before = self.count("SELECT COUNT(*) FROM opinions")
        form = {"uid": self.uid, "year": 2026, "semester": 2, "kind": "담임", "subject": "", "text": "x"}
        st, _, _, _ = self.raw("POST", "/opinion", dict(form, token="틀린값"), {"Cookie": self.hr["Cookie"]})
        self.assertEqual(st, 403)
        self.assertEqual(self.post(self.hr, "/opinion", form, {"Origin": "https://evil.example"})[0], 403)
        st, _, _, _ = self.raw("POST", "/opinion", dict(form, token=self.hr["token"]))    # 로그인 없이
        self.assertEqual(st, 403)
        self.assertEqual(self.count("SELECT COUNT(*) FROM opinions"), before)

    def test_browser_origin_is_accepted(self):
        # 실제 브라우저처럼 Origin을 붙여도 로그인·저장이 되어야 한다
        here = {"Origin": f"http://127.0.0.1:{self.port}"}
        self.assertEqual(self.raw("POST", "/login", {"login": "hr21", "password": PW}, here)[0], 303)
        form = {"uid": self.uid, "year": 2026, "semester": 1, "kind": "담임", "subject": "", "text": "브라우저에서 저장"}
        self.assertEqual(self.post(self.hr, "/opinion", form, here)[0], 303)
        self.assertEqual(self.raw("POST", "/login", {"login": "hr21", "password": PW}, {"Origin": "null"})[0], 403)

    def test_bad_input_keeps_typed_text(self):
        st, html_, _ = self.post(self.hr, "/counsel", dict(counsel_form(day="어제", content="지우면 안 되는 긴 상담 내용"), uid=self.uid))
        self.assertEqual(st, 200)
        self.assertIn("저장하지 못했습니다", html_)
        self.assertIn("지우면 안 되는 긴 상담 내용", html_)

    def test_typed_text_is_escaped(self):
        self.post(self.hr, "/counsel", dict(counsel_form(content="<script>alert(1)</script>"), uid=self.uid))
        _, html_, _ = self.get(self.hr, f"/student?uid={self.uid}")
        self.assertNotIn("<script>alert(1)", html_)
        self.assertIn("&lt;script&gt;alert(1)", html_)

    def test_first_login_must_change_password(self):
        who = {"Cookie": self.raw("POST", "/login", {"login": "new", "password": PW})[3].split(";")[0]}
        st, html_, loc = self.get(who, "/")
        self.assertEqual((st, loc), (303, "/password"))
        _, html_, _ = self.get(who, "/password")
        who["token"] = re.search(r"name='token' value='([^']+)'", html_).group(1)
        self.assertEqual(self.post(who, "/password", {"old": PW, "new": "short", "new2": "short"})[0], 400)
        self.assertEqual(self.post(who, "/password", {"old": PW, "new": "new-pass-456", "new2": "new-pass-456"})[0], 303)
        self.assertEqual(self.get(who, "/")[0], 200)

    def test_lock_after_failures_and_logout(self):
        for _ in range(accounts.LOCK_AFTER):
            self.raw("POST", "/login", {"login": "lock", "password": "틀림"})
        st, html_, _, _ = self.raw("POST", "/login", {"login": "lock", "password": PW})
        self.assertEqual(st, 401)
        self.assertIn("잠시 잠겼습니다", html_)
        who = self.login_as("hr21")
        self.assertEqual(self.post(who, "/logout", {})[0], 303)
        self.assertEqual(self.get(who, "/password")[0], 303)         # 로그아웃하면 다시 로그인해야 함
        self.assertEqual(self.get(self.hr, "/")[0], 200)      # 다른 로그인은 그대로

    # --- 검수에서 찾은 문제 ---
    def test_last_years_homeroom_cannot_see_this_years_counsel(self):
        soon = (date.today() + timedelta(days=1)).isoformat()
        self.post(self.hr, "/counsel", dict(counsel_form(topic="올해비밀주제", next_day=soon), uid=self.uid))
        _, html_, _ = self.get(self.hr11, "/class?y=2025&g=1&c=1")
        self.assertNotIn("올해비밀주제", html_)
        self.assertNotIn("다가온 상담", html_)
        self.assertNotIn(">확인일</span>", html_)
        _, html_, _ = self.get(self.hr, "/class?y=2026&g=2&c=1")
        self.assertIn("올해비밀주제", html_)                      # 지금 담임은 본다

    def test_next_cannot_leave_the_site(self):
        for bad in ("//evil.com", "/\\evil.com", "/\t/evil.com", "https://evil.com", "/x\r\nSet-Cookie: a=b"):
            st, _, loc, ck = self.raw("POST", "/login", {"login": "hr21", "password": PW, "next": bad})
            self.assertEqual((st, loc), (303, "/"), bad)
        st, _, loc, _ = self.raw("POST", "/login", {"login": "hr21", "password": PW, "next": f"/student?uid={self.uid}"})
        self.assertEqual(loc, f"/student?uid={self.uid}")

    def test_bad_requests_get_clear_answers(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.putrequest("POST", "/login")
        c.putheader("Content-Length", "-1")
        c.endheaders()
        self.assertEqual(c.getresponse().status, 400)
        # 로그인 없이 큰 파일을 올리면 읽기 전에 거절
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("POST", "/upload", b"x" * 1000, {"Content-Type": "multipart/form-data; boundary=x"})
        self.assertEqual(c.getresponse().status, 403)
        self.assertEqual(self.post(self.hr, "/opinion", {"uid": self.uid, "year": "abc", "semester": 1, "kind": "담임", "subject": "", "text": "x"})[0], 400)
        self.assertEqual(self.post(self.hr, "/counsel/delete", {"uid": self.uid})[0], 400)
        self.assertEqual(self.get(self.hr, "/student?uid=" + quote("없는학생"))[0], 404)

    def test_password_change_ends_other_logins(self):
        a = self.login_as("pw2")
        b = self.login_as("pw2")
        self.assertEqual(self.post(a, "/password", {"old": PW, "new": "new-pass-789", "new2": "new-pass-789"})[0], 303)
        self.assertEqual(self.get(a, "/")[0], 200)                 # 바꾼 사람은 그대로
        self.assertEqual(self.get(b, "/password")[0], 303)                 # 다른 곳의 로그인은 끝남

    def test_letter_names_the_real_homeroom(self):
        _, html_, _ = self.get(self.hr, f"/letter?uid={self.uid2}")     # 2-2 학생: 담임 배정이 없다
        self.assertNotIn("<br>담임 담임", html_)
        _, html_, _ = self.get(self.math, f"/letter?uid={self.uid}")    # 2-1 학생: 담임은 hr21
        self.assertIn("<br>담임 담임", html_)

    # --- 관리자 화면 ---
    def test_roster_check_page_links_new_student(self):
        con = store.connect(self.db)
        store.import_roster(con, 2027, [{"hakbun": "3105", "name": "라", "prev_hakbun": ""}])   # 작년 명부에 없는 학생
        con.close()
        self.assertEqual(self.get(self.hr, "/admin/roster")[0], 403)
        st, html_, _ = self.get(self.boss, "/admin/roster")
        self.assertEqual(st, 200)
        self.assertIn("3105", html_)
        self.assertIn("새 학생(전입생)으로 등록", html_)
        self.assertIn("이 학생과 잇기", html_)          # 작년 2학년 중 아직 안 이어진 학생이 후보로 나온다
        self.assertEqual(self.post(self.hr, "/admin/link", {"year": 2027, "hakbun": "3105", "uid": "new"})[0], 403)
        st, _, loc = self.post(self.boss, "/admin/link", {"year": 2027, "hakbun": "3105", "uid": "new"})
        self.assertEqual(st, 303)
        self.assertTrue(loc.startswith("/admin/roster"))
        self.assertEqual(self.count("SELECT COUNT(*) FROM roster_pending WHERE school_year=2027"), 0)
        self.assertEqual(self.count("SELECT COUNT(*) FROM enrollments WHERE school_year=2027 AND hakbun='3105'"), 1)

    def test_admin_pages_are_admin_only(self):
        self.assertEqual(self.get(self.boss, "/admin")[0], 200)
        self.assertEqual(self.get(self.boss, "/admin/audit")[0], 200)
        self.assertEqual(self.get(self.hr, "/admin")[0], 403)
        self.assertEqual(self.post(self.hr, "/admin/user/add", {"login": "x", "name": "x"})[0], 403)
        self.assertEqual(self.count("SELECT COUNT(*) FROM users WHERE login='x'"), 0)

    def test_admin_adds_teachers(self):
        st, html_, _ = self.post(self.boss, "/admin/user/add", {"login": "kim", "name": "김선생"})
        self.assertEqual(st, 200)
        pw = re.search(r"<code>([a-z0-9]{10})</code>", html_).group(1)       # 임시 비밀번호가 한 번 보인다
        self.assertEqual(self.raw("POST", "/login", {"login": "kim", "password": pw})[0], 303)
        pasted = "아이디\t이름\t학년도\t구분\t학년\t반\t과목\nlee\t이선생\t2026\t교과\t2\t1,2\t영어\nkim\t김선생\t2026\t담임\t2\t2\t"
        st, html_, _ = self.post(self.boss, "/admin/import", {"text": pasted})
        self.assertEqual(st, 200)
        self.assertIn("새 계정 1개, 맡은 일 3건", html_)
        kid = self.count("SELECT id FROM users WHERE login='kim'")
        self.assertEqual(self.post(self.boss, "/admin/assign", {"user_id": kid, "year": 2026, "kind": "교과", "grade": 2, "class": "3", "subject": "국어"})[0], 303)
        self.assertEqual(self.count(f"SELECT COUNT(*) FROM assignments WHERE user_id={kid}"), 2)
        aid = self.count(f"SELECT id FROM assignments WHERE user_id={kid} AND kind='교과'")
        self.assertEqual(self.post(self.boss, "/admin/unassign", {"id": aid})[0], 303)
        self.assertEqual(self.count(f"SELECT COUNT(*) FROM assignments WHERE user_id={kid}"), 1)
        self.assertEqual(self.post(self.boss, "/admin/assign", {"user_id": kid, "year": 2026, "kind": "교과", "grade": 2, "class": "3"})[0], 400)  # 과목 빠짐

    def test_admin_blocks_and_resets(self):
        gone = self.login_as("gone")
        gid = self.count("SELECT id FROM users WHERE login='gone'")
        self.assertEqual(self.post(self.boss, "/admin/active", {"user_id": gid, "on": 0})[0], 303)
        self.assertEqual(self.get(gone, "/password")[0], 303)                                  # 막으면 바로 로그아웃
        self.assertEqual(self.raw("POST", "/login", {"login": "gone", "password": PW})[0], 401)
        self.post(self.boss, "/admin/active", {"user_id": gid, "on": 1})
        st, html_, _ = self.post(self.boss, "/admin/reset", {"user_id": gid})
        pw = re.search(r"<code>([a-z0-9]{10})</code>", html_).group(1)
        self.assertEqual(self.raw("POST", "/login", {"login": "gone", "password": PW})[0], 401)   # 예전 비밀번호는 안 됨
        self.assertEqual(self.raw("POST", "/login", {"login": "gone", "password": pw})[0], 303)
        bid = self.count("SELECT id FROM users WHERE login='boss'")
        self.assertEqual(self.post(self.boss, "/admin/active", {"user_id": bid, "on": 0})[0], 400)    # 자기 자신은 못 막음
        self.assertEqual(self.post(self.boss, "/admin/admin", {"user_id": bid, "on": 0})[0], 400)     # 마지막 관리자

    def test_audit_shows_who_opened_a_student(self):
        self.get(self.math, f"/student?uid={self.uid2}")
        _, html_, _ = self.get(self.boss, f"/admin/audit?uid={self.uid2}")
        self.assertIn("수학", html_)
        self.assertIn("학생 카드 열람", html_)
        mid = self.count("SELECT id FROM users WHERE login='math'")
        _, html_, _ = self.get(self.boss, f"/admin/audit?user_id={mid}&action=view")
        self.assertIn("나", html_)

    # --- 자료 올리기 ---
    def upload(self, who, files, fields=None, headers=None):
        b = "----gradelabtest"
        parts = []
        for k, v in dict(fields or {}, token=who["token"]).items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for name, data in files:
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                         f'Content-Type: application/octet-stream\r\n\r\n'.encode() + data + b"\r\n")
        body = b"".join(parts) + f"--{b}--\r\n".encode()
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("POST", "/upload", body, dict({"Content-Type": f"multipart/form-data; boundary={b}", "Cookie": who["Cookie"]}, **(headers or {})))
        r = c.getresponse()
        return r.status, r.read().decode("utf-8")

    def test_upload_page_and_permissions(self):
        st, html_, _ = self.get(self.hr, "/upload")
        self.assertEqual(st, 200)
        self.assertIn("끌어다 놓거나", html_)
        self.assertEqual(self.get(self.math, "/upload")[0], 403)          # 교과만 맡은 선생님은 올리지 않음
        self.assertEqual(self.upload(self.math, [("a.pdf", b"x")])[0], 403)
        st, html_ = self.upload(self.hr, [("메모.txt", b"hello")])
        self.assertEqual(st, 200)
        self.assertIn("만 올릴 수 있습니다", html_)
        st, html_ = self.upload(self.hr, [("명부.csv", "학번,이름\n2101,가\n".encode())], {"year": "2026"})
        self.assertIn("관리자만", html_)
        st, html_ = self.upload(self.hr, [("깨진.pdf", b"%PDF-1.4 not really")])
        self.assertEqual(st, 200)
        self.assertIn("읽지 못해", html_)
        tmp = Path(self.db).parent / "올린파일_임시"
        self.assertEqual(list(tmp.glob("*")), [])                          # 올린 파일은 남기지 않음

    def test_only_admin_can_replace_scores(self):
        _, html_, _ = self.get(self.hr, "/upload")
        self.assertNotIn("name='replace'", html_)
        _, html_, _ = self.get(self.boss, "/upload")
        self.assertIn("name='replace'", html_)

    def test_upload_real_pdf(self):
        pdf = ROOT / "tests" / "fixtures" / "tongjipyo_sample.pdf"
        st, html_ = self.upload(self.boss, [("2반_통지표.pdf", pdf.read_bytes())])
        self.assertEqual(st, 200)
        self.assertIn("2026년 10월 고2", html_)
        self.assertIn("저장하지 않음", html_)        # 명부에 없는 가상 학생은 보류된다
        self.assertGreaterEqual(self.count("SELECT COUNT(*) FROM audit WHERE action='upload'"), 1)


if __name__ == "__main__":
    unittest.main()


class CloudMode(unittest.TestCase):
    """클라우드(https 문지기 뒤)에서: 쿠키 Secure, HSTS, 문지기가 알려 준 주소로 로그인 실패를 센다."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        db = Path(cls.tmp.name) / "c.db"
        con = store.connect(db)
        accounts.add_user(con, "t1", "선생님", PW, must_change=False)
        con.close()
        app.CLOUD, app.SECURE = True, "; Secure"
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(str(db)))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        app.CLOUD, app.SECURE = False, ""
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def login(self, pw, ip, who="t1"):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("POST", "/login", urlencode({"login": who, "password": pw}),
                  {"Content-Type": "application/x-www-form-urlencoded", "X-Forwarded-For": ip})
        r = c.getresponse()
        r.read()
        return r.status, r.getheader("Set-Cookie") or "", r.getheader("Strict-Transport-Security")

    def test_secure_cookie_and_hsts(self):
        st, ck, _ = self.login(PW, "203.0.113.5")
        self.assertEqual(st, 303)
        self.assertIn("Secure", ck)
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", "/login")
        r = c.getresponse()
        r.read()
        self.assertIn("max-age", r.getheader("Strict-Transport-Security") or "")

    def test_one_place_trying_many_times_is_blocked(self):
        for i in range(accounts.IP_LIMIT):                # 아이디를 바꿔 가며 시도(아이디 하나 잠금으로는 못 막는 공격)
            self.login("틀림", "198.51.100.7", who=f"guess{i}")
        self.assertEqual(self.login(PW, "198.51.100.7")[0], 401)        # 그 곳은 맞는 비밀번호도 잠시 막힘
        self.assertEqual(self.login(PW, "203.0.113.9")[0], 303)         # 다른 곳은 그대로
