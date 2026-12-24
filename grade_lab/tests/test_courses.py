"""교과 이수 확인: 권장과목 칸 읽기, 들은 과목과 견주기, 엑셀 넣기, 화면. 학생 자료는 모두 가상."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import courses  # noqa: E402
import demo_data  # noqa: E402
import store  # noqa: E402
import test_records  # noqa: E402
import uploads  # noqa: E402

COLS = ("univ", "unit", "college", "core", "rec", "note")
ROWS = [dict(zip(COLS, r)) for r in demo_data.REC_SAMPLE]


def make_xlsx(path, rows=demo_data.REC_SAMPLE):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.title = "_안내"
    old = wb.create_sheet("권장과목")                      # 예전(2015 개정) 탭: 읽지 않아야 한다
    old.append(["대학", "단과대", "모집단위", "핵심권장과목", "권장과목", "비고"])
    old.append(["옛날대", "옛단과대", "옛학과", "", "화법과 작문 | 독서", ""])
    ws = wb.create_sheet("학과별권장과목")
    ws.append(["대학", "권역", "지역", "모집단위", "계열분류", "핵심권장과목", "권장과목", "비고"])
    for u, unit, col, core, rec, note in rows:
        ws.append([u, "권역", "지역", unit, col, core or "-", rec, note])
    ws.append(list(ws.iter_rows(min_row=2, max_row=2, values_only=True))[0])     # 같은 줄이 두 번 있어도 한 번만
    wb.save(path)


class Parse(unittest.TestCase):
    def test_subject_names_in_free_text(self):
        p = courses.parse("기하, 미적분Ⅱ, 물리학, 화학")
        self.assertEqual(p["subjects"], ["기하", "미적분Ⅱ", "물리학", "화학"])
        self.assertEqual(courses.parse("화학 반응의 세계, 세포와 물질대사")["subjects"], ["화학 반응의 세계", "세포와 물질대사"])   # '화학'을 따로 세지 않는다
        self.assertEqual(courses.parse("동아시아 역사기행, 경제수학")["subjects"], ["동아시아 역사 기행", "경제 수학"])            # 띄어쓰기가 달라도
        p = courses.parse("-일반선택: 화법과 언어, 영어Ⅰ -진로선택: 영미 문학 읽기")
        self.assertEqual(p["subjects"], ["화법과 언어", "영어Ⅰ", "영미 문학 읽기"])

    def test_groups_and_sentences(self):
        self.assertEqual(courses.parse("제2외국어/한문"), {"subjects": [], "groups": ["제2외국어·한문"], "plain": False})
        p = courses.parse("영어, 사회(역사/도덕 포함), 확률과 통계")
        self.assertEqual((p["subjects"], p["groups"]), (["확률과 통계"], ["영어", "사회"]))
        p = courses.parse("인문사회계열 진로 및 적성을 고려하여 교과목 선택 이수")
        self.assertEqual((p["subjects"], p["groups"], p["plain"]), ([], [], True))

    def test_find(self):
        self.assertEqual([r["unit"] for r in courses.find(ROWS, "부산대", "간호학과")], ["간호학과"])
        self.assertEqual({r["univ"] for r in courses.find(ROWS, "", "간호")}, {"부산대", "경북대"})
        self.assertEqual([r["unit"] for r in courses.search(ROWS, "경북대 IT")], ["IT대학 · 전 모집단위"])
        self.assertTrue(courses.same_univ("교대", "진주교육대"))
        self.assertTrue(courses.same_univ("강원대", "강원대 (춘천)"))
        self.assertFalse(courses.same_univ("전남대", "전북대"))
        self.assertEqual(courses.wishes([{"key": "부산대|교과|자연", "dept": "간호학과"}], {"dept": "간호학과, 약학", "univ": "부산대"}),
                         [("부산대", "간호학과", "관심 전형"), ("부산대", "약학", "학생 조사")])


class Match(unittest.TestCase):
    def test_states(self):
        sems = [{"label": "고2 1학기", "subjects": [{"subject": "화학", "credits": 4, "area": "과학", "grade": 2},
                                                  {"subject": "대수", "credits": 4, "area": "수학", "grade": 1}]},
                {"label": "고2 2학기", "subjects": [{"subject": "생명과학", "credits": 4, "area": "과학", "rounds": {1: 90}}]}]
        tk = courses.taken(sems)
        off = {courses.N("물리학"): {2}, courses.N("기하"): {3}}
        m = courses.match(ROWS[2], tk, off, 2)                       # 부산대 건축공학과: 기하, 미적분Ⅱ, 물리학, 화학
        st = {s["name"]: s["state"] for s in m["parts"][0]["subjects"]}
        self.assertEqual(st, {"기하": "later", "미적분Ⅱ": "none", "물리학": "past", "화학": "on"})
        self.assertEqual(m["count"][:2], (1, 4))
        m = courses.match(ROWS[0], tk, off, 2)                       # 부산대 간호: 화학, 생명과학
        self.assertEqual([s["state"] for s in m["parts"][0]["subjects"]], ["on", "now"])
        self.assertEqual([f["name"] for f in m["parts"][0]["subjects"][0]["family"]], ["물질과 에너지", "화학 반응의 세계"])
        m = courses.match(ROWS[3], tk, off, 2)                       # 경북대 간호: 권장에 이미 있는 과목은 '이어지는 과목'에 또 적지 않는다
        self.assertEqual([f["name"] for f in m["parts"][0]["subjects"][1]["family"]], ["물질과 에너지"])
        m = courses.match(ROWS[7], tk, off, 2)                       # 서울대 항공우주: 권장 '과학'은 교과
        self.assertEqual([g["name"] for g in m["parts"][1]["groups"]], ["과학"])
        self.assertEqual({t["name"] for t in m["parts"][1]["groups"][0]["mine"]}, {"화학", "생명과학"})
        h = courses._rcard(courses.match(ROWS[9], tk, off, 2))       # 문장만 있는 줄은 글 그대로
        self.assertIn("진로 및 적성을 고려하여", h)


class Xlsx(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tmp.name) / "t.db"
        self.con = store.connect(self.db)
        self.x = Path(self.tmp.name) / "kb.xlsx"
        make_xlsx(self.x)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_reads_new_tab_only(self):
        self.assertTrue(courses.is_course_workbook(self.x))
        res = courses.read_xlsx(self.x)
        self.assertEqual((res["sheet"], len(res["rows"])), ("학과별권장과목", len(ROWS)))
        self.assertEqual(res["rows"][8]["core"], "")                 # '-'는 빈칸

    def test_upload_admin_only_and_replaces(self):
        data = self.x.read_bytes()
        r = uploads.handle(self.con, self.db, {"id": 2, "is_admin": False, "login": "t"}, {}, [("kb.xlsx", data)])[0]
        self.assertFalse(r["ok"])
        self.assertIn("관리자만", r["problems"][0])
        boss = {"id": 1, "is_admin": True, "login": "b"}
        r = uploads.handle(self.con, self.db, boss, {}, [("kb.xlsx", data)])[0]
        self.assertTrue(r["ok"], r)
        self.assertIn("대학 5곳", r["summary"])
        make_xlsx(self.x, demo_data.REC_SAMPLE[:2])
        uploads.handle(self.con, self.db, boss, {}, [("kb.xlsx", self.x.read_bytes())])
        self.assertEqual(len(courses.load(self.con)), 2)             # 통째로 바뀜


class Web(unittest.TestCase):
    setUpClass, tearDownClass = classmethod(test_records.Server.setUpClass.__func__), classmethod(test_records.Server.tearDownClass.__func__)
    raw, login_as = classmethod(test_records.Server.raw.__func__), classmethod(test_records.Server.login_as.__func__)
    post, get, count = test_records.Server.post, test_records.Server.get, test_records.Server.count

    def test_tab_and_search(self):
        h = self.get(self.hr, f"/student?uid={self.uid}")[1]
        self.assertIn("id='course'", h)
        con = store.connect(self.db)
        try:
            demo_data.add_courses(con)
        finally:
            con.close()
        h = self.get(self.math, f"/student?uid={self.uid}&rq=%EA%B0%84%ED%98%B8")[1]      # 교과 선생님도 볼 수 있다(성적 자료와 공개 자료)
        self.assertIn("부산대", h)
        self.assertIn("경북대", h)
        self.assertNotIn("건축공학과", h)
        h = self.get(self.hr, f"/student?uid={self.uid}&rq=%3Cscript%3E")[1]
        self.assertNotIn("<script>'", h)
        self.assertIn("찾는 학과가 없습니다", h)


if __name__ == "__main__":
    unittest.main()
