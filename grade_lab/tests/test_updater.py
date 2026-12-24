"""업데이트 검증: 가짜 압축 파일로 바꾸기·되돌림 자료·안전장치를 본다. 실행:  python -m unittest discover -s grade_lab/tests -v"""
import io
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import updater  # noqa: E402

SHA = "a" * 40


def make_zip(files, sha=SHA, top="lmstudio-branch/"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(top, "")
        for name, text in files.items():
            z.writestr(top + name, text)
        z.comment = sha.encode()
    return buf.getvalue()


BASE = {"grade_lab/app.py": "print('v2')\n", "grade_lab/store.py": "X = 1\n", "1_처음_한번_설치.bat": "@echo off\n"}


class Update(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        (self.root / "grade_lab" / "local_data").mkdir(parents=True)
        # write_bytes: 윈도에서 write_text는 줄바꿈을 \r\n으로 바꿔 '바뀐 파일'로 잘못 잡힌다
        (self.root / "grade_lab" / "app.py").write_bytes(b"print('v1')\n")
        (self.root / "grade_lab" / "store.py").write_bytes(b"X = 1\n")
        (self.root / "grade_lab" / "local_data" / "demo.db").write_bytes(b"keep me")

    def tearDown(self):
        self.tmp.cleanup()

    def test_school_network_certificate_falls_back_to_windows_tool(self):
        def refuse(req, timeout=0):
            raise urllib.error.URLError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")
        with mock.patch.object(updater, "_download_with_windows", return_value=b"zip") as w:
            self.assertEqual(updater.download(opener=refuse), b"zip")
            w.assert_called_once()
        with mock.patch.object(updater, "_download_with_windows", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "보안 장비"):
                updater.download(opener=refuse)

    def test_updates_only_changed_files_and_keeps_backup(self):
        rep = updater.apply(make_zip(dict(BASE, **{"grade_lab/local_data/demo.db": "overwrite?"})), self.root)
        self.assertEqual(rep["status"], "updated")
        self.assertEqual(sorted(rep["changed"]), ["1_처음_한번_설치.bat", "grade_lab/app.py"])
        self.assertEqual((self.root / "grade_lab" / "app.py").read_bytes(), b"print('v2')\n")
        self.assertEqual((self.root / "프로그램_백업" / "grade_lab" / "app.py").read_bytes(), b"print('v1')\n")
        self.assertEqual((self.root / "grade_lab" / "local_data" / "demo.db").read_bytes(), b"keep me")   # 연습 자료는 그대로
        self.assertEqual(updater.current_version_at(self.root), SHA)
        self.assertEqual(updater.apply(make_zip(BASE), self.root)["status"], "same")                        # 같은 버전

    def test_broken_python_is_not_applied(self):
        with self.assertRaises(RuntimeError):
            updater.apply(make_zip(dict(BASE, **{"grade_lab/app.py": "def (:\n"}), sha="b" * 40), self.root)
        self.assertEqual((self.root / "grade_lab" / "app.py").read_bytes(), b"print('v1')\n")

    def test_rejects_other_archives_and_bad_paths(self):
        with self.assertRaises(RuntimeError):
            updater.apply(make_zip({"readme.txt": "x"}), self.root)
        with self.assertRaises(RuntimeError):
            updater.apply(make_zip(dict(BASE, **{"../evil.py": "x = 1\n"})), self.root)
        self.assertFalse((self.root.parent / "evil.py").exists())
        with self.assertRaises(RuntimeError):
            updater.apply(make_zip(dict(BASE, **{"C:evil.py": "x = 1\n"})), self.root)   # 윈도 드라이브 경로

    def test_login_page_instead_of_zip_and_half_written_file(self):
        with self.assertRaises(RuntimeError):
            updater.apply(b"<html>login</html>", self.root)
        real = updater.shutil.copyfile

        def full(src, dst, **k):          # 디스크가 가득 차 쓰다가 멈춘 경우
            if not str(dst).endswith(".새파일"):
                return real(src, dst, **k)
            Path(dst).write_bytes(b"X")
            raise OSError("No space left on device")
        with mock.patch.object(updater.shutil, "copyfile", full), self.assertRaises(RuntimeError):
            updater.apply(make_zip(BASE), self.root)
        self.assertEqual((self.root / "grade_lab" / "app.py").read_bytes(), b"print('v1')\n")
        self.assertEqual(list(self.root.rglob("*.새파일")), [])

    def test_download_errors_are_korean(self):
        def no_access(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
        with self.assertRaises(RuntimeError) as cm:
            updater.download(None, opener=no_access)
        self.assertIn("update_token.txt", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
