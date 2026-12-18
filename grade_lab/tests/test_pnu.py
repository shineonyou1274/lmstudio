"""부산대 2028 학생부교과 교과 성적 계산 검증(원문 p.13~14·25 규칙). 학생·성적은 모두 가짜."""
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import overview_html  # noqa: E402
import pnu  # noqa: E402


def sem(label, g, s, rows, kyogwa=True):
    subs = []
    for subj, k, cr, gr in rows:
        r = {"subject": subj, "credits": cr, "grade": gr, "area": "한국사" if "한국사" in subj else k}
        if kyogwa:
            r["kyogwa"] = "사회(역사/도덕포함)" if k == "사회" else k
        subs.append(r)
    return {"label": label, "grade": g, "semester": s, "has_final": True, "subjects": subs}


SEMS = [
    sem("고1 1학기", 1, 1, [("공통국어1", "국어", 4, 1), ("공통수학1", "수학", 4, 2), ("공통영어1", "영어", 4, 1),
                          ("한국사1", "사회", 3, 3), ("통합사회1", "사회", 4, 1), ("통합과학1", "과학", 4, 2),
                          ("체육1", "체육", 2, None), ("정보", "기술·가정/정보", 2, 1)]),
    sem("고2 1학기", 2, 1, [("문학", "국어", 4, 1), ("대수", "수학", 4, 2), ("영어Ⅰ", "영어", 4, 1),
                          ("세계시민과 지리", "사회", 3, 1), ("물리학", "과학", 3, 4)]),
]


class PNU(unittest.TestCase):
    def test_trunc(self):
        self.assertEqual(pnu.trunc4(Fraction(3568, 36)), Fraction(991111, 10000))
        self.assertEqual(pnu.trunc4(Fraction(792888888, 10 ** 7)), Fraction(792888, 10000))

    def test_gyogwa_score(self):
        r = pnu.build(SEMS)
        subs = r["subjects"]
        self.assertEqual(len(subs), 11)                              # 체육(등급 없음)·정보(반영교과 아님) 제외
        # Σ변환×학점 = 국100·4 + 수98·4 + 영100·4 + 한국사95·3 + 통사100·4 + 통과98·4 + 문학100·4 + 대수98·4 + 영Ⅰ100·4 + 지리100·3 + 물리90·3
        total, credits = 400 + 392 + 400 + 285 + 400 + 392 + 400 + 392 + 400 + 300 + 270, 41
        avg = pnu.trunc4(Fraction(total, credits))
        self.assertEqual(r["gyogwa"]["avg100"], avg)
        self.assertEqual(r["gyogwa"]["score"], pnu.trunc4(avg * 80 / 100))
        self.assertAlmostEqual(float(r["gyogwa"]["score"]), 78.6536, places=4)
        # 한국사를 빼면 따로 보여 준다
        self.assertAlmostEqual(float(r["gyogwa_no_history"]["score"]),
                               float(pnu.trunc4(pnu.trunc4(Fraction(total - 285, 38)) * 80 / 100)))

    def test_tamgu(self):
        r = pnu.build(SEMS)
        t = r["tamgu"]["인문·사회"]
        # 우수과목: 국·영·사 선택과목 중 1등급 = 문학, 영어Ⅰ, 세계시민과 지리 → 0.15 (공통국어1·공통영어1·통합사회1은 공통과목)
        self.assertEqual(sorted(t["ones"]), ["문학", "세계시민과 지리", "영어Ⅰ"])
        self.assertEqual(t["B"], Fraction(15, 100))
        self.assertEqual(t["stage1"], pnu.trunc4(t["A"] + t["B"]))
        self.assertEqual(r["tamgu"]["자연"]["ones"], [])                # 수·과 선택과목 1등급 없음
        self.assertEqual(r["tamgu"]["자연"]["per"]["과학"], pnu.trunc4(Fraction(97.5 * 4 + 90 * 3).limit_denominator() / 7))

    def test_kyogwa_from_name_when_computed(self):
        r = pnu.build([sem("고1 1학기", 1, 1, [("공통국어1", "국어", 4, 2), ("한국사1", "사회", 3, 1)], kyogwa=False)])
        self.assertEqual({s["kyogwa"] for s in r["subjects"]}, {"국어", "사회"})

    def test_limits(self):
        self.assertFalse(pnu.build([])["ok"])
        nine = pnu.build([sem("고1 1학기", 1, 1, [("국어", "국어", 4, 7)])])
        self.assertFalse(nine["ok"])
        self.assertIn("9등급", nine["notes"][0])
        late = SEMS + [sem("고3 2학기", 3, 2, [("독서", "국어", 4, 5)])]
        self.assertEqual(pnu.build(late)["gyogwa"], pnu.build(SEMS)["gyogwa"])

    def test_html(self):
        h = overview_html.pnu_html(pnu.build(SEMS))
        for part in ("78.6536", "한국사를 빼면", "탐구전형", "인문·사회", "인쇄 p.13~14·25"):
            self.assertIn(part, h)


if __name__ == "__main__":
    unittest.main()
