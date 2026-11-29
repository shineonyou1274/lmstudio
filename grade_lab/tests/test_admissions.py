"""진학 참고 검증: 수능 최저 계산과 9등급 환산. 실행:  python -m unittest discover -s grade_lab/tests -v"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import admissions as ad  # noqa: E402


class MinRule(unittest.TestCase):
    def test_korea_univ_academic(self):
        r = next(x for x in ad.RULES if x["name"] == "학업우수전형")
        g = {"국어": 2, "수학": 3, "영어": 2, "사회": 2, "과학": 4, "한국사": 4}
        ok, how = ad.check_min(r["rule"], g, r["hist"], g["한국사"])
        self.assertTrue(ok)                                   # 2+3+2+2(탐구 상위1) = 9
        self.assertIn("= 9", how)
        self.assertFalse(ad.check_min(r["rule"], dict(g, 수학=4), r["hist"], 4)[0])   # 10
        self.assertFalse(ad.check_min(r["rule"], g, r["hist"], 5)[0])                   # 한국사 5등급

    def test_pnu_must_include_math(self):
        r = next(x for x in ad.RULES if x["univ"] == "부산대" and "자연과학대" in x["units"])
        g = {"국어": 1, "수학": 4, "영어": 1, "사회": 1, "과학": 1}
        self.assertTrue(ad.check_min(r["rule"], g)[0])        # 수학 포함 2개: 수학4 + 1 = 5 → 5 이내라 충족
        g["수학"] = 5
        self.assertFalse(ad.check_min(r["rule"], g)[0])
        g["수학"] = 3
        self.assertTrue(ad.check_min(r["rule"], g)[0])

    def test_two_subject_average(self):
        r = next(x for x in ad.RULES if "의예" in x["units"])
        rule = dict(r["rule"], tam="avg2")
        ok, how = ad.check_min(rule, {"국어": 3, "수학": 1, "영어": 3, "사회": 1, "과학": 2})
        self.assertFalse(ok)                                  # 수학1 + 탐구 평균1.5 + 국어3 = 5.5 > 4
        self.assertIn("5.5", how)

    def test_none_rule(self):
        self.assertEqual(ad.check_min(None, {}), (True, "최저 없음"))


class Convert(unittest.TestCase):
    def test_to_9(self):
        self.assertEqual(ad.to_9(1), 1.0)
        self.assertAlmostEqual(ad.to_9(17), 3.0)
        self.assertAlmostEqual(ad.to_9(50), 5.0)
        self.assertTrue(3 < ad.to_9(20) < 4)
        self.assertEqual(ad.to_9(99.5), 9.0)

    def test_verdict(self):
        self.assertEqual(ad.verdict(1.5, 2.0, 2.3), "안정")
        self.assertEqual(ad.verdict(2.2, 2.0, 2.3), "적정")
        self.assertEqual(ad.verdict(2.7, 2.0, 2.3), "소신")
        self.assertEqual(ad.verdict(3.0, 2.0, 2.3), "도전")
        self.assertIsNone(ad.verdict(2.0, None, None))

    def test_cut_data_loaded(self):
        rows = ad.load_cuts()
        self.assertEqual({r["대학"] for r in rows}, {"고려대", "부산대"})
        self.assertTrue(any(r["전형_2027"] == "학업우수" for r in rows))


if __name__ == "__main__":
    unittest.main()
