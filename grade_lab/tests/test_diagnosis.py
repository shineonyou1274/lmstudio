"""과목별 종합 진단 검증(손으로 만든 작은 자료). 실행:  python -m unittest discover -s grade_lab/tests -v"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import diagnosis  # noqa: E402
import store  # noqa: E402

# 문항 1~12번은 A(쉬움), 13~20번은 D(어려움)
BANDS = {n: ("A" if n <= 12 else "D") for n in range(1, 21)}


def setup_db(path, target_wrong, peer_wrong, peer_raws, target_raw=50):
    con = store.connect(path)
    con.execute("INSERT INTO exams VALUES ('X','전국연합',2026,10,2,NULL,NULL)")
    students = {"T": (target_raw, target_wrong)}
    for i, r in enumerate(peer_raws):
        students[f"P{i}"] = (r, peer_wrong)
    for uid, (raw, wrong) in students.items():
        con.execute("INSERT INTO students VALUES (?,?,2025,'')", (uid, uid))
        con.execute("INSERT INTO mock_scores (exam_id, uid, area, max, raw) VALUES ('X',?,'수학',100,?)", (uid, raw))
        for no, b in BANDS.items():
            con.execute("INSERT INTO mock_items VALUES ('X',?,'수학',?,?,?,?,?)", (uid, no, "1", "1", 0 if no in wrong else 1, b))
    con.commit()
    return con


class DifficultyProfile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)

    def tearDown(self):
        self.tmp.cleanup()

    def prof(self, con):
        p = diagnosis.difficulty_profile(diagnosis.ExamCache(con), "T", "수학", ["X"])
        con.close()
        return p

    def test_easy_loss(self):
        # 나: 쉬운 문항 4개 틀림(8/12), 어려운 문항 다 맞힘(8/8). 같은 점수대: 쉬운 것 다 맞힘, 어려운 것 절반(4/8)
        con = setup_db(Path(self.tmp.name) / "a.db", {1, 2, 3, 4}, {13, 14, 15, 16}, [50] * 6)
        p = self.prof(con)
        self.assertAlmostEqual(p["easy_gap"], 100 * (8 - 12) / 12)   # -33.3%p
        self.assertAlmostEqual(p["hard_gap"], 100 * (8 - 4) / 8)     # +50%p
        self.assertEqual(p["bands"]["A"], {"n": 12, "me": 100 * 8 / 12, "peer": 100.0})
        # 문항 수 기준(쉬운 10, 어려운 6)을 넘으므로 경향으로 판정
        self.assertEqual(p["pattern"], "easy_loss")

    def test_hard_block(self):
        con = setup_db(Path(self.tmp.name) / "b.db", set(range(13, 21)), {13, 14}, [50] * 6)
        p = self.prof(con)
        self.assertEqual(p["easy_gap"], 0)
        self.assertAlmostEqual(p["hard_gap"], 100 * (0 - 6) / 8)
        self.assertEqual(p["pattern"], "hard_block")

    def test_peers_are_same_score_only(self):
        # 같은 점수대(±8점) 5명 + 점수가 먼 학생 5명(모두 다 틀림). 먼 학생은 비교에 쓰지 않아야 한다
        con = setup_db(Path(self.tmp.name) / "c.db", set(), set(), [50, 52, 55, 45, 58] + [95] * 5)
        con.execute("UPDATE mock_items SET ok=0 WHERE uid IN ('P5','P6','P7','P8','P9')")
        p = self.prof(con)
        self.assertEqual(p["peers"], 5)
        self.assertEqual(p["bands"]["A"]["peer"], 100.0)

    def test_too_few_peers_skips_exam(self):
        con = setup_db(Path(self.tmp.name) / "d.db", {1}, set(), [50, 50])
        p = self.prof(con)
        self.assertEqual(p["exams"], [])
        self.assertIsNone(p["pattern"])


class SubareaFlags(unittest.TestCase):
    def rows(self, gaps, mx=40, name="문제해결"):
        return [(name, [{"label": str(i), "got": 0, "max": mx, "national": 0, "gap": g} for i, g in enumerate(gaps)])]

    def test_repeated_weakness_only(self):
        weak, _ = diagnosis.subarea_flags([], self.rows([-20, -18, -5]))     # 3회 중 2회 낮고 평균 -14.3 → 평균 기준 미달
        self.assertEqual(weak, [])
        weak, _ = diagnosis.subarea_flags([], self.rows([-20, -18, -10]))    # 2회 낮고 평균 -16 → 약점
        self.assertEqual([w[1] for w in weak], ["문제해결"])
        weak, _ = diagnosis.subarea_flags([], self.rows([-40, 0, 0]))        # 한 번만 크게 낮음 → 약점 아님
        self.assertEqual(weak, [])

    def test_small_areas_ignored(self):
        weak, _ = diagnosis.subarea_flags([], self.rows([-50, -50, -50], mx=4))
        self.assertEqual(weak, [])

    def test_strength_needs_every_time(self):
        _, strong = diagnosis.subarea_flags([], self.rows([20, 30, 16]))
        self.assertEqual([s[1] for s in strong], ["문제해결"])
        _, strong = diagnosis.subarea_flags([], self.rows([20, 30, 10]))
        self.assertEqual(strong, [])


class Sentences(unittest.TestCase):
    def test_many_subjects_combined(self):
        out = {"facts": [], "questions": []}
        hits = [(a, -13, "최근 3회", [1, 2]) for a in ("국어", "수학", "영어")]
        diagnosis._pattern_sentences({"easy_loss": hits, "hard_block": []}, out)
        self.assertEqual(len(out["facts"]), 1)
        self.assertIn("여러 과목(국어·수학·영어)", out["facts"][0]["text"])
        self.assertEqual(out["questions"][0]["lines"], ["국어 (1, 2번)", "수학 (1, 2번)", "영어 (1, 2번)"])

    def test_no_empty_item_list(self):
        out = {"facts": [], "questions": []}
        diagnosis._pattern_sentences({"easy_loss": [("한국사", -15, "최근 3회", [])], "hard_block": []}, out)
        self.assertNotIn("(번)", out["questions"][0]["text"])


if __name__ == "__main__":
    unittest.main()
