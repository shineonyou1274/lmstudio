"""성적 자료 백업 검증. 실행:  python -m unittest discover -s grade_lab/tests -v  (자료는 모두 가짜)"""
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import backup  # noqa: E402
import store  # noqa: E402


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        self.db = self.root / "성적자료" / "school.db"
        self.db.parent.mkdir()
        con = store.connect(self.db)
        con.execute("INSERT INTO students (uid, name, entry_year, created_at) VALUES ('2025-0001', '가상학생', 2025, 'x')")
        con.commit()
        self.con = con          # 프로그램이 켜져 있는 것처럼 연결을 열어 둔다

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_daily_once_and_readable(self):
        day = datetime(2026, 12, 18, 9, 0)
        rep = backup.backup(self.db, now=day)
        made = rep["made"]
        self.assertEqual(made.name, "school_2026-12-18.db")
        self.assertEqual(made.parent, self.db.parent / "백업")
        n = sqlite3.connect(made).execute("SELECT COUNT(*) FROM students").fetchone()[0]
        self.assertEqual(n, 1)
        again = backup.backup(self.db, now=day.replace(hour=15))
        self.assertTrue(again["skipped"])
        self.assertIsNone(again["made"])
        forced = backup.backup(self.db, now=day.replace(hour=15), force=True)
        self.assertEqual(forced["made"].name, "school_2026-12-18_150000.db")

    def test_keeps_latest_30(self):
        start = datetime(2026, 1, 1, 9)
        for i in range(35):
            backup.backup(self.db, now=start + timedelta(days=i))
        names = sorted(p.name for p in (self.db.parent / "백업").glob("school_*.db"))
        self.assertEqual(len(names), 30)
        self.assertEqual(names[0], "school_2026-01-06.db")
        self.assertEqual(names[-1], "school_2026-02-04.db")

    def test_extra_copy_and_missing_drive(self):
        usb = self.root / "usb"
        usb.mkdir()
        (self.db.parent / backup.EXTRA_FILE).write_text(f"# USB\n{usb}\n", encoding="utf-8")
        rep = backup.backup(self.db, now=datetime(2026, 12, 18))
        self.assertEqual(rep["extra"], usb / backup.EXTRA_SUB / "school_2026-12-18.db")
        self.assertTrue(rep["extra"].exists())
        (self.db.parent / backup.EXTRA_FILE).write_text(str(self.root / "없는곳"), encoding="utf-8")
        rep = backup.backup(self.db, now=datetime(2026, 12, 19))
        self.assertIsNotNone(rep["made"])           # 집 PC 쪽 백업은 그대로 만든다
        self.assertIn("연결되어 있지 않아", rep["extra_problem"])

    def test_daily_never_raises(self):
        self.assertIsNone(backup.daily(self.root / "없음" / "school.db"))


if __name__ == "__main__":
    unittest.main()
