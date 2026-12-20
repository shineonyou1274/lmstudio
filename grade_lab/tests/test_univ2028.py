"""2028 수시 교과 점수(원문 규칙) 검증. 학생·성적은 모두 가짜. 서강대는 시행계획에 실린 예시 계산 그대로."""
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import overview_html  # noqa: E402
import univ2028 as U  # noqa: E402


def sem(label, g, s, rows):
    subs = []
    for subj, k, cr, gr, ach in rows:
        subs.append({"subject": subj, "credits": cr, "grade": gr, "achievement": ach, "area": k,
                     "kyogwa": "사회(역사/도덕포함)" if k == "사회" else k})
    return {"label": label, "grade": g, "semester": s, "has_final": True, "subjects": subs}


# 서강대 2028 시행계획 28쪽 예시: 과목A 공통 4학점 1/A, B 공통 4 1/B, C 일반선택 5 2/B, D 진로선택 2 2/C, E 융합선택(사회/과학) 4 –/D
SOGANG = [sem("고1 1학기", 1, 1, [("공통국어1", "국어", 4, 1, "A"), ("공통수학1", "수학", 4, 1, "B")]),
          sem("고2 1학기", 2, 1, [("문학", "국어", 5, 2, "B"), ("기하", "수학", 2, 2, "C"), ("여행지리", "사회", 4, None, "D")])]


class TestKinds(unittest.TestCase):
    def test_kind(self):
        self.assertEqual([U.kind_of(s) for s in ("공통국어1", "한국사2", "문학", "문학과 영상", "영어 독해와 작문",
                                                 "심화 영어 독해와 작문", "미적분Ⅰ", "미적분Ⅱ", "여행지리", "체육1")],
                         ["공통", "공통", "일반", "진로", "일반", "진로", "일반", "진로", "융합", None])

    def test_round(self):
        self.assertEqual(U.rnd(Decimal("1.46665"), 4), Decimal("1.4667"))
        self.assertEqual(U.rnd(1510 / Decimal(19), 2), Decimal("79.47"))


class TestCalc(unittest.TestCase):
    def setUp(self):
        self.by = U.build(SOGANG)["by"]

    def test_sogang_official_example(self):
        r = self.by["서강대"]
        self.assertEqual(dict(r["parts"])["등급평균"], "1.4667")
        self.assertEqual(dict(r["parts"])["석차등급 점수"], "706.66/800")
        self.assertEqual(dict(r["parts"])["성취도 점수"], "79.47/100")
        self.assertEqual(r["score"], Decimal("786.13"))        # 원문 최종 반영점수

    def test_korea(self):
        # 등급 과목 100·100·95·95, 성취도만 있는 여행지리 D=67: (400+400+475+190+268)/19 × 0.8
        self.assertEqual(self.by["고려대"]["score"], Decimal("72.97"))

    def test_yonsei_A(self):
        # (70+30)·4 + (70+27)·4 + (63+27)·5 + (63+20)·2 = 1404 / 15 (융합선택은 B 그룹이라 뺀다)
        self.assertEqual(self.by["연세대"]["score"], Decimal("93.60"))

    def test_skku(self):
        # 공통 1000·0.35 = 350, 선택 970·0.35 = 339.5
        self.assertEqual(self.by["성균관대"]["score"], Decimal("689.50"))

    def test_knu_ewha_kookmin(self):
        self.assertEqual(self.by["경북대"]["score"], Decimal("390.67"))     # 5860/15
        self.assertEqual(self.by["이화여대"]["score"], Decimal("770.13"))   # (80 + 64.4)/15 × 80
        km = dict(self.by["국민대"]["parts"])
        self.assertTrue(km["인문(국·영·수·사)"].startswith("985.69/1000"))  # 98.846…×10×0.85 + 97×10×0.15

    def test_avg_only(self):
        h = self.by["한양대"]
        self.assertEqual(h["status"], "avg")
        self.assertEqual(h["score"], Decimal("1.47"))   # (4+4+10+4)/15

    def test_nine_grade_skipped(self):
        r = U.build([sem("고1 1학기", 1, 1, [("국어", "국어", 4, 7, None)])])
        self.assertFalse(r["ok"])
        self.assertIn("9등급", r["notes"][0])

    def test_html(self):
        h = overview_html.kyogwa_html(self.by["서강대"])
        self.assertIn("786.13", h)
        self.assertIn("/ 900점", h)
        self.assertIn("점수표 미공개", overview_html.kyogwa_html(self.by["중앙대"]))


if __name__ == "__main__":
    unittest.main()
