"""담임 의견·상담 기록 검증. 실행:  python -m unittest discover -s grade_lab/tests -v"""
import http.client
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
import records  # noqa: E402
import store  # noqa: E402


def counsel_form(**kw):
    f = {"day": "2026-11-20", "target": "학생", "method": "대면", "topic": "기말 준비", "content": "쉬운 문항 다시 풀기 약속", "agreed": "", "next_day": ""}
    f.update(kw)
    return f


class Records(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = store.connect(Path(self.tmp.name) / "t.db")
        store.import_roster(self.con, 2026, [{"hakbun": "2101", "name": "가", "prev_hakbun": ""}])
        self.uid = self.con.execute("SELECT uid FROM students").fetchone()[0]

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_opinion_versions_are_kept(self):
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
        for bad in ({"target": "선생님"}, {"method": "문자"}, {"day": "11/20"}, {"topic": ""}, {"next_day": "다음주"}):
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


class Server(unittest.TestCase):
    """실제 화면 프로그램을 띄워 저장 요청을 보내 본다."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        db = Path(cls.tmp.name) / "t.db"
        con = store.connect(db)
        store.import_roster(con, 2026, [{"hakbun": "2101", "name": "가", "prev_hakbun": ""}])
        cls.uid = con.execute("SELECT uid FROM students").fetchone()[0]
        con.close()
        cls.db = db
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(str(db)))
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def post(self, path, form, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        body = urlencode(form)
        h = {"Content-Type": "application/x-www-form-urlencoded"}
        h.update(headers or {})
        c.request("POST", path, body, h)
        r = c.getresponse()
        return r.status, r.read().decode("utf-8"), r.getheader("Location")

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.read().decode("utf-8")

    def count(self, sql):
        con = sqlite3.connect(self.db)
        try:
            return con.execute(sql).fetchone()[0]
        finally:
            con.close()

    def test_save_opinion_and_counsel(self):
        st, _, loc = self.post("/opinion", {"token": app.TOKEN, "uid": self.uid, "year": 2026, "semester": 2, "text": "성실함"})
        self.assertEqual(st, 303)
        self.assertIn("#records", loc)
        st, html_ = self.get(loc.split("#")[0])
        self.assertIn("성실함", html_)
        self.assertIn("담임 의견을 저장했습니다", html_)
        st, _, _ = self.post("/counsel", dict(counsel_form(), token=app.TOKEN, uid=self.uid))
        self.assertEqual(st, 303)
        self.assertGreaterEqual(self.count("SELECT COUNT(*) FROM counsels"), 1)

    def test_other_sites_cannot_save(self):
        before = self.count("SELECT COUNT(*) FROM opinions")
        st, _, _ = self.post("/opinion", {"token": "틀린값", "uid": self.uid, "year": 2026, "semester": 2, "text": "x"})
        self.assertEqual(st, 403)
        st, _, _ = self.post("/opinion", {"token": app.TOKEN, "uid": self.uid, "year": 2026, "semester": 2, "text": "x"},
                             {"Origin": "https://evil.example"})
        self.assertEqual(st, 403)
        self.assertEqual(self.count("SELECT COUNT(*) FROM opinions"), before)

    def test_bad_input_keeps_typed_text(self):
        st, html_, _ = self.post("/counsel", dict(counsel_form(day="어제", content="지우면 안 되는 긴 상담 내용"), token=app.TOKEN, uid=self.uid))
        self.assertEqual(st, 200)
        self.assertIn("저장하지 못했습니다", html_)
        self.assertIn("지우면 안 되는 긴 상담 내용", html_)

    def test_typed_text_is_escaped(self):
        self.post("/counsel", dict(counsel_form(content="<script>alert(1)</script>"), token=app.TOKEN, uid=self.uid))
        _, html_ = self.get(f"/student?uid={self.uid}")
        self.assertNotIn("<script>alert(1)", html_)
        self.assertIn("&lt;script&gt;alert(1)", html_)


if __name__ == "__main__":
    unittest.main()
