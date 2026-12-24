"""누적 저장소 검증. 실행:  python -m unittest discover -s grade_lab/tests -v"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIX = Path(__file__).parent / "fixtures"

import store  # noqa: E402

try:
    import pdfplumber  # noqa: F401
    HAVE = True
except ImportError:
    HAVE = False


def R(hakbun, name, prev=""):
    return {"hakbun": hakbun, "name": name, "prev_hakbun": prev}


class Hakbun(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(store.parse_hakbun("2103"), (2, 1, 3))
        self.assertEqual(store.parse_hakbun("31025"), (3, 10, 25))
        with self.assertRaises(ValueError):
            store.parse_hakbun("21a3")


class Roster(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.con = store.connect(Path(self.tmp.name) / "t.db")
        # 2025년 1학년: '김가'가 두 명(동명이인)
        rep = store.import_roster(self.con, 2025, [R("1101", "김가"), R("1102", "이나"), R("1103", "박다"),
                                                   R("1201", "최라"), R("1202", "김 가")])
        self.assertEqual(rep["new"], 5)
        self.uid = {hb: u for hb, u in self.con.execute("SELECT hakbun, uid FROM enrollments WHERE school_year=2025")}

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def uid_of(self, year, hakbun):
        r = self.con.execute("SELECT uid FROM enrollments WHERE school_year=? AND hakbun=?", (year, hakbun)).fetchone()
        return r and r[0]

    def test_promotion_links_unique_names_only(self):
        rep = store.import_roster(self.con, 2026, [R("2101", "이나"), R("2102", "최라"), R("2103", "박다"),
                                                   R("2201", "김가"), R("2202", "김가"), R("2203", "정마")])
        self.assertEqual(rep["linked"], 3)
        self.assertEqual(self.uid_of(2026, "2101"), self.uid["1102"])
        self.assertEqual(self.uid_of(2026, "2103"), self.uid["1103"])
        pend = {hb: why for hb, _, why in rep["pending"]}
        self.assertEqual(set(pend), {"2201", "2202", "2203"})   # 동명이인 2명 + 전입생 1명은 자동으로 잇지 않음
        self.assertIn("여러 명", pend["2201"])
        self.assertIn("찾지 못함", pend["2203"])
        # 선생님이 직접 잇기
        store.link(self.con, 2026, "2201", self.uid["1202"])
        store.link(self.con, 2026, "2202", self.uid["1101"])
        new_uid = store.link(self.con, 2026, "2203", "new")
        self.assertTrue(new_uid.startswith("2025-"))  # 2학년 전입생은 2025년 입학 학년으로 번호를 받음
        self.assertEqual(self.uid_of(2026, "2202"), self.uid["1101"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM roster_pending").fetchone()[0], 0)

    def test_pending_lists_candidates_same_name_first(self):
        store.import_roster(self.con, 2026, [R("2101", "이나"), R("2201", "김가"), R("2202", "김가")])
        p = {x["hakbun"]: x for x in store.pending(self.con)}
        self.assertEqual(set(p), {"2201", "2202"})
        c = p["2201"]["cands"]
        self.assertEqual(p["2201"]["same"], 2)
        self.assertEqual([x["hakbun"] for x in c[:2]], ["1101", "1202"])      # 같은 이름이 먼저
        self.assertNotIn(self.uid["1102"], [x["uid"] for x in c])            # 이미 올해 명부에 이어진 학생은 빠짐

    def test_roster_csv_with_grade_class_number(self):
        p = Path(self.tmp.name) / "m.csv"
        p.write_text("학년,반,번호,성명\n3,1,5,김가\n3,10,12,이나\n", encoding="utf-8-sig")
        self.assertEqual([(r["hakbun"], r["name"]) for r in store.read_roster_csv(p)], [("3105", "김가"), ("31012", "이나")])

    def test_prev_hakbun_resolves_same_names(self):
        rep = store.import_roster(self.con, 2026, [R("2201", "김가", "1202"), R("2202", "김가", "1101")])
        self.assertEqual(rep["pending"], [])
        self.assertEqual(self.uid_of(2026, "2201"), self.uid["1202"])
        self.assertEqual(self.uid_of(2026, "2202"), self.uid["1101"])

    def test_prev_hakbun_name_mismatch_is_held(self):
        rep = store.import_roster(self.con, 2026, [R("2201", "박다", "1101")])
        self.assertIn("이름이 다름", rep["pending"][0][2])

    def test_rerun_is_idempotent(self):
        rows = [R("2101", "이나"), R("2102", "최라")]
        store.import_roster(self.con, 2026, rows)
        rep = store.import_roster(self.con, 2026, rows)
        self.assertEqual((rep["already"], rep["linked"], rep["pending"]), (2, 0, []))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM students").fetchone()[0], 5)


class RosterAnyStart(unittest.TestCase):
    """명부는 어느 학년부터, 어떤 순서로 넣어도 같은 학생으로 이어져야 한다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.con = store.connect(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def uid(self, year, hakbun):
        r = self.con.execute("SELECT uid FROM enrollments WHERE school_year=? AND hakbun=?", (year, hakbun)).fetchone()
        return r and r[0]

    def test_start_at_grade2_then_add_grade1_and_grade3(self):
        rep = store.import_roster(self.con, 2026, [R("2101", "가"), R("2102", "나"), R("2103", "다")])
        self.assertEqual((rep["new"], rep["pending"]), (3, []))               # 앞뒤 명부가 없으면 이 학년부터 시작
        self.assertTrue(self.uid(2026, "2101").startswith("2025-"))           # 2학년이므로 2025학년도 입학
        # 나중에 지난해 1학년 명부를 넣음: '다'는 1학년 때 없었고(전입), '라'는 2학년이 되기 전에 떠남
        rep = store.import_roster(self.con, 2025, [R("1201", "나"), R("1305", "가"), R("1110", "라")])
        self.assertEqual((rep["linked"], rep["new"]), (2, 1))
        self.assertEqual(self.uid(2025, "1305"), self.uid(2026, "2101"))
        self.assertEqual(self.uid(2025, "1201"), self.uid(2026, "2102"))
        # 다음 해 3학년 명부
        rep = store.import_roster(self.con, 2027, [R("3101", "다"), R("3102", "가")])
        self.assertEqual(rep["linked"], 2)
        self.assertEqual(self.uid(2027, "3102"), self.uid(2025, "1305"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM students").fetchone()[0], 4)

    def test_start_at_grade1(self):
        rep = store.import_roster(self.con, 2026, [R("1101", "가"), R("1102", "나")])
        self.assertEqual(rep["new"], 2)
        self.assertTrue(self.uid(2026, "1101").startswith("2026-"))

    def test_backward_same_names_wait_for_teacher(self):
        store.import_roster(self.con, 2026, [R("2101", "김가"), R("2201", "김가")])
        rep = store.import_roster(self.con, 2025, [R("1101", "김가"), R("1201", "김가")])
        self.assertEqual(len(rep["pending"]), 2)
        self.assertIn("여러 명", rep["pending"][0][2])
        store.link(self.con, 2025, "1101", self.uid(2026, "2201"))
        self.assertEqual(self.uid(2025, "1101"), self.uid(2026, "2201"))


@unittest.skipUnless(HAVE, "pdfplumber가 설치되어 있지 않음")
class ImportPdf(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.con = store.connect(Path(self.tmp.name) / "t.db")
        # 가상 통지표: 2026학년도 고2, 1반 1~6번 가상학생01~06. 2025년 1학년 명부부터 넣어 진급까지 거친다.
        store.import_roster(self.con, 2025, [R(f"13{n:02d}", f"가상학생{n:02d}") for n in range(1, 7)])
        store.import_roster(self.con, 2026, [R(f"21{n:02d}", f"가상학생{n:02d}") for n in range(1, 7)])

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def count(self, sql, *a):
        return self.con.execute(sql, a).fetchone()[0]

    def test_import_then_reimport(self):
        rep = store.import_pdf(self.con, FIX / "tongjipyo_sample.pdf")
        self.assertEqual((rep["exam_id"], rep["saved"], rep["held"]), ("2026-10-고2-전국연합", 6, []))
        self.assertEqual(self.count("SELECT COUNT(*) FROM mock_items"), 6 * 190)
        self.assertEqual(self.count("SELECT COUNT(*) FROM mock_scores"), 6 * 6)
        rep = store.import_pdf(self.con, FIX / "tongjipyo_sample.pdf")
        self.assertEqual((rep["saved"], rep["same"]), (0, 6))
        self.assertIsNotNone(rep["seen_before"])
        self.assertEqual(self.count("SELECT COUNT(*) FROM mock_sheets"), 6)

    def test_values_survive_round_trip(self):
        import json
        store.import_pdf(self.con, FIX / "tongjipyo_sample.pdf")
        truth = json.loads((FIX / "tongjipyo_sample.truth.json").read_text(encoding="utf-8"))
        st = truth["students"][2]
        uid = self.con.execute("SELECT uid FROM enrollments WHERE school_year=2026 AND hakbun='2103'").fetchone()[0]
        # 1학년 때 고유번호와 같아야 한다(진급 연결)
        self.assertEqual(uid, self.con.execute("SELECT uid FROM enrollments WHERE school_year=2025 AND hakbun='1303'").fetchone()[0])
        raw = self.con.execute("SELECT raw, grade FROM mock_scores WHERE uid=? AND area='영어'", (uid,)).fetchone()
        self.assertEqual(raw, (st["areas"]["영어"]["raw"], st["areas"]["영어"]["grade"]))
        ok = [r[0] for r in self.con.execute("SELECT ok FROM mock_items WHERE uid=? AND subject='수학' ORDER BY item_no", (uid,))]
        self.assertEqual(ok, [int(r["ok"]) for r in st["items"]["수학"]])
        sub = self.con.execute("SELECT name, got FROM mock_subareas WHERE uid=? AND area='영어' ORDER BY seq", (uid,)).fetchall()
        self.assertEqual(sub, [(r["name"], r["got"]) for r in st["subareas"]["영어"]])

    def test_conflicts_and_problems_are_held(self):
        store.import_pdf(self.con, FIX / "tongjipyo_sample.pdf")
        # 같은 시험·같은 학생이지만 값이 다른 파일(2·3번은 검산 실패까지)
        rep = store.import_pdf(self.con, FIX / "tongjipyo_broken.pdf")
        held = dict(rep["held"])
        self.assertEqual(rep["saved"], 0)
        self.assertIn("검산", held[2])
        self.assertIn("검산", held[3])
        self.assertIn("다름", held[1])
        rep = store.import_pdf(self.con, FIX / "tongjipyo_broken.pdf", replace=True)
        self.assertEqual(rep["replaced"], 2)                    # 1·4번만 바뀜, 검산 실패는 여전히 보류
        self.assertEqual(self.count("SELECT COUNT(*) FROM mock_sheets"), 6)

    def test_roster_mismatch_is_held(self):
        self.con.execute("UPDATE enrollments SET name='다른이름' WHERE school_year=2026 AND hakbun='2104'")
        self.con.execute("DELETE FROM enrollments WHERE school_year=2026 AND hakbun='2105'")
        rep = store.import_pdf(self.con, FIX / "tongjipyo_sample.pdf")
        held = dict(rep["held"])
        self.assertEqual(rep["saved"], 4)
        self.assertIn("이름", held[4])
        self.assertIn("명부에", held[5])


if __name__ == "__main__":
    unittest.main()
