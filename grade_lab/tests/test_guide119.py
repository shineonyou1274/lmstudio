"""전국 대학 자료(대입정보 119): 묶음 파일 읽기, 학교 이름 묶기, 올리기 권한, 화면. 숫자와 전형은 모두 지어낸 것."""
from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
import guide119  # noqa: E402
import store  # noqa: E402
import test_records  # noqa: E402
import uploads  # noqa: E402

FILES = {
    "2-4_정시.md": """## 2. 변화
### 2-9. 다른 표
| 대학 | 내용 |
|---|---|
| 서울대 | 읽지 않는 표 |
### 2-10. 대학별 모집인원 전체(책 표, 책 197~204쪽, PDF 2~9쪽)

| 지역 | 대학 | 2028 합계 | 쪽수 | 비고 |
|---|---|---|---|---|
| 서울 | 서울대 | 11 | 책 198쪽(PDF 3쪽) |  |
| 강원 | 강원대(춘천) | 22 | 책 199쪽 | **굵게** <b>x</b> |
| 강원 | 강원대(삼척) | 33 | 책 199쪽 |  |
| 세종 | 고려대(세종) | 44 | 책 200쪽 |  |
|  | 합계 | 110 | 책 204쪽 |  |
| 서울 | 칸이 모자란 줄 |
""",
    "3-1_기회균형.md": """## 4. 전체
### 4-6. 농어촌학생 특별전형 의치약한수계열 — 책 254~259쪽(PDF 22~27쪽)

**의예 수시** (1행)

| 지역 | 대학 | 인원(명) |
|---|---|---|
| 강원 | 강원대(춘천) | 5 |
""",
    "4-2_4-3_교대_이공계.md": """### KAIST(책 459~460쪽, PDF 3~4쪽)

| 전형 | 인원 |
|---|---|
| 일반 | 7명 |
""",
}


def bundle(path, files=FILES):
    with zipfile.ZipFile(path, "w") as z:
        for n, t in files.items():
            z.writestr("단원별/" + n, t)
    return path


class Guide(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.db = self.dir / "t.db"
        self.con = store.connect(self.db)
        self.addCleanup(self.con.close)

    def test_names(self):
        for a, b in {"강원대(춘천)": "강원대", "충북대(청주) 약학과": "충북대", "이화여대 약학": "이화여대", "고려대(세종)": "고려대 세종캠퍼스",
                     "한양대(ERICA)": "한양대 ERICA", "한양대 ERICA": "한양대 ERICA", "단국대 천안캠퍼스": "단국대", "한국외국어대(글로벌)": "한국외대"}.items():
            self.assertEqual(guide119.base(a), b)
        self.assertEqual(guide119.area_of("전남 광주"), "호남")
        self.assertEqual(guide119.area_of("경기 광주"), "경기·인천")

    def test_list(self):
        us = guide119.univs()
        self.assertGreater(len(us), 190)
        self.assertEqual(len({n for n, _, _ in us}), len(us))
        self.assertTrue(all(a and set(a) <= set(guide119.AREAS) for _, a, _ in us))
        self.assertTrue(all(guide119.base(n) == n for n, _, _ in us))
        tab = {n: p for n, _, p in us}
        self.assertEqual((tab["서울대"], tab["KAIST"], tab["진주교대"], tab["한국기술교육대"], tab["고려대 세종캠퍼스"]), ("서울대", "과기원·POSTECH", "교대", None, None))
        import admissions
        self.assertEqual({p for p in tab.values() if p}, set(admissions.UNIVS) - {"사관학교"})     # 자세한 탭마다 119 단추가 있다

    def test_read(self):
        res = guide119.read_zip(bundle(self.dir / "b.zip"))
        got = [(r[0], r[2], r[3], r[7]) for r in res["rows"]]
        self.assertEqual(got, [("jeongsi", "서울대", "서울대", "198"), ("jeongsi", "강원대", "강원대(춘천)", "199"), ("jeongsi", "강원대", "강원대(삼척)", "199"),
                               ("jeongsi", "고려대 세종캠퍼스", "고려대(세종)", "200"), ("rural", "강원대", "강원대(춘천)", "254~259"), ("sci", "KAIST", "KAIST", "459~460")])
        self.assertIn("의예 수시", res["rows"][4][1])
        self.assertTrue(any("칸 수가 다름" in p for p in res["problems"]))
        self.assertTrue(any("논술" in p for p in res["problems"]))             # 묶음에 없는 갈래를 알린다

    def test_upload_and_view(self):
        z = bundle(self.dir / "b.zip").read_bytes()
        self.assertIn("아직 자료를 올리지", guide119.part_html(self.con, "강원대"))
        r = uploads.handle(self.con, self.db, {"id": None, "is_admin": 0}, {}, [("b.zip", z)])[0]
        self.assertFalse(r["ok"])
        self.assertEqual(guide119.stat(self.con)["rows"], 0)
        for _ in range(2):                                                      # 다시 올려도 겹치지 않는다
            r = uploads.handle(self.con, self.db, {"id": None, "is_admin": 1}, {}, [("b.zip", z)])[0]
            self.assertTrue(r["ok"], r)
        self.assertEqual(guide119.stat(self.con), {"rows": 6, "univs": 4})
        h = guide119.part_html(self.con, "강원대")
        self.assertIn("강원대(삼척)", h)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", h)
        self.assertNotIn("<b>x</b>", h)
        self.assertNotIn("고려대", h)
        self.assertIn("표에 이 대학이 나오지 않습니다", guide119.part_html(self.con, "창신대"))
        self.assertIsNone(guide119.part_html(self.con, "없는대<script>"))
        self.assertIn("강원대(춘천)", guide119.view(self.con, {"sec": "jeongsi"}))
        self.assertNotIn("<script>alert", guide119.view(self.con, {"u": "<script>alert(1)</script>"}))
        self.assertIn("수능 최저, 교과 점수 계산이 아직 없습니다", guide119.full_html(self.con, "강원대"))
        self.assertIn("대학 알아 두기", guide119.full_html(self.con, "동아대"))

    def test_other_zip(self):
        p = self.dir / "x.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("a.txt", "x")
        for data in (p.read_bytes(), b"not a zip"):
            r = uploads.handle(self.con, self.db, {"id": None, "is_admin": 1}, {}, [("x.zip", data)])[0]
            self.assertFalse(r["ok"])
            self.assertIn("묶음 파일이 아닙니다", r["problems"][0])


class Web(unittest.TestCase):
    setUpClass, tearDownClass = classmethod(test_records.Server.setUpClass.__func__), classmethod(test_records.Server.tearDownClass.__func__)
    raw, login_as = classmethod(test_records.Server.raw.__func__), classmethod(test_records.Server.login_as.__func__)
    post, get, count = test_records.Server.post, test_records.Server.get, test_records.Server.count

    def test_pages(self):
        h = self.get(self.hr, f"/student?uid={self.uid}")[1]
        self.assertIn("전국 대학", h)
        self.assertIn("data-u='창신대'", h)
        self.assertIn("대학 자료", self.get(self.math, "/univ")[1])
        st, h = self.get(self.math, "/univ/part?full=1&u=" + quote("창신대"))[:2]
        self.assertEqual(st, 200)
        self.assertIn("창신대", h)
        self.assertNotIn("<html", h)
        self.assertEqual(self.get(self.math, "/univ/part?u=" + quote("없는대"))[0], 404)
        self.assertNotIn("창신대", self.get(None, "/univ/part?u=" + quote("창신대"))[1])


if __name__ == "__main__":
    unittest.main()
