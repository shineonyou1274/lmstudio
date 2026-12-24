"""학교 모의고사 성적 시트(구글 시트 → 엑셀) 읽기·저장 검증. 실행:  python -m unittest discover -s grade_lab/tests -v
실제 시트와 같은 모양(1줄 묶음 이름, 2줄 칸 이름, 학년마다 시트)의 가상 엑셀을 그때그때 만든다. 이름·점수는 모두 가짜."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    import openpyxl
    HAVE = True
except ImportError:
    HAVE = False

import mocksheet  # noqa: E402
import store  # noqa: E402
import uploads  # noqa: E402

TOP2 = ["2학년", None, None, "한국사", None, "국어", None, None, None, None, "수학", None, None, None, None,
        "영어", None, "통합사회", None, None, None, "통합과학", None, None, None, "국수영", "국수탐", "국수영탐"]
FLD2 = ["반", "번호", "이름", "원점수", "등급", "영역", "원점수", "표준점수", "백분위", "등급", "영역", "원점수", "표준점수",
        "백분위", "등급", "원점수", "등급", "원점수", "표준점수", "백분위", "등급", "원점수", "표준점수", "백분위", "등급",
        "총점", "총점", "총점"]
TOP3 = ["3학년", None, None, "계열", "한국사", None, "국어", None, None, None, None, "수학", None, None, None, None,
        "영어", None, "탐구1", None, None, None, None, "탐구2", None, None, None, None, "국수영"]
FLD3 = ["반", "번호", "이름", "선택", "원점수", "등급", "영역", "원점수", "표준점수", "백분위", "등급", "영역", "원점수",
        "표준점수", "백분위", "등급", "원점수", "등급", "과목명", "원점수", "표준점수", "백분위", "등급", "과목명", "원점수",
        "표준점수", "백분위", "등급", "총점"]


def row2(c, n, name, k=3):
    """2학년 한 줄. k로 점수를 조금씩 바꾼다."""
    return [c, n, name, 40 + k, 2, "공통", 80 + k, 120 + k, 85 + k, 2, "공통", 70 + k, 115 + k, 75 + k, 3,
            90, 2, 40, 60, 80, 3, 38, 58, 75, 3, 250, 240, 330]


def row3(c, n, name, s1="생활과 윤리", s2="지구과학Ⅰ"):
    return [c, n, name, "인문", 45, 1, "화법과작문", 88, 131, 95, 2, "확률과통계", 84, 128, 90, 2, 92, 1,
            s1, 44, 66, 94, 2, s2, 41, 62, 88, 2, 264]


def make_book(path, sheets):
    """sheets: [(시트 이름, [줄...])]"""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, rows in sheets:
        ws = wb.create_sheet(title)
        for r in rows:
            ws.append(r)
    wb.save(path)


ADMIN = {"id": None, "name": "관리자", "is_admin": 1, "must_change": 0, "active": 1, "assignments": [], "csrf": "t"}


@unittest.skipUnless(HAVE, "openpyxl 없음")
class MockSheet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self.tmp.name)
        self.con = store.connect(self.dir / "t.db")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def book(self, name="6월 모의고사 성적(2026).xlsx", rows2=None, rows3=None):
        p = self.dir / name
        rows2 = rows2 if rows2 is not None else [row2(1, 1, "가나다"), row2(1, 2, "라마바", 5), [None] * 5,
                                                   ["평균", None, None, 41]]
        rows3 = rows3 if rows3 is not None else [row3(1, 1, "사아자"), row3(1, 2, "차카타", "물리학Ⅰ", "화학Ⅰ")]
        make_book(p, [("2학년 data", [TOP2, FLD2] + rows2), ("3학년_data", [TOP3, FLD3] + rows3),
                      ("순위", [["반", "번호"], [1, 1]])])
        return p

    def roster(self, year=2026):
        store.import_roster(self.con, year, [{"hakbun": "2101", "name": "가나다"}, {"hakbun": "2102", "name": "라마바"},
                                            {"hakbun": "3101", "name": "사아자"}, {"hakbun": "3102", "name": "차카타"}])

    def test_read(self):
        res = mocksheet.read_xlsx(self.book())
        self.assertEqual(res["exam"], {"year": 2026, "month": 6})
        self.assertEqual([s["title"] for s in res["sheets"]], ["2학년 data", "3학년_data"])   # '순위' 시트는 읽지 않음
        s2 = res["sheets"][0]
        self.assertEqual(len(s2["students"]), 2)                                             # 빈 줄·평균 줄은 건너뜀
        a = s2["students"][0]["areas"]
        self.assertEqual(set(a), {"한국사", "국어", "수학", "영어", "사회", "과학"})
        self.assertEqual(a["국어"], {"raw": 83, "std": 123, "percentile": 88, "grade": 2, "subject": "공통"})
        self.assertEqual(a["영어"]["grade"], 2)
        self.assertNotIn("총점", str(a))
        s3 = res["sheets"][1]
        x, y = s3["students"]
        self.assertEqual((x["areas"]["사회"]["subject"], x["areas"]["과학"]["subject"]), ("생활과윤리", "지구과학Ⅰ"))
        self.assertEqual(set(y["areas"]) & {"사회", "과학"}, {"과학"})                       # 과탐 둘: 둘째는 넣지 않음
        self.assertTrue(not y["problems"] and any("과학 계열" in p for p in y["warnings"]))

    def test_bad_values_and_duplicates(self):
        bad = row2(1, 1, "가나다")
        bad[9] = 12                                                                            # 국어 등급 12
        res = mocksheet.read_xlsx(self.book(rows2=[bad, row2(1, 1, "라마바")], rows3=[]))
        s2 = res["sheets"][0]
        self.assertTrue(any("국어 등급" in p for p in s2["students"][0]["problems"]))
        self.assertTrue(any("1반 1번이 두 줄" in p for p in s2["problems"]))

    def test_import_and_reimport(self):
        self.roster()
        p = self.book()
        rep = store.import_file(self.con, p)
        self.assertEqual([x["exam_id"] for x in rep["parts"]], ["2026-06-고2-전국연합", "2026-06-고3-평가원"])
        self.assertEqual([x["saved"] for x in rep["parts"]], [2, 2])                          # 과탐 둘이어도 국·수·영은 저장
        self.assertEqual((rep["parts"][1]["held"], len(rep["parts"][1]["warnings"])), ([], 1))
        uid = self.con.execute("SELECT uid FROM enrollments WHERE hakbun='2101'").fetchone()[0]
        r = self.con.execute("SELECT max, raw, std, percentile, grade, subject_name FROM mock_scores "
                             "WHERE exam_id='2026-06-고2-전국연합' AND uid=? AND area='국어'", (uid,)).fetchone()
        self.assertEqual(r, (100, 83, 123, 88, 2, "공통"))
        self.assertEqual(self.con.execute("SELECT max FROM mock_scores WHERE area='사회' LIMIT 1").fetchone()[0], 50)
        again = store.import_file(self.con, p)                                                 # 같은 파일 다시
        self.assertEqual([x["same"] for x in again["parts"]], [2, 2])
        self.assertTrue(again["parts"][0]["seen_before"])
        # 값이 바뀐 파일: 관리자 '바꾸기' 없이는 덮어쓰지 않음
        p2 = self.book(rows2=[row2(1, 1, "가나다", 9), row2(1, 2, "라마바", 5)])
        rep = store.import_file(self.con, p2)
        self.assertEqual((rep["parts"][0]["saved"], rep["parts"][0]["same"], len(rep["parts"][0]["held"])), (0, 1, 1))
        rep = store.import_file(self.con, p2, replace=True)
        self.assertEqual(rep["parts"][0]["replaced"], 1)
        self.assertIn("2026-06-고2-전국연합", store.status(self.con))

    def test_roster_mismatch_held(self):
        self.roster()
        rep = store.import_file(self.con, self.book(rows2=[row2(1, 1, "다른이름"), row2(1, 9, "라마바")], rows3=[]))
        held = [w for _, w in rep["parts"][0]["held"]]
        self.assertEqual(len(held), 2)
        self.assertTrue(any("이름이 다름" in w for w in held) and any("9번이 없음" in w for w in held))

    def test_no_roster_then_make_roster(self):
        p = self.book(rows3=[])
        rep = store.import_file(self.con, p)
        self.assertEqual(rep["parts"][0]["saved"], 0)
        self.assertTrue(any("명부가 없음" in m for m in rep["parts"][0]["file_problems"]))
        rep = store.import_file(self.con, p, make_roster=True)
        self.assertEqual(rep["parts"][0]["saved"], 2)
        self.assertEqual(rep["parts"][0]["roster_made"]["new"], 2)
        self.assertEqual(self.con.execute("SELECT hakbun FROM enrollments ORDER BY hakbun").fetchall(), [("2101",), ("2102",)])

    def test_exam_from_form_when_name_lacks_it(self):
        self.roster()
        p = self.book(name="성적.xlsx", rows3=[])
        rep = store.import_file(self.con, p)
        self.assertTrue(rep["file_problems"] and not rep["parts"])
        rep = store.import_file(self.con, p, exam={"year": 2026, "month": 3})
        self.assertEqual(rep["parts"][0]["exam_id"], "2026-03-고2-전국연합")
        self.assertEqual(uploads.exam_hint("2026-06"), {"year": 2026, "month": 6})
        self.assertEqual(uploads.exam_hint("2026년 6월"), {"year": 2026, "month": 6})
        self.assertIsNone(uploads.exam_hint("6월"))

    def test_upload_screen_and_cards(self):
        """화면에서 올리고, 문항·세부영역이 없는 시트 성적만으로도 학생 카드와 반 화면이 열린다."""
        import app
        self.roster()
        data = self.book().read_bytes()
        out = uploads.handle(self.con, self.dir / "t.db", ADMIN, {}, [("6월 모의고사 성적(2026).xlsx", data)])
        self.assertEqual(len(out), 2)                                                          # 학년 시트마다 결과 하나
        self.assertTrue(out[0]["ok"] and "고2" in out[0]["title"] and "2학년 data" in out[0]["title"])
        self.assertIn("새로 저장 2명", out[0]["summary"])
        self.assertEqual(list((self.dir / "올린파일_임시").glob("*")), [])                     # 올린 파일은 남기지 않음
        uid = self.con.execute("SELECT uid FROM enrollments WHERE hakbun='2101'").fetchone()[0]
        card = app.view_student(self.con, uid, ADMIN)
        self.assertIn("고2 6월", card)
        self.assertIn("2026학년도", app.view_class(self.con, 2026, 2, 1, ADMIN))
        self.assertIn("고3 6월", app.view_student(self.con, self.con.execute(
            "SELECT uid FROM enrollments WHERE hakbun='3101'").fetchone()[0], ADMIN))
        page = app.view_upload(ADMIN, out)
        self.assertIn("exam_ym", page)
        self.assertIn("make_roster", page)


if __name__ == "__main__":
    unittest.main()
