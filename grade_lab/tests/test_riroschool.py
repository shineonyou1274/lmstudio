"""리로스쿨 성적 모음 엑셀 읽기와 저장. 이름·점수는 모두 가짜이고 엑셀은 그때그때 만든다."""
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

import accounts  # noqa: E402
import naesin_view  # noqa: E402
import riroschool  # noqa: E402
import store  # noqa: E402
import subjects  # noqa: E402
import uploads  # noqa: E402

A = ["국어", "수학", "영어", "통합사회", "통합과학", "한국사"]
NOW = {10101: 20102, 10102: 20101, 10201: 20201, 10202: "-"}      # 10202는 전출
NAMES = {10101: "가상가", 10102: "가상나", 10201: "가상다", 10202: "가상라"}


def mock(title, people, raw=True, k=0):
    prev = isinstance(people, dict)
    head = ["순번", "계열순번", "학급순번", "학번"] + (["현재학번"] if prev else []) + ["이 름"]
    top, sub = head + ["국수영", None, None, None], [None] * len(head) + ["점수", "표준", "백분", "등급"]
    for a in A:
        top += [a, None, None, None]
        sub += ["점수", "표준", "백분", "등급"]
    rows = [[f"{title}  ·  {len(people)}명"], ["출처"], top, sub]
    for i, p in enumerate(people):
        hb, nm = (p, NAMES[p]) if prev else p
        r = [i, i, i, hb] + ([people[p]] if prev else []) + [nm] + [250, 300, 80, 2.5]
        for a in A:
            nostd = a in ("영어", "한국사")
            r += [70 + i + k if raw else None, None if nostd else 120 - i, None if nostd else 90.4 - i, "2(공통)" if a == "국어" else 3]
        rows.append(r)
    return rows + [[], ["▣ 학급별 평균"], ["학급", "인원", "국수영"], [101, 2, 80.5]]


def nae(title, people, scores, subj):
    prev = isinstance(people, dict)
    head = ["순번", "계열순번", "학급순번", "학번"] + (["현재학번"] if prev else []) + ["이 름"]
    rows = [[f"{title}  ·  {len(people)}명"], ["출처"], head + ["과목군별 평균등급(석차)", "교과목별 원점수·예상등급"],
            [None] * len(head) + ["전과목"] + subj]
    for i, p in enumerate(people):
        hb, nm = (p, NAMES[p]) if prev else p
        rows.append([i, i, i, hb] + ([people[p]] if prev else []) + [nm, "2.10(3)"] + scores[i])
    return rows + [[], ["등급", "전과목"], ["1등급", 3, "10(90.5)"]]


G2 = [(20101, "가상나"), (20102, "가상가"), (20201, "가상다")]
M1 = ("a", mock("2025년 1학년 03월 학력평가/모의평가", NOW))
M2 = ("b", mock("2026년 2학년 10월 학력평가/모의평가", G2, raw=False))
N1 = ("c", nae("2025년 1학년 1학기 학기말 종합성적", NOW, [["88②", 90], ["88①", 85], ["70③", 60], ["95①", 77]], ["공통국어1[3]", "체육1[2]"]))
N2 = ("d", nae("2026년 2학년 2학기 1차(중간) 정기시험", G2, [["90.5①", "80②"], ["70③", None], ["80②", "95①"]], ["영어2[4]", "세사[3]"]))


def book(path, sheets):
    wb = openpyxl.Workbook()
    wb.active.title = "목록"
    wb.active["A1"] = "성적 데이터 전체 목록"
    for t, rows in sheets:
        ws = wb.create_sheet(t)
        for r in rows:
            ws.append(r)
    wb.save(path)
    return path


@unittest.skipUnless(HAVE, "openpyxl이 설치되어 있지 않음")
class Riro(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.d = Path(self.t.name)
        self.con = store.connect(self.d / "t.db")

    def tearDown(self):
        self.con.close()
        self.t.cleanup()

    def put(self, sheets=(M1, N1, M2, N2), **kw):
        kw.setdefault("make_roster", True)
        return store.import_file(self.con, book(self.d / "r.xlsx", sheets), **kw)

    def one(self, q, *a):
        r = self.con.execute(q, a).fetchone()
        return r and (r[0] if len(r) == 1 else r)

    def uid(self, y, hb):
        return self.one("SELECT uid FROM enrollments WHERE school_year=? AND hakbun=?", y, hb)

    def test_exam_names(self):
        e = riroschool.exam_of
        self.assertEqual(e("2026년 2학년 1학기 2차(기말) 정기시험 · 94명")["round"], 2)
        self.assertEqual(e("2025년 1학년 2학기 학기말 종합성적")["kind"], "학기말")
        self.assertEqual(e("2025년 1학년 03월 학력평가/모의평가")["month"], 3)
        self.assertIsNone(e("성적 데이터 전체 목록"))
        self.assertEqual([subjects.canon(s) for s in ("영어2", "세사", "한지 탐구", "정보")], ["영어Ⅱ", "세계사", "한국지리 탐구", "정보"])
        self.assertEqual(subjects.area_of("사회과학 통계학"), "사회")

    def test_all_at_once(self):
        rep = self.put()
        self.assertEqual([(p["exam_id"], p["saved"], p["held"], p["file_problems"], p.get("gone")) for p in rep["parts"]],
                         [("2025-03-고1-전국연합", 3, [], [], 1), ("2025-1-고1-학기말", 3, [], [], 1),
                          ("2026-10-고2-전국연합", 3, [], [], None), ("2026-2-고2-지필1", 3, [], [], None)])
        u = self.uid(2026, "2102")                          # 현재학번으로 이어짐(번호가 서로 바뀐 학생)
        self.assertEqual(self.uid(2025, "1101"), u)
        self.assertIsNone(self.uid(2025, "1202"))            # 전출한 학생은 명부에 넣지 않는다
        sem = naesin_view.student_naesin(self.con, u)
        kor = next(r for r in sem[0]["subjects"] if r["subject"] == "공통국어1")
        self.assertEqual((kor["grade"], kor["expected"], kor["takers"]), (2, True, 4))      # 정수 점수가 같아도 적힌 등급대로, 전출생도 수강자
        u = self.uid(2026, "2101")
        eng = next(r for r in naesin_view.student_naesin(self.con, u)[1]["subjects"] if r["subject"] == "영어Ⅱ")
        p = eng["round_pos"][1]
        self.assertEqual((p["rank"], p["n"], round(p["mean"], 2), round(p["z"], 2)), (1, 3, 80.17, 1.23))
        # 새 시험만 더해진 파일을 다시 올리면 새 시험만 저장된다
        rep = self.put((M1, N1, M2, N2, ("e", mock("2026년 2학년 11월 학력평가/모의평가", G2))))
        self.assertEqual([(p["saved"], p["same"]) for p in rep["parts"]], [(0, 3)] * 4 + [(3, 0)])

    def test_finer_final_scores_win(self):
        self.put()
        ilram = {"problems": [], "meta": {"school_year": 2025, "semester": 1, "grade": 1, "kind": "학기말", "round": None},
                 "subjects": [{"name": "공통국어1", "credits": 3}, {"name": "체육1", "credits": 2}],
                 "students": [{"row": i, "class": c, "number": n, "name": nm, "scores": {"공통국어1": a, "체육1": b}} for i, (c, n, nm, a, b) in
                              enumerate([(1, 1, "가상가", 87.61, 90.0), (1, 2, "가상나", 88.4, 85.2), (2, 1, "가상다", 70.1, 60.0)])]}
        rep = store.import_ilram(self.con, ilram, "x", "h1")
        self.assertEqual((rep["saved"], rep["held"]), (3, []))
        kor = naesin_view.student_naesin(self.con, self.uid(2025, "1101"))[0]["subjects"][0]
        self.assertEqual((kor["sum"], kor["rank"], kor.get("expected")), (87.61, 2, None))      # 석차는 소수 합계로
        part = self.put()["parts"][1]
        self.assertEqual((part["saved"], part["same"]), (0, 3))
        self.assertEqual(self.one("SELECT COUNT(*) FROM naesin_expect"), 0)

    def test_mock_blank_raw_is_filled_later(self):
        self.put((M2,))
        self.put((("b", mock("2026년 2학년 10월 학력평가/모의평가", G2)),))
        self.assertEqual(self.one("SELECT raw FROM mock_scores WHERE uid=? AND area='국어'", self.uid(2026, "2101")), 70)
        rep = self.put((("b", mock("2026년 2학년 10월 학력평가/모의평가", G2, k=5)),))
        self.assertEqual(len(rep["parts"][0]["held"]), 3)          # 값이 다르면 바꾸지 않는다

    def test_upload_screen(self):
        adm = {"id": accounts.add_user(self.con, "a", "관리", "pass-word-1", is_admin=True), "is_admin": 1, "assignments": []}
        data = book(self.d / "r.xlsx", (M1, N1, M2, N2)).read_bytes()
        r = uploads.handle(self.con, self.d / "t.db", adm, {}, [("r.xlsx", data)])
        self.assertEqual((len(r), r[0]["ok"]), (1, False))
        self.assertIn("명부가 없음", r[0]["problems"][0])
        r = uploads.handle(self.con, self.d / "t.db", dict(adm, is_admin=0), {"make_roster": "1"}, [("r.xlsx", data)])
        self.assertFalse(r[0]["ok"])                               # 명부 만들기는 관리자만
        r = uploads.handle(self.con, self.d / "t.db", adm, {"make_roster": "1"}, [("r.xlsx", data)])
        self.assertEqual([x["ok"] for x in r], [True] * 4)
        self.assertIn("1명은 저장하지 않음", r[0]["summary"])
        self.assertIn("1명은 등급 계산에만", r[1]["summary"])
        self.assertNotIn("올린 적", "".join(x["summary"] for x in r))

    def test_renamed_moved_and_joined_students(self):
        L = "학력평가/모의평가"
        r = self.put((("a", mock(f"2026년 2학년 03월 {L}", [(20101, "가상가"), (20102, "가상나")])),
                      ("c", mock(f"2026년 2학년 10월 {L}", [(20201, "가상가"), (20101, "전입생"), (20102, "가상나")])),      # 시트 순서가 뒤바뀐 파일
                      ("b", mock(f"2026년 2학년 09월 {L}", [(20201, "가상가"), (20101, "전입생"), (20102, "가상나")]))))
        self.assertEqual([(p["saved"], len(p["held"])) for p in r["parts"]], [(1, 1), (3, 0), (3, 0)])     # 옮기기 전 시험은 보류로 알린다
        self.assertEqual(self.one("SELECT name FROM enrollments WHERE hakbun='2101'"), "전입생")

    def test_renamed_student_keeps_old_scores(self):
        self.put((M1, ("b", mock("2026년 2학년 10월 학력평가/모의평가", [(20101, "가상나"), (20102, "새이름"), (20201, "가상다")]))))
        self.assertEqual(self.uid(2025, "1101"), self.uid(2026, "2102"))
        self.assertEqual(self.one("SELECT COUNT(*) FROM mock_sheets"), 6)

    def test_new_year_and_two_grades(self):
        r = self.put((("a", mock("2026년 1학년 10월 학력평가/모의평가", [(10101, "일학년")])), M2))
        self.assertEqual([p["saved"] for p in r["parts"]], [1, 3])
        NAMES[20101] = "가상나"
        try:
            self.put((("a", mock("2026년 2학년 10월 학력평가/모의평가", {20101: 30105}, raw=False)),))
        finally:
            del NAMES[20101]
        self.assertEqual(self.uid(2027, "3105"), self.uid(2026, "2101"))

    def test_unknown_area_is_told(self):
        rows = [list(r) for r in M2[1]]
        rows[2] = ["탐구1" if c == "통합사회" else c for c in rows[2]]
        p = self.put((("b", rows),))["parts"][0]
        self.assertIn("탐구1", p["warnings"][0][1])
        self.assertNotIn("warnings", self.put((M2,), replace=True)["parts"][0])

    def test_outside_students_stay_in_ranking(self):
        """명부에 없는 학생이 석차에서 빠지면 모두의 등급이 달라진다."""
        store.import_roster(self.con, 2026, [{"hakbun": "2101", "name": "가상나", "prev_hakbun": ""}, {"hakbun": "2102", "name": "가상가", "prev_hakbun": ""}])
        final = lambda s: ("n", nae("2026년 2학년 1학기 학기말 종합성적", G2, [[x] for x in s], ["국어[4]"]))  # noqa: E731
        self.put((final(["70③", "80②", "90①"]),), make_roster=False)
        ilram = {"problems": [], "meta": {"school_year": 2026, "semester": 1, "grade": 2, "kind": "학기말", "round": None},
                 "subjects": [{"name": "국어", "credits": 4}],
                 "students": [{"row": i, "class": c, "number": n, "name": nm, "scores": {"국어": v}} for i, (c, n, nm, v) in
                              enumerate([(1, 1, "가상나", 74.2), (1, 2, "가상가", 80.3), (2, 1, "가상다", 90.4)])]}
        self.assertEqual(len(store.import_ilram(self.con, ilram, "x", "h")["held"]), 2)      # 하나는 다른 점수, 하나는 명부 밖
        kor = lambda hb: naesin_view.student_naesin(self.con, self.uid(2026, hb))[0]["subjects"][0]  # noqa: E731
        self.assertEqual((kor("2102")["rank"], kor("2102")["takers"]), (2, 3))
        ilram["students"][1]["scores"]["국어"] = 80.49                                         # 소수끼리 다르면 정정이므로 보류
        self.assertEqual(store.import_ilram(self.con, ilram, "x", "h2")["saved"], 0)

    def test_corrected_file_updates_everyones_expected_grade(self):
        final = lambda s: ("n", nae("2026년 2학년 1학기 학기말 종합성적", G2, [[x] for x in s], ["국어[4]"]))  # noqa: E731
        self.put((final(["70③", "80②", "90①"]),))
        self.put((final(["99①", "80③", "90②"]),), replace=True)
        self.assertEqual(self.con.execute("SELECT x.grade FROM naesin_expect x JOIN enrollments USING (uid) ORDER BY hakbun").fetchall(), [(1,), (3,), (2,)])

    def test_wrong_count_is_not_saved(self):
        rows = [list(x) for x in M2[1]]
        rows[0] = ["2026년 2학년 10월 학력평가/모의평가  ·  9명"]
        rep = self.put((M1, ("b", rows)))
        self.assertIn("9명인데 3명만", rep["parts"][1]["file_problems"][0])


if __name__ == "__main__":
    unittest.main()
