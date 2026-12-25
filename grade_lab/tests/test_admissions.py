"""진학 참고 검증: 수능 최저 계산과 9등급 환산. 실행:  python -m unittest discover -s grade_lab/tests -v"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import admissions as ad  # noqa: E402


def rule_of(name, label="", univ=None):
    g = next(x for x in ad.RULES if x["name"] == name and univ in (None, x["univ"]))
    return next(r for lb, r in g["rules"] if label in lb)


class MinRule(unittest.TestCase):
    def test_yonsei_separate_science_and_caps(self):
        rule = rule_of("종합인재형", "인문")
        g = {"국어": 2, "수학": 4, "영어": 3, "사회": 2, "과학": 5, "한국사": 4}
        ok, how = ad.check_min(rule, g)
        self.assertTrue(ok)                                   # 국어2 + 사회2 = 4, 영어 3, 한국사 4
        self.assertFalse(ad.check_min(rule, dict(g, 영어=4))[0])
        self.assertFalse(ad.check_min(rule, dict(g, 국어=5, 수학=5))[0])   # 국·수 중 하나는 꼭: 5 + 2 = 7
        nat = rule_of("종합인재형", "자연")
        self.assertFalse(ad.check_min(nat, dict(g, 수학=4))[0])           # 수학 포함 2개: 4 + 2 = 6

    def test_hanyang_each_three(self):
        rule = rule_of("추천형", "자연", "한양대")
        self.assertTrue(ad.check_min(rule, {"국어": 3, "수학": 3, "영어": 2, "사회": 4, "과학": 3})[0])
        self.assertFalse(ad.check_min(rule, {"국어": 3, "수학": 4, "영어": 2, "사회": 1, "과학": 1})[0])   # 수학 4

    def test_skku_five_areas(self):
        rule = rule_of("융합인재")
        self.assertTrue(ad.check_min(rule, {"국어": 3, "수학": 4, "영어": 2, "사회": 1, "과학": 6})[0])   # 사1 영2 국3 = 6


    def test_korea_univ_academic(self):
        rule = rule_of("학업우수전형")
        g = {"국어": 2, "수학": 3, "영어": 2, "사회": 2, "과학": 4, "한국사": 4}
        ok, how = ad.check_min(rule, g)
        self.assertTrue(ok)                                   # 2+3+2+2(탐구 상위1) = 9
        self.assertIn("= 9", how)
        self.assertFalse(ad.check_min(rule, dict(g, 수학=4))[0])     # 10
        self.assertFalse(ad.check_min(rule, dict(g, 한국사=5))[0])   # 한국사 5등급

    def test_pnu_must_include_math(self):
        rule = rule_of("교과우수전형", "자연과학")
        g = {"국어": 1, "수학": 4, "영어": 1, "사회": 1, "과학": 1}
        self.assertTrue(ad.check_min(rule, g)[0])             # 수학 포함 2개: 수학4 + 1 = 5 → 5 이내라 충족
        g["수학"] = 5
        self.assertFalse(ad.check_min(rule, g)[0])

    def test_two_subject_average(self):
        rule = dict(rule_of("교과우수전형", "의예"), tam="avg2")
        ok, how = ad.check_min(rule, {"국어": 3, "수학": 1, "영어": 3, "사회": 1, "과학": 2})
        self.assertFalse(ok)                                  # 수학1 + 탐구 평균1.5 + 국어3 = 5.5 > 4
        self.assertIn("5.5", how)

    def test_pnu_medicine_uses_two_subject_average(self):
        rule = rule_of("교과우수전형", "의예과")
        g = {"국어": 2, "수학": 1, "영어": 3, "사회": 1, "과학": 4}
        self.assertFalse(ad.check_min(rule, g)[0])                 # 수1 + 국2 + 탐구 평균 2.5 = 5.5 (상위 1과목이면 4로 충족)
        best1 = rule_of("교과우수전형", "치의예")
        self.assertTrue(ad.check_min(best1, g)[0])                 # 치의예·한의는 상위 1과목: 수1 + 탐1 + 국2 = 4
        ok, _ = ad.check_min(rule, {"국어": 1, "수학": 1, "영어": 1, "사회": 1})   # 과학 결시여도 멈추지 않는다
        self.assertTrue(ok)                                        # 탐구 없이 국·수·영으로 3

    def test_none_rule(self):
        self.assertEqual(ad.check_min(None, {}), (True, "최저 없음"))


class Convert(unittest.TestCase):
    def test_to_9(self):
        # 부산교육청 실측 대응표(표 2-A) 원표 값은 그대로, 사이는 직선으로
        import grade_conv as gc
        self.assertEqual(ad.to_9(0), 1.0)
        self.assertAlmostEqual(ad.to_9(0.68), 1.28)
        self.assertAlmostEqual(ad.to_9(16.58), 3.30)
        self.assertAlmostEqual(ad.to_9(49.96), 5.03)
        self.assertAlmostEqual(ad.to_9(100), 9.0)
        self.assertTrue(2.25 < ad.to_9(6) < 2.39)
        self.assertAlmostEqual(gc.top_from_avg5(1.42), 5.44)
        self.assertAlmostEqual(gc.eq9_from_avg5(2.5), 4.18)
        self.assertAlmostEqual(gc.top_from_avg5(55 / 39), 5.315498575, places=6)     # 선생님 엑셀 2번 시트 보간 결과와 같다
        self.assertAlmostEqual(gc.eq9_from_avg5(55 / 39), 2.230512821, places=6)
        self.assertEqual(len(gc.TABLE), 29)
        # 예전 방식(과목 하나의 비율표)보다 평균 등급을 덜 좋게 본다: 상위 10%는 9등급 평균 약 2.8
        self.assertTrue(2.7 < ad.to_9(10) < 2.9)

    def test_verdict(self):
        self.assertEqual(ad.verdict(1.5, 2.0, 2.3), "안정")
        self.assertEqual(ad.verdict(2.2, 2.0, 2.3), "적정")
        self.assertEqual(ad.verdict(2.7, 2.0, 2.3), "소신")
        self.assertEqual(ad.verdict(3.0, 2.0, 2.3), "도전")
        self.assertIsNone(ad.verdict(2.0, None, None))

    def test_document_screening_is_not_called_safe(self):
        """종합전형에는 안정·적정을 붙이지 않는다."""
        self.assertEqual([ad.overlap(x, 2.0, 2.3) for x in (1.5, 2.7, 3.0)], ["범위 안", "범위 근처", "범위 밖"])
        o = {"pos": {"top": 5}, "scale": 5, "overall": 1.4, "mocks": []}
        got = {u["v"] for g in ad.build(o)["groups"] if g["r"]["track"] == "학생부종합" for u in g["units"]}
        self.assertTrue(got and got <= {"범위 안", "범위 근처", "범위 밖", "실기"}, got)

    def test_table_never_mixes_tracks(self):
        """한 줄에 다른 전형의 최저·교과 점수·선배 기록을 섞지 않는다."""
        import visuals
        g = {"국어": 3, "수학": 3, "영어": 3, "사회": 3, "과학": 3, "한국사": 3}
        o = {"pos": None, "scale": 5, "overall": None, "mocks": [{"label": "3월", "areas": {k: {"grade": v} for k, v in g.items()}}]}
        al = {"by_pane": {"부산대": [{"track": "학생부교과", "near_n": 7, "near_ok": 2}, {"track": "학생부종합", "near_n": 3, "near_ok": 3}]}}
        rows = visuals.univ_rows(ad.build(o), None, {"ok": True, "gyogwa": {"score": 78.95}}, al)
        pnu = {r["name"]: r for r in rows if r["univ"] == "부산대"}
        a, b = pnu["교과우수전형"], pnu["서류전형(신설)"]
        self.assertEqual((a["near_ok"], a["near_n"], a["lines"][1]["count"], a["lines"][1]["state"]), (2, 7, "0/1", "1등급 모자람"))
        self.assertIn("78.95", a["score"])
        self.assertEqual((b["near_ok"], b["near_n"], b["lines"][0]["count"]), (3, 3, "1/1"))
        self.assertNotIn("78.95", b["score"])
        h = visuals.univ_table(rows, ["부산대"], True)
        self.assertIn("사례 3건", h)                           # 적은 사례는 비율로 적지 않는다
        self.assertEqual(h.count("<tr"), h.count("</tr>"))

    def test_rural(self):
        import rural
        d = rural.load()
        self.assertEqual((d["year"], len(d["rows"])), (2027, 138))
        self.assertIn("학생부80+서류20", rural.pane_html("부산대"))
        self.assertIn("진주교육대학교", rural.pane_html("교대"))
        self.assertNotIn("ERICA", rural.pane_html("한양대"))        # 다른 캠퍼스는 본교 탭에 넣지 않는다
        self.assertEqual(rural.table_html(["전남대"]).count("data-kind="), 138)

    def test_regional_rules(self):
        def rule(univ, name, unit):
            g = next(g for g in ad.RULES if g["univ"] == univ and g["name"] == name)
            return next(r for u, r in g["rules"] if unit in u)
        A = {"국어": 4, "수학": 3, "영어": 3, "사회": 2, "과학": 5, "한국사": 1}
        self.assertTrue(ad.judge(rule("충북대", "학생부교과전형", "인문"), A)[0])
        self.assertTrue(ad.judge(rule("전북대", "일반학생·지역인재", "공학"), dict(A, 과학=5))[0])
        self.assertFalse(ad.judge(rule("전북대", "일반학생·지역인재", "수학과학교육"), dict(A, 과학=5))[0])    # 수학 3 + 과학 5 > 7
        self.assertTrue(ad.judge(rule("건국대", "KU지역균형", "인문"), A)[0])          # 한국사 1 + 탐구 2 + 영어 3
        hd = rule("한동대", "G-Challenge", "전 학부")
        self.assertEqual((ad.rule_text(hd), ad.judge(hd, A)[0], ad.judge(hd, dict(A, 영어=2))[0]), ("영어 2등급 이내", False, True))
        vet = rule("경상국립대", "일반전형·지역인재전형", "수의예")                       # 탐구 평균 2.5 → 2
        self.assertTrue(ad.judge(vet, {"국어": 3, "수학": 2, "영어": 2, "사회": 2, "과학": 3})[0])
        self.assertIn("과학 포함", ad.rule_text(rule("경상국립대", "일반전형·지역인재전형", "화학교육")))

    def test_univ_info(self):
        import json
        import tempfile
        from unittest import mock

        import univinfo as ui
        real = json.loads(ui.FILE.read_text(encoding="utf-8"))["rows"]
        self.assertEqual(ui.problems(real), [])                      # 출처 없는 내용은 싣지 않는다
        row = {"univ": "가나대", "kind": "open", "what": "자유전공", "text": "<b>설명", "src": "가짜 문서 1쪽", "pane": "고려대"}
        self.assertEqual(len(ui.problems([row, dict(row, src=""), dict(row, kind="x")])), 2)
        self.assertIn("확인된 것 없음: 계약학과", ui.pane_html("서울대"))
        self.assertIn("2028 시행계획 기준", ui.pane_html("부산대"))
        self.assertIn("고려대 세종캠퍼스 · 캠퍼스 지위", ui.pane_html("고려대"))
        self.assertEqual(ui.pane_html("사관학교"), "")
        self.assertNotIn("<a", ui._link("javascript:alert(1)"))
        self.assertIn("href='https://a.kr/%EA%B0%80%20%EB%82%98.pdf'", ui._link("https://a.kr/가 나.pdf"))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            f = Path(t) / "i.json"
            f.write_text(json.dumps({"updated": "2026-12-25", "rows": [row, dict(row, src="", what="근거없음")]}), encoding="utf-8")
            with mock.patch.object(ui, "FILE", f):
                h, tb = ui.pane_html("고려대"), ui.table_html(["고려대"])
                self.assertIn("가나대 · 자유전공", h)
                self.assertIn("&lt;b&gt;설명", h)
                self.assertNotIn("근거없음", h + tb)
                self.assertIn("아직 자료 없음: 캠퍼스·분교", h)
                self.assertNotIn("확인된 것 없음", h)
                self.assertNotIn("가나대", ui.pane_html("연세대"))
                self.assertEqual(tb.count("data-kind="), 1)

    def test_cut_data_loaded(self):
        rows = ad.load_cuts()
        self.assertEqual({r["대학"] for r in rows}, {"서울대", "연세대", "고려대", "성균관대", "한양대", "부산대", "경북대"})
        for g in ad.RULES:                                     # 합격선을 이으려는 전형 이름이 자료에 실제로 있다
            if g["cut_from"]:
                self.assertTrue(any(r["대학"] == g["univ"] and r["전형_2027"] == g["cut_from"] for r in rows), g["name"])
        self.assertTrue(any(r["전형_2027"] == "학업우수" for r in rows))


if __name__ == "__main__":
    unittest.main()
