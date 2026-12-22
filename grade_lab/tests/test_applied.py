"""지원·결과 관리와 자료 올리기의 참고 자료 자리. 학생은 모두 가상."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import applied  # noqa: E402
import demo_data  # noqa: E402
import store  # noqa: E402
import test_records  # noqa: E402

A = {"period": "수시", "univ": "부산대", "dept": "간호학과", "track": "학생부교과", "name": "교과우수", "result": "결과 전"}


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = store.connect(Path(self.tmp.name) / "t.db")
        import records
        records.ensure(self.con)
        for i in range(1, 6):
            self.con.execute("INSERT INTO students (uid, name, entry_year, created_at) VALUES (?,?,2026,'2026-03-02')", (f"u{i}", f"가상{i}"))

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_add_update_remove(self):
        self.assertEqual(applied.entry_year(2027, 3), 2028)
        self.assertEqual(applied.entry_year(2026, 2), 2028)
        k = applied.add(self.con, "u1", A, 2028, 2.1, 5, 3.0)
        with self.assertRaises(ValueError):
            applied.add(self.con, "u1", A, 2028)                              # 같은 지원 두 번
        with self.assertRaises(ValueError):
            applied.add(self.con, "u1", dict(A, univ=" "), 2028)
        with self.assertRaises(ValueError):
            applied.add(self.con, "u1", dict(A, dept="약학부", track="아무거나"), 2028)
        with self.assertRaises(ValueError):
            applied.update(self.con, "u1", k, {"result": "불합격", "registered": "1"})   # 떨어진 곳에 등록 표시
        self.assertTrue(applied.update(self.con, "u1", k, {"result": "최종 합격", "registered": "1"}))
        self.assertFalse(applied.update(self.con, "u1", k, {"result": "최종 합격", "registered": "1"}))
        with self.assertRaises(ValueError):
            applied.update(self.con, "u2", k, {"result": "불합격"})                # 다른 학생의 지원
        a = applied.load(self.con, "u1")[0]
        self.assertEqual((a["result"], a["registered"], a["naesin"], a["scale"]), ("최종 합격", 1, 2.1, 5))
        applied.remove(self.con, "u1", k)
        self.assertEqual(applied.load(self.con, "u1"), [])
        self.assertEqual(len(applied.load(self.con, "u1", include_deleted=True)), 1)
        applied.remove(self.con, "u1", k, restore=True)
        self.assertEqual(len(applied.load(self.con, "u1")), 1)

    def test_summary_hides_small_groups(self):
        for i, (n, res) in enumerate([(1.8, "최종 합격"), (2.0, "추가 합격"), (2.4, "최종 합격"), (3.1, "불합격"), (3.3, "불합격")], start=1):
            applied.add(self.con, f"u{i}", dict(A, result=res), 2028, n, 5)
        applied.add(self.con, "u1", dict(A, univ="경북대", track="학생부종합", result="지원 안 함"), 2028, 1.8, 5)
        s = applied.summary(self.con, 2028)
        self.assertEqual((s["students"], s["passed"], s["all"]["n"]), (5, 3, 5))      # '지원 안 함'은 세지 않는다
        (key, t), = s["by_track"]
        self.assertEqual(key, ("수시", "학생부교과"))
        self.assertEqual((t["ok"], t["no"], t["ok_med"], t["no_med"]), (3, 2, 2.0, None))   # 불합격 2건: 내신을 적지 않는다
        h = applied.summary_html(s, applied.years(self.con))
        self.assertIn("60%", h)
        self.assertNotIn("가상", h)
        self.assertEqual(applied.summary(self.con, 2027)["all"]["n"], 0)


class Web(unittest.TestCase):
    setUpClass, tearDownClass = classmethod(test_records.Server.setUpClass.__func__), classmethod(test_records.Server.tearDownClass.__func__)
    raw, login_as = classmethod(test_records.Server.raw.__func__), classmethod(test_records.Server.login_as.__func__)
    post, get, count = test_records.Server.post, test_records.Server.get, test_records.Server.count

    def test_who_can_write_and_see(self):
        form = dict(A, uid=self.uid)
        self.assertEqual(self.post(self.math, "/applied/add", form)[0], 403)          # 교과 선생님은 못 적는다
        self.assertEqual(self.post(self.boss, "/applied/add", form)[0], 403)          # 관리자는 보기만
        st, _, loc = self.post(self.hr, "/applied/add", form)
        self.assertEqual(st, 303)
        self.assertIn("saved=a1#applied", loc)
        self.assertEqual(self.count("SELECT COUNT(*) FROM applications"), 1)
        k = self.count("SELECT id FROM applications")
        self.assertIn("이미 적은 지원", self.post(self.hr, "/applied/add", form)[1])
        self.assertEqual(self.post(self.hr, "/applied/update", {"uid": self.uid, "id": k, "result": "최종 합격", "registered": "1"})[0], 303)
        h = self.get(self.hr, f"/student?uid={self.uid}")[1]
        self.assertIn("id='applied'", h)
        self.assertIn("최종 합격 · 등록", h)
        self.assertIn("/applied/add", h)
        b = self.get(self.boss, f"/student?uid={self.uid}")[1]
        self.assertIn("최종 합격 · 등록", b)
        self.assertNotIn("/applied/add", b)
        self.assertNotIn("id='applied'", self.get(self.math, f"/student?uid={self.uid}")[1])
        # 반 화면과 학교 전체
        c = self.get(self.hr, "/applied?y=2026&g=2&c=1")
        self.assertEqual(c[0], 200)
        self.assertIn("부산대 간호학과", c[1])
        self.assertEqual(self.get(self.math, "/applied?y=2026&g=2&c=1")[0], 403)
        self.assertEqual(self.get(self.math, "/applied")[0], 403)
        a = self.get(self.hr, "/applied")
        self.assertEqual(a[0], 200)
        self.assertIn("수시 · 학생부교과", a[1])
        self.assertEqual(self.post(self.hr, "/applied/remove", {"uid": self.uid, "id": k})[0], 303)
        self.assertIn("지운 지원 1건", self.get(self.hr, f"/student?uid={self.uid}")[1])

    def test_upload_page_shows_reference_slots(self):
        h = self.get(self.boss, "/upload")[1]
        self.assertIn("한 번 올려 두는 참고 자료", h)
        self.assertEqual(h.count("아직 안 올림"), 2)
        con = store.connect(self.db)
        try:
            demo_data.add_courses(con)
        finally:
            con.close()
        h = self.get(self.boss, "/upload")[1]
        self.assertEqual(h.count("아직 안 올림"), 1)
        self.assertIn("대학 5곳", h)
        self.assertNotIn("한 번 올려 두는 참고 자료", self.get(self.hr, "/upload")[1])


if __name__ == "__main__":
    unittest.main()
