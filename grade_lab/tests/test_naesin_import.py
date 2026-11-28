"""내신 일람표 엑셀 읽기·저장·학기 성적 계산 검증. 실행:  python -m unittest discover -s grade_lab/tests -v
실제 일람표와 같은 모양(제목 줄, 머리줄, 빈 열, 맨 아래 총점·평균)의 가상 엑셀을 그때그때 만든다."""
import sqlite3
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    import openpyxl
    HAVE = True
except ImportError:
    HAVE = False

import ilramphyo  # noqa: E402
import naesin_view  # noqa: E402
import store  # noqa: E402

SUBJ = [("문학", 4), ("영어Ⅰ", 4), ("물리학", 3), ("운동과 건강", 2)]


def make_xlsx(path, title, rows, break_total=False, break_footer=False):
    """rows: [(반, 번호, 이름, {과목: 점수 또는 None})]"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["H2"] = "2026학년도 제1학기"
    ws["C3"] = title
    ws["B5"], ws["D5"], ws["E5"] = "반", "번호", "성명"
    cols = {}
    c = 6
    for name, cr in SUBJ:
        if c in (8,):           # 실제 일람표처럼 중간에 빈 열(H)이 있다
            c += 1
        ws.cell(5, c, f"{name}({cr})")
        cols[name] = c
        c += 1
    ws.cell(5, c, "총점")
    ws.cell(5, c + 1, "평균")
    r = 6
    for cls, no, nm, sc in rows:
        ws.cell(r, 2, float(cls))
        ws.cell(r, 4, float(no))
        ws.cell(r, 5, nm)
        vals = []
        for name, v in sc.items():
            if v is not None:
                ws.cell(r, cols[name], v)
                vals.append(v)
        ws.cell(r, c, round(sum(vals) + (5 if break_total and r == 6 else 0), 2))
        ws.cell(r, c + 1, round(sum(vals) / len(vals), 1))
        r += 1
    ws.cell(r, 2, "총점")
    ws.cell(r + 1, 2, "평균")
    for name, col in cols.items():
        vals = [sc[name] for *_, sc in rows if sc.get(name) is not None]
        ws.cell(r, col, round(sum(vals) + (10 if break_footer else 0), 2))
        ws.cell(r + 1, col, round(sum(vals) / len(vals), 1))
    wb.save(path)


ROWS = [(1, 1, "가상가", {"문학": 95.5, "영어Ⅰ": 88.25, "물리학": 79.0, "운동과 건강": 91.0}),
        (1, 2, "가상나", {"문학": 81.0, "영어Ⅰ": 92.75, "물리학": None, "운동과 건강": 72.5}),
        (2, 1, "가상다", {"문학": 81.0, "영어Ⅰ": 70.0, "물리학": 88.5, "운동과 건강": 55.0}),
        (2, 2, "가상라", {"문학": 60.25, "영어Ⅰ": 99.5, "물리학": 91.0, "운동과 건강": 80.0})]


@unittest.skipUnless(HAVE, "openpyxl이 설치되어 있지 않음 (pip install openpyxl)")
class ReadIlram(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_semester_final(self):
        make_xlsx(self.d / "a.xlsx", "전과목 성적 일람표 (2학년 1학기말)", ROWS)
        res = ilramphyo.read_xlsx(self.d / "a.xlsx")
        self.assertEqual(res["problems"], [])
        self.assertEqual(res["meta"], {"school_year": 2026, "semester": 1, "grade": 2, "kind": "학기말", "round": None})
        self.assertEqual([(s["name"], s["credits"]) for s in res["subjects"]], SUBJ)
        self.assertEqual(len(res["students"]), 4)
        self.assertIsNone(res["students"][1]["scores"]["물리학"])          # 선택 과목 빈칸 = 듣지 않음
        self.assertEqual(res["students"][0]["scores"]["영어Ⅰ"], 88.25)

    def test_round(self):
        make_xlsx(self.d / "b.xlsx", "전과목 성적 일람표 (2학년 2회 정기시험)", ROWS)
        self.assertEqual(ilramphyo.read_xlsx(self.d / "b.xlsx")["meta"]["round"], 2)

    def test_checks_catch_errors(self):
        make_xlsx(self.d / "c.xlsx", "전과목 성적 일람표 (2학년 1학기말)", ROWS, break_total=True, break_footer=True)
        probs = ilramphyo.read_xlsx(self.d / "c.xlsx")["problems"]
        self.assertTrue(any("6행" in p and "총점" in p for p in probs), probs)
        self.assertTrue(any("맨 아래 총점" in p for p in probs), probs)

    def test_store_and_semester_view(self):
        make_xlsx(self.d / "a.xlsx", "전과목 성적 일람표 (2학년 1학기말)", ROWS)
        make_xlsx(self.d / "b.xlsx", "전과목 성적 일람표 (2학년 2회 정기시험)", ROWS)
        con = store.connect(self.d / "t.db")
        store.import_roster(con, 2026, [{"hakbun": "2101", "name": "가상가", "prev_hakbun": ""},
                                        {"hakbun": "2102", "name": "가상나", "prev_hakbun": ""},
                                        {"hakbun": "2201", "name": "가상다", "prev_hakbun": ""},
                                        {"hakbun": "2202", "name": "다른이름", "prev_hakbun": ""}])
        # 명부는 2학년인데 1학년 명부가 없어 모두 '확인 필요' → 직접 새로 등록
        for hb in ("2101", "2102", "2201", "2202"):
            store.link(con, 2026, hb, "new")
        rep = store.import_file(con, self.d / "a.xlsx")
        self.assertEqual((rep["saved"], len(rep["held"])), (3, 1))        # 이름이 다른 학생은 보류
        self.assertIn("이름", rep["held"][0][1])
        rep = store.import_file(con, self.d / "a.xlsx")
        self.assertEqual((rep["saved"], rep["same"]), (0, 3))             # 다시 넣어도 중복 없음
        store.import_file(con, self.d / "b.xlsx")
        uid = con.execute("SELECT uid FROM enrollments WHERE hakbun='2101'").fetchone()[0]
        S = naesin_view.student_naesin(con, uid)[0]
        sub = {r["subject"]: r for r in S["subjects"]}
        self.assertEqual(sub["영어Ⅰ"]["total"], Decimal("88"))           # 88.25 → 원점수 88
        self.assertEqual(sub["영어Ⅰ"]["achievement"], "B")
        self.assertEqual(sub["문학"]["rounds"], {2: 95.5})
        self.assertEqual(sub["물리학"]["takers"], 2)                      # 물리학 수강자: 저장된 학생 중 2명
        self.assertTrue(sub["운동과 건강"]["pe_arts"])
        self.assertNotIn("grade", sub["운동과 건강"])                      # 체육·예술은 석차등급 없음
        self.assertEqual(sub["운동과 건강"]["achievement"], "A")          # 91 → 3단계 A
        con.close()


class NaesinView(unittest.TestCase):
    def test_area_mapping(self):
        a = naesin_view.area_of
        self.assertEqual([a("문학"), a("대수"), a("영어Ⅰ"), a("한국사2"), a("세계시민과 지리"), a("물리학"), a("운동과 건강")],
                         ["국어", "수학", "영어", "한국사", "사회", "과학", None])

    def test_side_by_side_keeps_scales_apart(self):
        sems = [{"year": 2026, "semester": 1, "subjects": [{"subject": "영어Ⅰ", "area": "영어", "grade": 2, "achievement": "B"}]}]
        mocks = [{"year": 2026, "month": 6, "areas": {"영어": {"grade": 3}}}, {"year": 2026, "month": 9, "areas": {"영어": {"grade": 4}}}]
        sb = naesin_view.side_by_side(sems, mocks)
        self.assertEqual(sb["periods"], [(2026, 1), (2026, 2)])
        self.assertEqual(sb["table"]["영어"][(2026, 1)], {"naesin": [("영어Ⅰ", 2, "B")], "mock": [(6, 3)]})
        self.assertEqual(sb["table"]["영어"][(2026, 2)], {"naesin": [], "mock": [(9, 4)]})


if __name__ == "__main__":
    unittest.main()
