"""성적통지표 PDF 읽기 검증. 실행:  python -m unittest discover -s grade_lab/tests -v

가상 통지표 PDF(tests/fixtures)를 읽어, PDF를 만들 때 넣은 '정답 값'과 한 칸도 다르지 않은지 대조한다.
가상 PDF는 make_tongjipyo.py로 만든다(개발용). 실제 학생 PDF는 저장소에 넣지 않는다.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIX = Path(__file__).parent / "fixtures"

try:
    import pdfplumber  # noqa: F401
    HAVE = True
except ImportError:
    HAVE = False

import tongjipyo  # noqa: E402


@unittest.skipUnless(HAVE, "pdfplumber가 설치되어 있지 않음 (pip install pdfplumber)")
class ReadSample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = tongjipyo.read_pdf(FIX / "tongjipyo_sample.pdf")
        cls.truth = json.loads((FIX / "tongjipyo_sample.truth.json").read_text(encoding="utf-8"))

    def test_no_problems(self):
        self.assertEqual(self.res["problems"], [])
        for p in self.res["pages"]:
            self.assertEqual(p["problems"], [], p["page"])

    def test_every_value_matches_truth(self):
        self.assertEqual(len(self.res["pages"]), len(self.truth["students"]))
        for got, want in zip(self.res["pages"], self.truth["students"]):
            for k, v in self.truth["exam"].items():
                self.assertEqual(got["exam"][k], v, k)
            self.assertEqual(got["student"], want["student"])
            self.assertEqual(got["areas"], want["areas"])
            self.assertEqual(got["subareas"], want["subareas"])
            self.assertEqual(got["supplement"], want["supplement"])
            self.assertEqual(got["items"], want["items"])
            self.assertEqual(got["inquiry_names"], want["inquiry_names"])
            self.assertEqual(got["page"]["index"], want["page"]["index"])
            self.assertEqual(got["page"]["total"], want["page"]["total"])


@unittest.skipUnless(HAVE, "pdfplumber가 설치되어 있지 않음")
class ReadBroken(unittest.TestCase):
    """일부러 틀린 값을 넣은 통지표: 검산이 정확히 그 학생·그 문제를 잡아야 한다."""

    @classmethod
    def setUpClass(cls):
        cls.res = tongjipyo.read_pdf(FIX / "tongjipyo_broken.pdf")

    def test_catches_planted_errors(self):
        by_no = {p["student"]["number"]: p["problems"] for p in self.res["pages"]}
        self.assertEqual(by_no[1], [])
        self.assertTrue(any("영어" in m and "원점수" in m for m in by_no[2]), by_no[2])
        self.assertTrue(any("국어 7번" in m for m in by_no[3]), by_no[3])
        self.assertEqual(by_no[4], [])

    def test_check_summary_hides_names(self):
        text = tongjipyo.summary(self.res, show_names=False)
        self.assertNotIn("가상학생", text)
        self.assertIn("확인 필요: 2명", text)


class CheckRules(unittest.TestCase):
    def test_absolute_grade_rule(self):
        rec = {"items": {}, "subareas": {}, "areas": {"영어": {"raw": 90, "grade": 2}, "한국사": {"raw": 39, "grade": 2}}}
        msgs = tongjipyo.check(rec)
        self.assertTrue(any("영어" in m for m in msgs))
        self.assertFalse(any("한국사" in m and "등급" in m for m in msgs))  # 39점은 2등급(35~39)

    def test_math_subjective_marking(self):
        rows = [{"no": 22, "answer": "B20", "key": "B20", "ok": True, "band": "C"},
                {"no": 23, "answer": "BBB", "key": "B86", "ok": False, "band": "D"}]
        self.assertEqual(tongjipyo.check({"items": {"수학": rows}, "subareas": {}, "areas": {}}), [])
        # 실제 통지표에서 확인한 표기: 십의 자리에 0을 표시한 B03은 BB3(=3)과 같은 답이다
        v = tongjipyo.subjective_value
        self.assertEqual([v("BB3"), v("B03"), v("003"), v("B20"), v("157")], [3, 3, 3, 20, 157])
        self.assertEqual([v("BBB"), v("B0B"), v("1D3"), v("")], [None, None, None, None])
        rows = [{"no": 24, "answer": "B03", "key": "BB3", "ok": True, "band": "C"}]
        self.assertEqual(tongjipyo.check({"items": {"수학": rows}, "subareas": {}, "areas": {}}), [])


if __name__ == "__main__":
    unittest.main()
