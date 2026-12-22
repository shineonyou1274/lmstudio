"""관심 전형 카드와 학생 조사. 모두 가상 자료."""
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import openpyxl  # noqa: E402

import admissions as ad  # noqa: E402
import goals  # noqa: E402
import store  # noqa: E402
import survey  # noqa: E402
import test_records  # noqa: E402

KEY = "부산대|교과우수전형|자연과학·공과·간호 등"          # 수학 포함 2개 합 5


def rule(k):
    u, n, lab = k.split("|")
    return next(r for g in ad.RULES if (g["univ"], g["name"]) == (u, n) for x, r in g["rules"] if x == lab)


class Ways(unittest.TestCase):
    def test_smallest_raise_only(self):
        g = {"국어": 3, "수학": 4, "영어": 2, "사회": 5, "과학": 4, "한국사": 3}
        self.assertEqual(goals.ways(rule(KEY), g), [{"수학": (4, 3)}, {"영어": (2, 1)}])       # 수4+영2=6 → 한 등급
        self.assertEqual(goals.ways(rule(KEY), {**g, "수학": 3}), [])                         # 이미 맞춤
        self.assertEqual(goals.ways(None, g), [])

    def test_small_steps_come_first(self):
        g = {"국어": 5, "수학": 4, "영어": 5, "사회": 5, "과학": 5, "한국사": 4}
        self.assertEqual(goals.ways(rule(KEY), g)[0], {"수학": (4, 2), "국어": (5, 3)})      # '국어 5→1'이 맨 앞에 오지 않는다

    def test_every_way_meets_and_is_minimal(self):
        g = {"국어": 5, "수학": 5, "영어": 4, "사회": 5, "과학": 6, "한국사": 5}
        for _, xs in goals.options():
            for k, _ in xs:
                r = rule(k)
                ws = goals.ways(r, g, 5)
                self.assertEqual(len({sum(a - b for a, b in w.values()) for w in ws} or {0}), 1)
                for w in ws:
                    self.assertTrue(ad.check_min(r, {**g, **{s: b for s, (_, b) in w.items()}})[0], k)

    def test_unknown_grade_is_not_called_short(self):
        self.assertEqual(goals.ways(rule(KEY), {"국어": 3}), [])


class Survey(unittest.TestCase):
    def test_rural_is_only_a_hint(self):
        yes = dict.fromkeys(("r_mid", "r_live6", "r_par6"), "예")
        self.assertIn("6년 조건에 맞을 수", survey.rural_hint(yes))
        self.assertIn("확인 필요", survey.rural_hint(yes))
        self.assertIn("6년 조건과 12년 조건", survey.rural_hint({**yes, "r_elem": "예", "r_live12": "예"}))
        self.assertIn("맞지 않는", survey.rural_hint({**yes, "r_mid": "아니요"}))
        self.assertIn("더 물어봐야", survey.rural_hint({**yes, "r_par6": "잘 모름"}))
        self.assertEqual(survey.rural_hint({}), "")

    def test_admission_wishes_are_summed_up(self):
        a = survey.clean({"way": "수시 중심", "track": ["학생부종합", "실기·특기"], "skill": ["체육"], "aim": ["지방 거점 국립대"], "floor": "그 밖의 국공립대",
                          "floor_u": "가상대", "merit": "예", "equal": "해당함", "q_other": ["선생님께 따로 말할게요"]})
        h = "\n".join(survey.hints(a))
        for x in ("수시 중심 · 학생부종합, 실기·특기 · 실기 준비: 체육", "마지노선 그 밖의 국공립대 · 가상대", "국가유공자", "고른기회(기회균형)전형에 해당한다고", "선생님께 따로 말할게요"):
            self.assertIn(x, h)
        self.assertEqual(survey.hints(survey.clean({"skill": ["없음"], "merit": "아니요", "equal": "해당 없음", "q_other": ["없음"]})), [])

    def test_options_have_no_comma(self):
        for k, t, kind, opts in survey.ITEMS:
            self.assertFalse(any("," in o for o in opts or ()), t)
        self.assertEqual(len({survey._h(t) for _, t, _, _ in survey.ITEMS}), len(survey.ITEMS))
        with self.assertRaises(ValueError):
            survey.clean({"home": "우주"})


class Web(unittest.TestCase):
    setUpClass, tearDownClass = classmethod(test_records.Server.setUpClass.__func__), classmethod(test_records.Server.tearDownClass.__func__)
    raw, login_as = classmethod(test_records.Server.raw.__func__), classmethod(test_records.Server.login_as.__func__)
    post, get, count = test_records.Server.post, test_records.Server.get, test_records.Server.count

    def test_goal_add_remove(self):
        r = self.post(self.hr, "/goal/add", {"uid": self.uid, "key": KEY, "dept": "간호<b>"})
        self.assertEqual(r[0], 303)
        h = self.get(self.hr, f"/student?uid={self.uid}")[1]
        self.assertIn("부산대 간호&lt;b&gt;", h)
        self.assertIn("관심 전형", self.get(self.hr, f"/brief?uid={self.uid}")[1])
        self.assertIn("이미 담은", self.post(self.hr, "/goal/add", {"uid": self.uid, "key": KEY, "dept": "간호<b>"})[1])
        self.assertIn("전형을 골라", self.post(self.hr, "/goal/add", {"uid": self.uid, "key": "없는|전형|것"})[1])
        self.assertEqual(self.post(self.math, "/goal/add", {"uid": self.uid, "key": KEY})[0], 403)
        self.assertEqual(self.post(self.hr, "/goal/remove", {"uid": self.uid, "key": KEY, "dept": "간호<b>"})[0], 303)
        self.assertNotIn("간호&lt;b&gt;", self.get(self.hr, f"/student?uid={self.uid}")[1])

    def test_survey_only_for_counsel_teachers(self):
        f = {"uid": self.uid, "year": "2026", "home": "기숙사", "worry": "비밀고민"}
        self.assertEqual(self.post(self.math, "/survey", f)[0], 403)
        self.assertEqual(self.post(self.boss, "/survey", f)[0], 403)              # 관리자는 보기만
        self.assertEqual(self.post(self.hr, "/survey", f)[0], 303)
        self.assertIn("비밀고민", self.get(self.hr, f"/student?uid={self.uid}")[1])
        self.assertIn("비밀고민", self.get(self.boss, f"/brief?uid={self.uid}")[1])
        for who in (self.math, self.hr11):                                         # 교과 선생님, 작년 담임
            for p in (f"/student?uid={self.uid}", f"/brief?uid={self.uid}"):
                h = self.get(who, p)[1]
                self.assertNotIn("비밀고민", h)
                self.assertNotIn("학생 조사", h)
            for p in ("/survey", "/survey/print", "/survey/xlsx"):
                self.assertEqual(self.get(who, f"{p}?y=2026&g=2&c=1")[0], 403)
        self.assertNotIn("비밀고민", self.get(self.hr, f"/letter?uid={self.uid}")[1])   # 가정으로 나가는 종이에는 없다
        self.assertEqual(self.get(self.hr, "/survey?y=2026&g=2&c=2")[0], 403)       # 옆 반
        self.assertIn("보기에 없는", self.post(self.hr, "/survey", {**f, "home": "달"})[1])
        self.assertIn("학년도가 바뀌었", self.post(self.hr, "/survey", {**f, "year": "2025"})[1])
        self.assertEqual(self.post(self.hr, "/survey", {"uid": self.uid, "year": "2026"})[0], 303)   # 모두 비우면 지운다
        self.assertNotIn("비밀고민", self.get(self.hr, f"/student?uid={self.uid}")[1])

    def test_xlsx_round_trip(self):
        con = store.connect(self.db)
        self.addCleanup(con.close)
        ms = [{"uid": self.uid2, "number": 1, "hakbun": "2201", "name": "나"}]
        survey.save(con, self.uid2, 2026, {"home": "기숙사", "career": "=1+1"})
        wb = openpyxl.load_workbook(io.BytesIO(survey.to_xlsx(con, 2026, ms)))
        ws = wb["학생 조사"]
        col = {c.value: c.column for c in ws[1]}
        self.assertEqual(ws.cell(2, col[survey.BY["career"][1]]).data_type, "s")     # 계산식이 되지 않는다
        ws.cell(2, col[survey.BY["home"][1]]).value = None                          # 빈칸은 지우지 않는다
        ws.cell(2, col[survey.BY["hard"][1]]).value = "수학, 영어"
        ws.cell(2, col[survey.BY["sleep"][1]]).value = "많이"
        ws.append(["2101", "가", "기숙사"])                                          # 이 반(권한) 학생이 아님
        b = io.BytesIO()
        wb.save(b)
        r = survey.from_xlsx(con, 2026, ms, b.getvalue())
        self.assertEqual((r["uids"], len(r["problems"])), ([self.uid2], 2), r)
        a = survey.load(con, self.uid2)[2026]["a"]
        self.assertEqual((a["home"], a["hard"], a["career"]), ("기숙사", ["수학", "영어"], "=1+1"))
        self.assertNotIn("sleep", a)
        ws["B2"] = "다른이름"
        b = io.BytesIO()
        wb.save(b)
        self.assertEqual(survey.from_xlsx(con, 2026, ms, b.getvalue())["uids"], [])
        self.assertIn("읽지 못", survey.from_xlsx(con, 2026, ms, b"zzz")["title"])


if __name__ == "__main__":
    unittest.main()
