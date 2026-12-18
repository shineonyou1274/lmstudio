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

    def test_cut_data_loaded(self):
        rows = ad.load_cuts()
        self.assertEqual({r["대학"] for r in rows}, {"서울대", "연세대", "고려대", "성균관대", "한양대", "부산대", "경북대"})
        for g in ad.RULES:                                     # 합격선을 이으려는 전형 이름이 자료에 실제로 있다
            if g["cut_from"]:
                self.assertTrue(any(r["대학"] == g["univ"] and r["전형_2027"] == g["cut_from"] for r in rows), g["name"])
        self.assertTrue(any(r["전형_2027"] == "학업우수" for r in rows))


if __name__ == "__main__":
    unittest.main()
