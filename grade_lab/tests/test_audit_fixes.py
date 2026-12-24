"""2026-12-21 전체 점검에서 찾은 계산·자료 오류가 다시 생기지 않는지. 모두 가상 자료."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import admissions  # noqa: E402
import alumni  # noqa: E402
import insights  # noqa: E402
import mocksheet  # noqa: E402
import naesin_view  # noqa: E402
import overview  # noqa: E402
import overview_html  # noqa: E402
import pnu  # noqa: E402
import store  # noqa: E402
import subjects  # noqa: E402
import univ2028  # noqa: E402

R = lambda hb, nm, prev="": {"hakbun": hb, "name": nm, "prev_hakbun": prev}  # noqa: E731


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.con = store.connect(Path(self.t.name) / "t.db")

    def tearDown(self):
        self.con.close()
        self.t.cleanup()

    def uid(self, y, hb):
        return self.con.execute("SELECT uid FROM enrollments WHERE school_year=? AND hakbun=?", (y, hb)).fetchone()[0]

    def official(self, uid, y, g, sem, rows):
        for subj, area, cr, gr in rows:
            self.con.execute("INSERT INTO naesin_official (uid, school_year, grade, semester, subject, kind, area, credits, raw, achievement, rank_grade, import_id) "
                             "VALUES (?,?,?,?,?,?,?,?,?,?,?,1)", (uid, y, g, sem, subj, "일반", area, cr, 80, "B", gr))


class Subjects(unittest.TestCase):
    def test_area_by_exact_name_and_kyogwa(self):
        for s, a in {"영어 독해와 작문": "영어", "영미 문학 읽기": "영어", "인문학과 윤리": "사회", "과학의 역사와 문화": "과학", "역학과 에너지": "과학",
                     "전자기와 양자": "과학", "세포와 물질대사": "과학", "국제 관계의 이해": "사회", "도시의 미래 탐구": "사회", "미적분Ⅰ": "수학",
                     "한국사1": "한국사", "통합과학2": "과학", "진로와 직업": None, "인공지능 기초": None}.items():
            self.assertEqual(subjects.area_of(s), a, s)
        self.assertEqual(subjects.area_of("처음 보는 과목", "사회(역사/도덕포함)"), "사회")
        self.assertIsNone(subjects.area_of("생활 일본어", "제2외국어/한문"))

    def test_no_rank_subjects(self):
        for s in ("과학탐구실험1", "진로와 직업", "여행지리", "융합과학 탐구"):
            self.assertTrue(subjects.no_rank(s), s)
        for s in ("언어생활 탐구", "수학과제 탐구", "물리학", "세계사"):
            self.assertFalse(subjects.no_rank(s), s)


class Naesin(Base):
    def semester(self, y, g, subs, n=10, dist=None):
        """n명, 1번 학생이 언제나 1등."""
        store.import_roster(self.con, y, [R(f"{g}1{i:02d}", f"가{i}") for i in range(1, n + 1)])
        nid = f"{y}-1-고{g}-학기말"
        self.con.execute("INSERT INTO naesin_exams VALUES (?,?,1,?,'학기말',NULL)", (nid, y, g))
        for s, cr, fn in subs:
            for i in range(1, n + 1):
                self.con.execute("INSERT INTO naesin_scores VALUES (?,?,?,?,?)", (nid, self.uid(y, f"{g}1{i:02d}"), s, cr, fn(i)))
        if dist:
            for s, scores in dist.items():
                self.con.execute("INSERT INTO naesin_dist VALUES (?,?,?)", (nid, s, json.dumps(scores)))

    def sem(self, y, hb):
        return naesin_view.student_naesin(self.con, self.uid(y, hb))[0]

    def test_no_rank_subjects_leave_average_alone(self):
        self.semester(2026, 1, [("공통국어1", 4, lambda i: 100 - i), ("과학탐구실험1", 1, lambda i: 50 + i), ("진로와 직업", 2, lambda i: 50 + i)])
        S = self.sem(2026, "1101")
        self.assertEqual(S["weighted_grade"], 1)
        self.assertNotIn("grade", {r["subject"]: r for r in S["subjects"]}["과학탐구실험1"])

    def test_ranks_use_every_score_in_file(self):
        self.semester(2026, 1, [("공통국어1", 4, lambda i: 90 - i)], dist={"공통국어1": [90 - i for i in range(1, 11)] + [10] * 90})
        r = self.sem(2026, "1110")["subjects"][0]          # 저장된 10명 중 꼴찌지만 100명 중 10등
        self.assertEqual((r["rank"], r["takers"], r["grade"]), (10, 100, 1))

    def test_nine_grade_cohort(self):
        self.semester(2026, 3, [("화법과 작문", 4, lambda i: 100 - i)], n=30)      # 2024 입학 = 9등급제
        S = self.sem(2026, "3108")
        self.assertEqual((S["scale"], S["subjects"][0]["grade"]), (9, 4))
        u = self.uid(2026, "3101")
        self.con.execute("DELETE FROM naesin_scores")
        self.official(u, 2025, 2, 1, [("문학", "국어", 4, 2), ("영어Ⅰ", "영어", 4, 3), ("수학Ⅰ", "수학", 4, 2)])
        sems = naesin_view.student_naesin(self.con, u)
        self.assertFalse(pnu.build(sems)["ok"])
        self.assertFalse(univ2028.build(sems)["ok"])
        o = overview.build(self.con, u)
        self.assertEqual(o["scale"], 9)
        self.assertAlmostEqual(admissions.build(o)["eq"], 7 / 3)               # 환산하지 않고 그대로
        self.assertLess(o["pos"]["top"], 8)
        self.assertIn("9등급제", overview_html.render(o))


class Roster(Base):
    def test_renumbered_full_roster_keeps_students(self):
        store.import_roster(self.con, 2026, [R("1101", "가"), R("1102", "나"), R("1103", "다"), R("1104", "라"), R("1105", "마"), R("1106", "바")])
        was = {n: self.uid(2026, f"110{i}") for i, n in enumerate("가나다라마바", 1)}
        rep = store.import_roster(self.con, 2026, [R("1101", "가"), R("1102", "다"), R("1103", "라"), R("1104", "마"), R("1105", "바")])   # 나 전출
        self.assertEqual((rep["new"], len(rep["moved"]), rep["left"], rep["pending"]), (0, 4, [("1102", "나")], []))
        for i, n in enumerate("가다라마바", 1):
            self.assertEqual(self.uid(2026, f"110{i}"), was[n])
        self.assertTrue(self.con.execute("SELECT 1 FROM students WHERE uid=?", (was["나"],)).fetchone())

    def test_partial_roster_asks_instead_of_duplicating(self):
        store.import_roster(self.con, 2026, [R("1101", "가"), R("1102", "나"), R("1103", "다")])
        was = self.uid(2026, "1102")
        rep = store.import_roster(self.con, 2026, [R("1140", "나")])
        self.assertEqual((rep["new"], len(rep["pending"])), (0, 1))
        c = store.pending(self.con)[0]["cands"][0]
        self.assertEqual((c["uid"], c.get("now")), (was, True))
        with self.assertRaises(ValueError):          # 옮긴다고 밝히지 않으면 옮기지 않는다
            store.link(self.con, 2026, "1140", was)
        store.link(self.con, 2026, "1140", "move:" + was)
        self.assertEqual(self.uid(2026, "1140"), was)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0], 3)

    def test_five_digit_and_twice_used_prev(self):
        store.import_roster(self.con, 2025, [R("1101", "가")])
        self.assertEqual(store.import_roster(self.con, 2025, [R("10101", "가")])["already"], 1)
        rep = store.import_roster(self.con, 2026, [R("2101", "가", "1101"), R("2102", "가", "1101")])
        self.assertEqual((rep["linked"], len(rep["pending"])), (1, 1))

    def stu(self, name, c, n, history):
        return {"name": name, "school_year": 2026, "cur_grade": 2, "class": c, "number": n, "problems": [], "first_page": 1, "rows": [],
                "history": [{"grade": g, "class": a, "number": b} for g, a, b in history]}

    def test_same_name_students_from_records_are_not_mixed(self):
        a, b = self.stu("김민준", 1, 1, [(2, 1, 1)]), self.stu("김민준", 2, 5, [(1, 2, 5), (2, 2, 5)])
        ua, why = store._ensure_enrolled(self.con, a, True)
        self.assertTrue(ua and not why)
        ub, why = store._ensure_enrolled(self.con, b, True)
        self.assertIsNone(ub)
        self.assertIn("같은 이름", why)
        self.assertIsNone(self.con.execute("SELECT 1 FROM enrollments WHERE hakbun='1205'").fetchone())
        store.link(self.con, 2026, "2205", "new")                              # 관리자가 다른 학생이라고 확인
        ub, why = store._ensure_enrolled(self.con, b, True)
        self.assertTrue(ub and ub != ua)
        self.assertEqual(self.uid(2025, "1205"), ub)


class MockData(Base):
    def test_sheet_replace_keeps_item_data(self):
        store.import_roster(self.con, 2026, [R("2101", "가")])
        u, e = self.uid(2026, "2101"), "2026-06-고2-전국연합"
        self.con.execute("INSERT INTO exams VALUES (?,'전국연합',2026,6,2,NULL,NULL)", (e,))
        self.con.execute("INSERT INTO imports (file_name,file_hash,imported_at) VALUES ('a','b','c')")
        self.con.execute("INSERT INTO mock_sheets VALUES (?,?,2,1,1,'h',1,1)", (e, u))
        self.con.execute("INSERT INTO mock_scores (exam_id,uid,area,max,raw,percentile,grade) VALUES (?,?,'국어',100,80,85,3)", (e, u))
        self.con.execute("INSERT INTO mock_items VALUES (?,?,'국어',1,'1','2',0,'A')", (e, u))

        def go(raw, replace=False):
            st = {"row": 3, "class": 1, "number": 1, "name": "가", "problems": [], "areas": {"국어": {"raw": raw, "percentile": 85.0, "grade": 3}}}
            res = {"exam": {"year": 2026, "month": 6}, "problems": [], "sheets": [{"grade": 2, "title": "2학년 data", "problems": [], "students": [st]}]}
            return store.import_mocksheet(self.con, res, "f", "h2", replace)["parts"][0]
        self.assertEqual(go(80.0)["same"], 1)                                  # 값이 같으면 파일 종류가 달라도 같은 것
        self.assertEqual(len(go(82.0)["held"]), 1)
        rep = go(82.0, True)
        self.assertEqual((rep["replaced"], len(rep["warnings"])), (1, 1))
        self.assertEqual(self.con.execute("SELECT raw FROM mock_scores").fetchone()[0], 82)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM mock_items").fetchone()[0], 1)

    def test_exam_year_of_csat_mock(self):
        self.assertEqual(mocksheet.exam_from_name("2027학년도 6월 모의평가 성적"), {"year": 2026, "month": 6})
        self.assertEqual(mocksheet.exam_from_name("6월 모의고사 성적(2026)"), {"year": 2026, "month": 6})

    def test_absent_last_exam_is_not_called_last(self):
        e = lambda g: {"label": "x", "areas": {"영어": {"grade": g, "raw": None}} if g else {}, "items": {}}  # noqa: E731
        self.assertEqual(insights.facts([e(4), e(2), e(None)]), [])
        self.assertTrue(insights.facts([e(4), e(2)]))


class Minimum(unittest.TestCase):
    def test_missing_grades_are_unknown_not_failed(self):
        r = admissions.R(2, 5, caps={"한국사": 4})
        good = {"국어": 1, "수학": 1, "영어": 1, "사회": 1, "과학": 1}
        self.assertIsNone(admissions.check_min(r, good)[0])
        self.assertIs(admissions.check_min(r, {**good, "한국사": 3})[0], True)
        self.assertIs(admissions.check_min(r, {**good, "한국사": 5})[0], False)
        self.assertIs(admissions.check_min(admissions.R(3, 3), {"국어": 5, "수학": 5, "영어": 5, "사회": 2})[0], False)
        self.assertEqual(admissions.judge(admissions.R(2, 5), {**good, "국어": 4, "수학": 4, "영어": 4, "사회": 4, "과학": 4})[2], 3)

    def test_no_mock_does_not_say_no_minimum(self):
        o = {"pos": None, "mocks": [], "overall": None, "scale": 5}
        html = overview_html.admissions_html(admissions.build(o))
        self.assertIn("최저 있음 · 모의고사 자료 없음", html)

    def test_rule_text_names_real_pool(self):
        self.assertIn("국·수·영·과", admissions.rule_text(admissions.R(2, 4, must=("수학",), pool=("국어", "수학", "영어", "과학"))))


class Others(unittest.TestCase):
    def test_branch_campus_and_outcomes(self):
        for u in ("고려대학교(세종)", "연세대학교(미래)", "한양대학교(ERICA)", "한양대학교 에리카"):
            self.assertIsNone(alumni.pane_of(u), u)
        self.assertEqual(alumni.pane_of("고려대학교"), "고려대")
        for t, k in {"충원 미합격": "불합격", "미등록": "기타", "1단계합격 최종합격": "합격", "최초합격(미등록)": "합격", "1차합격": "1차합격", "합": "합격", "불": "불합격"}.items():
            self.assertEqual(alumni.outcome(t), k, t)

    def test_skku_without_electives_has_no_total(self):
        s = {"label": "고1 1학기", "subject": "공통국어1", "credits": 4, "grade": 1, "ach": "A", "pe": False, "area": "국어", "history": False, "kind": "공통"}
        r = univ2028.skku([s])
        self.assertIsNone(r["score"])
        self.assertIn("350.00/350", r["parts"][0][1])


if __name__ == "__main__":
    unittest.main()
