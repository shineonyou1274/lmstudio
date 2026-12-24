"""새 버전 받기(업데이트). 관리자 화면의 버튼이나 '0_업데이트.bat'으로 실행한다.

하는 일
1. GitHub에서 프로그램 압축 파일을 받는다(학생 자료는 아무것도 보내지 않는다. 받기만 한다).
2. 압축 파일에 적힌 버전(커밋 번호)이 지금과 같으면 아무것도 하지 않는다.
3. 임시 폴더에 풀고, 파이썬 파일이 모두 문법에 맞는지 먼저 확인한다(깨진 파일이면 바꾸지 않는다).
4. 바뀐 파일만 프로그램 폴더에 덮어쓴다. 지난 프로그램은 '프로그램_백업' 폴더에 한 벌 남긴다.
   성적 자료(C:\\ai-lab\\성적자료)와 연습용 자료(local_data)는 건드리지 않는다.
5. 끝나면 프로그램을 껐다 다시 켜야 새 버전이 적용된다.

저장소가 비공개라면: 성적자료 폴더에 'update_token.txt'(GitHub 읽기 전용 열쇠 한 줄)를 두면 그것으로 받는다.
"""
from __future__ import annotations

import io
import os
import py_compile
import shutil
import tempfile
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent                                  # 프로그램 폴더(C:\ai-lab\lmstudio)
# 학교 PC는 '안정 버전' main 가지만 받는다(작업 중인 가지의 변경은 선생님이 확인하고 main으로 옮긴 뒤에야 들어간다)
OWNER, REPO, BRANCH = "shineonyou1274", "lmstudio", "main"
VERSION_FILE = HERE / "VERSION.txt"
KEEP = {"local_data", "올린파일_임시", "__pycache__", ".git"}   # 덮어쓰지 않는 폴더
MAX_ZIP = 60 * 1024 * 1024


def current_version() -> str:
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def _token(data_dir: Path | None):
    for p in [data_dir / "update_token.txt"] if data_dir else []:
        try:
            t = p.read_text(encoding="utf-8").strip()
            if t:
                return t
        except FileNotFoundError:
            pass
    return os.environ.get("GRADE_LAB_UPDATE_TOKEN") or None


def download(data_dir: Path | None = None, opener=urllib.request.urlopen) -> bytes:
    tok = _token(data_dir)
    if tok:
        url = f"https://api.github.com/repos/{OWNER}/{REPO}/zipball/{BRANCH}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}", "User-Agent": "grade-lab-updater"})
    else:
        url = f"https://codeload.github.com/{OWNER}/{REPO}/zip/refs/heads/{BRANCH}"
        req = urllib.request.Request(url, headers={"User-Agent": "grade-lab-updater"})
    try:
        with opener(req, timeout=120) as r:
            data = r.read(MAX_ZIP + 1)
    except Exception as e:  # 네트워크·권한 문제를 한국어로
        code = getattr(e, "code", None)
        if "CERTIFICATE_VERIFY_FAILED" in str(e):
            # 학교 망의 보안 장비가 끼어 있으면 파이썬이 인증서를 확인하지 못한다. 확인을 끄지 않고,
            # 윈도우가 믿는 인증서로 확인하는 윈도우 내려받기 도구(curl.exe)로 다시 받는다.
            data = _download_with_windows(url, tok)
            if data is not None:
                return data
            raise RuntimeError("학교 망의 보안 장비 때문에 새 버전을 받지 못했습니다(인증서 확인 실패). "
                               "새 압축 파일을 받아 프로그램 폴더를 바꿔 주세요. 성적 자료는 그대로 남습니다.") from e
        if code in (401, 403, 404):
            raise RuntimeError("새 버전을 받을 권한이 없습니다. 저장소가 비공개라면 성적자료 폴더에 update_token.txt를 넣어 주세요.") from e
        raise RuntimeError(f"인터넷에서 새 버전을 받지 못했습니다: {e}") from e
    if len(data) > MAX_ZIP:
        raise RuntimeError("받은 파일이 너무 큽니다. 업데이트를 멈췄습니다.")
    return data


def _download_with_windows(url: str, tok: str | None) -> bytes | None:
    """윈도우에 들어 있는 curl.exe로 받는다(윈도우 인증서 저장소로 확인). 없거나 실패하면 None."""
    import subprocess
    exe = shutil.which("curl.exe")
    if not exe:
        return None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        out = Path(tmp) / "new.zip"
        cmd = [exe, "-fsSL", "--max-time", "180", "--max-filesize", str(MAX_ZIP), "-A", "grade-lab-updater", "-o", str(out)]
        if tok:
            cmd += ["-H", f"Authorization: Bearer {tok}"]
        try:
            r = subprocess.run(cmd + [url], capture_output=True, timeout=200)
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode != 0 or not out.exists():
            return None
        data = out.read_bytes()
    if len(data) > MAX_ZIP:
        raise RuntimeError("받은 파일이 너무 큽니다. 업데이트를 멈췄습니다.")
    return data


def _version_of(zf: zipfile.ZipFile) -> str:
    """GitHub 압축 파일의 주석에는 커밋 번호가 들어 있다."""
    c = (zf.comment or b"").decode("ascii", "ignore").strip()
    return c[:40] if c else ""


def apply(data: bytes, root: Path = ROOT, force=False) -> dict:
    """받은 압축 파일을 적용한다. 결과: {status: 'same'|'updated', version, changed: [...]}"""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:      # 학교 망 로그인 화면이 대신 온 경우 등
        raise RuntimeError("받은 것이 프로그램 압축 파일이 아닙니다. 인터넷 로그인 화면이 떠 있지 않은지 확인하고 다시 해 주세요.") from e
    ver = _version_of(zf)
    if ver and ver == current_version_at(root) and not force:
        return {"status": "same", "version": ver, "changed": []}
    names = zf.namelist()
    if not names:
        raise RuntimeError("받은 압축 파일이 비어 있습니다. 업데이트를 멈췄습니다.")
    top = names[0].split("/")[0] + "/"
    if not all(n.startswith(top) for n in names) or top + "grade_lab/app.py" not in names:
        raise RuntimeError("받은 파일이 성적 상담실 프로그램이 아닙니다. 업데이트를 멈췄습니다.")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for n in names:
            rel = n[len(top):]
            if not rel or n.endswith("/"):
                continue
            dst = tmp / rel
            # '..', 절대 경로, 윈도 드라이브(C:x) 등으로 임시 폴더 밖에 쓰지 못하게
            if ".." in Path(rel).parts or Path(rel).is_absolute() or ":" in rel or "\\" in rel \
                    or not dst.resolve().is_relative_to(tmp.resolve()):
                raise RuntimeError("받은 파일에 이상한 경로가 있어 멈췄습니다.")
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(zf.read(n))
        # 파이썬 파일이 모두 문법에 맞는지 먼저 확인
        for p in tmp.rglob("*.py"):
            try:
                py_compile.compile(str(p), doraise=True, cfile=str(p) + "c.tmp")
            except py_compile.PyCompileError as e:
                raise RuntimeError(f"새 버전의 {p.name} 파일에 문제가 있어 바꾸지 않았습니다. 지금 버전을 그대로 씁니다.") from e
            finally:
                Path(str(p) + "c.tmp").unlink(missing_ok=True)
        changed = []
        for p in sorted(tmp.rglob("*")):
            if p.is_dir():
                continue
            rel = p.relative_to(tmp)
            if rel.parts[0] in KEEP or any(part in KEEP for part in rel.parts):
                continue
            cur = root / rel
            new = p.read_bytes()
            if cur.exists() and cur.read_bytes() == new:
                continue
            changed.append(rel.as_posix())   # 윈도에서도 '/'로 적는다
        if not changed and not force:
            (root / "grade_lab" / "VERSION.txt").write_text(ver, encoding="utf-8")
            return {"status": "same", "version": ver, "changed": []}
        backup = root / "프로그램_백업"
        try:
            if backup.exists():
                shutil.rmtree(backup)
            for rel in changed:
                cur = root / rel
                if cur.exists():
                    b = backup / rel
                    b.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(cur, b)
        except OSError as e:
            raise RuntimeError(f"지난 프로그램을 '프로그램_백업' 폴더에 남기지 못해 바꾸지 않았습니다. 그 폴더를 열어 둔 창을 닫고 다시 해 주세요: {e}") from e
        done = []
        try:
            for rel in changed:
                cur = root / rel
                cur.parent.mkdir(parents=True, exist_ok=True)
                # 옆에 다 써 놓고 한 번에 바꿔 끼운다(쓰다가 멈춰도 반쪽 파일이 남지 않게)
                part = cur.with_name(cur.name + ".새파일")
                try:
                    shutil.copyfile(tmp / rel, part)
                    os.replace(part, cur)
                finally:
                    part.unlink(missing_ok=True)
                done.append(rel)
        except OSError as e:
            # 중간에 실패하면 바꾼 파일을 되돌린다(옛 파일과 새 파일이 섞이지 않게)
            for rel in done:
                b = backup / rel
                if b.exists():
                    shutil.copy2(b, root / rel)
                else:
                    (root / rel).unlink(missing_ok=True)
            raise RuntimeError(f"파일을 바꾸다 멈춰서 원래대로 되돌렸습니다: {e}") from e
    (root / "grade_lab" / "VERSION.txt").write_text(ver, encoding="utf-8")
    with (root / "grade_lab" / "update_log.txt").open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M} {ver[:7]} 파일 {len(changed)}개 바꿈\n")
    return {"status": "updated", "version": ver, "changed": changed}


def current_version_at(root: Path) -> str:
    try:
        return (root / "grade_lab" / "VERSION.txt").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def run(data_dir: Path | None = None) -> dict:
    return apply(download(data_dir))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(HERE))
    import store
    print("새 버전을 확인합니다…")
    try:
        rep = run(store.DEFAULT_DB.parent)
    except RuntimeError as e:
        print(e)
        sys.exit(1)
    if rep["status"] == "same":
        print(f"이미 최신 버전입니다. ({rep['version'][:7] or '버전 정보 없음'})")
    else:
        print(f"새 버전({rep['version'][:7]})으로 바꿨습니다. 바뀐 파일 {len(rep['changed'])}개.")
        print("성적 상담실 창이 열려 있으면 닫고 다시 켜 주세요.")
