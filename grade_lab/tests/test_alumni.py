"""선배 대입 기록 넣기·요약 검증. 학교 시트(통합_master)와 같은 열 모양의 가짜 자료를 만든다. 이름은 모두 가짜."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import alumni  # noqa: E402
import overview_html  # noqa: E402
import store  # noqa: E402
import uploads  # noqa: E402

HEAD = ["학생ID", "졸업연도", "반", "번호", "이름", "농어촌", "내신등급", "표점합", "백분위합", "국어표점", "수학표점", "탐1표점", "탐2표점",
        "국어백분위", "수학백분위", "탐1백분위", "탐2백분위", "국어등급", "수학등급", "영어등급", "한국사등급", "탐1등급", "탐2등급",
        "수학선택", "탐구계열", "시기", "구분", "대학", "학과", "전형", "결과", "비고", "대학_표준", "전형유형", "기회균형", "대시보드 표시"]


def row(sid, year, name, naesin, univ, major, track, result, period="수시", rural=""):
    r = dict.fromkeys(HEAD, "")
    r.update({"학생ID": sid, "졸업연도": year, "반": "1", "번호": "1", "이름": name, "농어촌": rural, "내신등급": naesin,
              "백분위합": "250", "시기": period, "구분": period, "대학": univ, "학과": major, "전형": track, "결과": result,
              "대학_표준": univ, "전형유형": track})
    return [r[h] for h in HEAD]


ROWS = [
    row("2025-1-1", "2025", "가상선배가", "2.1", "부산대", "국어국문학과 | 경북대(학종) 국문", "학생부교과", "최초합격"),
    row("2025-1-1", "2025", "가상선배가", "2.1", "경북대", "국어국문학과", "학종", "불합격"),
    row("2025-1-2", "2025", "가상선배나", "2.4", "부산대", "사학과", "학생부교과", "추가합격"),
    row("2026-2-3", "2026", "가상선배다", "3.6", "부산대", "경영학과", "학생부교과", "불합격"),
    row("2026-2-4", "2026", "가상선배라", "2.2", "서울대학교", "경제학부", "지역균형", "1차합격"),
    row("2026-2-5", "2026", "가상선배마", "1.3", "KAIST", "", "일반", "합격"),
    row("2026-2-6", "2026", "가상선배바", "2.3", "부산교대", "초등교육과", "학종", "합격"),
    row("2026-2-7", "2026", "가상선배사", "2.0", "부산대", "기계공학부", "", "합격", period="정시"),
]


def make_xlsx(path, rows=ROWS):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.title = "메인"
    ws = wb.create_sheet("통합_master")
    ws.append(HEAD)
    for r in rows:
        ws.append(r)
    wb.save(path)


class Alumni(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.x = Path(self.tmp.name) / "univ_master.xlsx"
        make_xlsx(self.x)
        self.db = Path(self.tmp.name) / "t.db"
        self.con = store.connect(self.db)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_outcome(self):
        self.assertEqual([alumni.outcome(x) for x in ("최초합격", "추가합격", "불합격", "1차합격", "합격", "예비 12", "")],
                         ["합격", "합격", "불합격", "1차합격", "합격", "기타", "기타"])

    def test_pane(self):
        self.assertEqual([alumni.pane_of(u) for u in ("서울대학교", "부산대", "부산교대", "KAIST", "한국외국어대학교", "이화여자대학교", "단국대")],
                         ["서울대", "부산대", "교대", "과기원·POSTECH", "한국외대", "이화여대", None])

    def test_pane_branch(self):
        for u in ("고려대(세)", "건국대(글)", "건국대학교(글로컬)", "한국외대(글)", "한양대(에)", "경북대(상)", "부산대(밀)", "홍익대(세)"):
            self.assertIsNone(alumni.pane_of(u), u)
        self.assertEqual([alumni.pane_of(u) for u in ("고려대(계열적합)", "부산대(지역인재)", "경희대(국제)", "건국대학교", "경상대", "국립경상대학교", "한동대", "한국에너지공과대학교", "켄텍", "육군사관학교", "공사")],
                         ["고려대", "부산대", "경희대", "건국대", "경상국립대", "경상국립대", "한동대", "과기원·POSTECH", "과기원·POSTECH", "사관학교", "사관학교"])

    def test_read_drops_names(self):
        self.assertTrue(alumni.is_alumni_workbook(self.x))
        res = alumni.read_xlsx(self.x)
        self.assertEqual(res["sheet"], "통합_master")
        self.assertEqual(len(res["rows"]), 8)
        self.assertEqual(res["people"], 7)
        self.assertEqual(res["rows"][0]["major"], "국어국문학과")          # '|' 뒤 다른 지원은 뺀다
        alumni.save(self.con, res)
        dump = "\n".join(self.con.iterdump())
        for secret in ("가상선배", "2025-1-1", "2026-2-3"):
            self.assertNotIn(secret, dump)                                # 이름·학생ID는 저장하지 않는다

    def test_build(self):
        alumni.save(self.con, alumni.read_xlsx(self.x))
        a = alumni.build(self.con, 2.2)
        self.assertEqual(a["total"], 7)                                   # 정시 1줄은 뺀다
        pnu = {t["track"]: t for t in a["by_pane"]["부산대"]}["학생부교과"]
        self.assertEqual((pnu["n"], pnu["ok"], pnu["ok_med"], pnu["near_n"], pnu["near_ok"]), (3, 2, 2.25, 2, 2))
        near = {(x["univ"], x["track"]) for x in a["near_ok"]}
        self.assertEqual(near, {("부산대", "학생부교과"), ("부산교대", "학종")})   # 2.2 ±0.3 안의 합격
        self.assertIn("교대", a["by_pane"])
        h = overview_html.alumni_card(a["by_pane"]["부산대"], 2.2) + overview_html.alumni_near_html(a)
        self.assertIn("우리 학교 선배 기록", h)
        self.assertIn("2/2", h)
        self.assertNotIn("가상선배", h)

    def test_upload_admin_only_and_replaces(self):
        data = self.x.read_bytes()
        boss = {"id": 1, "is_admin": True, "login": "b"}
        t = {"id": 2, "is_admin": False, "login": "t"}
        r = uploads.handle(self.con, self.db, t, {}, [("univ_master.xlsx", data)])[0]
        self.assertFalse(r["ok"])
        self.assertIn("관리자만", r["problems"][0])
        r = uploads.handle(self.con, self.db, boss, {}, [("univ_master.xlsx", data)])[0]
        self.assertTrue(r["ok"], r)
        self.assertIn("지원 8건", r["summary"])
        make_xlsx(self.x, ROWS[:2])
        uploads.handle(self.con, self.db, boss, {}, [("univ_master.xlsx", self.x.read_bytes())])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM alumni_apps").fetchone()[0], 2)   # 통째로 바뀜


if __name__ == "__main__":
    unittest.main()
