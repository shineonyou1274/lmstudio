"""나이스 학년이력(반별 명렬) PDF 읽기와 명부 넣기. 가상 PDF."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import accounts  # noqa: E402
import hakjeok  # noqa: E402
import store  # noqa: E402
import uploads  # noqa: E402

PDF = ROOT / "tests" / "fixtures" / "hakjeok_sample.pdf"
R = lambda hb, nm: {"hakbun": hb, "name": nm, "prev_hakbun": ""}  # noqa: E731


def stu(name, *hist):
    g, c, n = hist[-1]
    return {"name": name, "grade": g, "class": c, "number": n, "history": list(hist)}


class Read(unittest.TestCase):
    def test_read(self):
        self.assertTrue(hakjeok.is_history(PDF))
        self.assertFalse(hakjeok.is_history(ROOT / "tests" / "fixtures" / "saenggibu_sample.pdf"))
        r = hakjeok.read_pdf(PDF)
        self.assertEqual((r["year"], r["problems"], len(r["students"])), (2026, [], 5))
        self.assertEqual(r["students"][2], stu("박연습", (1, 1, 9), (1, 3, 30), (2, 1, 3)))      # 쪽을 넘어간 학생
        self.assertNotIn("담임", str(r))
        self.assertNotIn("가상교사", str(r))

    def test_school_year(self):
        self.assertEqual([hakjeok.school_year(s) for s in ("2027.02.10.", "2027.03.02.", "")], [2026, 2027, None])


class Save(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.t.name) / "t.db"
        self.con = store.connect(self.db)

    def tearDown(self):
        self.con.close()
        self.t.cleanup()

    def uid(self, y, hb):
        r = self.con.execute("SELECT uid FROM enrollments WHERE school_year=? AND hakbun=?", (y, hb)).fetchone()
        return r and r[0]

    def test_links_by_seat_even_with_same_names(self):
        store.import_roster(self.con, 2025, [R("1105", "김가상"), R("1208", "김가상"), R("1207", "이모의")])
        rep = store.import_history(self.con, 2026, hakjeok.read_pdf(PDF)["students"])
        self.assertEqual((rep["linked"], rep["new"], rep["pending"], rep["past"]), (3, 2, [], 1))
        self.assertEqual(self.uid(2026, "2101"), self.uid(2025, "1105"))
        self.assertEqual(self.uid(2026, "2104"), self.uid(2025, "1208"))
        self.assertEqual(self.uid(2026, "2103"), self.uid(2025, "1330"))      # 지난해 마지막 자리
        self.assertIsNone(self.uid(2025, "1109"))
        self.assertEqual(store.import_history(self.con, 2026, hakjeok.read_pdf(PDF)["students"])["already"], 5)

    def test_new_grade_three_classes(self):
        store.import_history(self.con, 2026, [stu("가", (1, 1, 1), (2, 1, 1)), stu("나", (1, 1, 2), (2, 1, 2))])
        was = self.uid(2026, "2102")
        rep = store.import_history(self.con, 2027, [stu("나", (1, 1, 2), (2, 1, 2), (3, 4, 1))])
        self.assertEqual((rep["linked"], self.uid(2027, "3401")), (1, was))

    def test_seats_swapped_and_departed(self):
        store.import_history(self.con, 2026, [stu("가", (1, 1, 1), (2, 1, 1)), stu("나", (1, 1, 2), (2, 1, 2)), stu("다", (1, 1, 3), (2, 1, 3))])
        a, b = self.uid(2026, "2101"), self.uid(2026, "2102")
        rep = store.import_history(self.con, 2026, [stu("나", (1, 1, 2), (2, 1, 1)), stu("가", (1, 1, 1), (2, 1, 3))])
        self.assertEqual((len(rep["moved"]), rep["left"]), (2, [("2103", "다")]))
        self.assertEqual((self.uid(2026, "2101"), self.uid(2026, "2103")), (b, a))

    def test_student_returning_to_another_seat_is_the_same_student(self):
        """반마다 따로 올리면 잠시 자리를 비운 학생이 생긴다. 새 학생으로 만들면 그 학생의 성적이 사라져 보인다."""
        store.import_history(self.con, 2026, [stu("가", (1, 1, 1), (2, 1, 1)), stu("전입", (2, 2, 1))])
        was = self.uid(2026, "2201")
        store.import_history(self.con, 2026, [stu("가", (1, 1, 1), (2, 1, 1), (2, 2, 1))])
        store.import_history(self.con, 2026, [stu("전입", (2, 2, 1), (2, 1, 1))])
        self.assertEqual(self.uid(2026, "2101"), was)
        # 옮기기 전 자리를 모르면 새로 만들지 않고 묻고, 떠난 학생도 후보로 보여 준다
        store.import_history(self.con, 2026, [stu("나", (1, 1, 2), (2, 1, 2)), stu("다", (2, 2, 2))])
        gone = self.uid(2026, "2202")
        store.import_history(self.con, 2026, [stu("나", (1, 1, 2), (2, 2, 2))])
        store.import_history(self.con, 2026, [stu("다", (2, 1, 5))])
        p = store.pending(self.con)[0]
        self.assertEqual((p["hakbun"], p["cands"][0]["uid"]), ("2105", gone))
        store.link(self.con, 2026, "2105", gone)
        self.assertEqual(self.uid(2026, "2105"), gone)

    def test_unsure_cases_are_asked(self):
        store.import_roster(self.con, 2026, [R("2101", "가"), R("2102", "나")])
        rep = store.import_history(self.con, 2026, [stu("가", (1, 1, 1), (2, 1, 9)), stu("너", (1, 1, 2), (2, 1, 2))])
        self.assertEqual((rep["new"], len(rep["pending"])), (0, 2))
        self.assertEqual({p["hakbun"] for p in store.pending(self.con)}, {"2109", "2102"})
        # 지난해 기록과 올해 기록이 따로 만들어진 같은 학생: 한쪽 성적이 떨어지지 않게 묻는다
        store.import_roster(self.con, 2025, [R("1301", "라"), R("1302", "라")])
        store.import_roster(self.con, 2026, [R("2105", "라")])
        self.con.execute("DELETE FROM roster_pending")
        self.con.execute("INSERT INTO students VALUES ('X','라',2025,'')")
        store._enroll(self.con, 2026, "X", 2, 1, 5, "2105", "라")
        rep = store.import_history(self.con, 2026, [stu("라", (1, 3, 1), (2, 1, 5))])
        self.assertEqual((len(rep["pending"]), self.uid(2026, "2105")), (1, "X"))

    def test_links_to_next_years_roster_by_name(self):
        # 다음 학년도 명부를 먼저 넣은 뒤 지난 학년 자료를 올리는 경우: 이름이 하나뿐이면 같은 학생으로 잇는다
        store.import_roster(self.con, 2027, [R("3201", "가"), R("3202", "나"), R("3203", "다"), R("3204", "다")])
        rep = store.import_history(self.con, 2026, [stu("가", (1, 1, 1), (2, 1, 1)), stu("나", (2, 1, 2)), stu("다", (2, 1, 3))])
        self.assertEqual((rep["linked"], rep["new"], len(rep["pending"])), (2, 0, 1))      # '다'는 둘이라 묻는다
        self.assertEqual(self.uid(2026, "2101"), self.uid(2027, "3201"))
        self.assertEqual(self.uid(2025, "1101"), self.uid(2027, "3201"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM students").fetchone()[0], 4)

    def test_upload(self):
        adm = {"id": accounts.add_user(self.con, "a", "관리", "pass-word-1", is_admin=True), "is_admin": 1, "assignments": []}
        r = uploads.handle(self.con, self.db, adm, {}, [("명렬.pdf", PDF.read_bytes())])[0]
        self.assertTrue(r["ok"], r)
        self.assertIn("2026학년도", r["title"])
        self.assertIn("5명 읽음", r["summary"])
        r = uploads.handle(self.con, self.db, dict(adm, is_admin=0), {}, [("명렬.pdf", PDF.read_bytes())])[0]
        self.assertFalse(r["ok"])
        self.assertIn("관리자만", r["problems"][0])


if __name__ == "__main__":
    unittest.main()
