"""성적 자료(school.db) 백업. 인터넷으로 보내지 않는다. AI는 쓰지 않는다.

- 백업 파일: 성적자료\\백업\\school_2026-12-18.db  (하루 한 벌, 최근 30일치만 남긴다)
- 성적 상담실을 켤 때와 켜 둔 동안 하루 한 번 저절로 만든다. '11_자료_백업하기.bat'으로 바로 만들 수도 있다.
- 한 벌 더: 성적자료\\백업_복사할_곳.txt 에 USB나 학교 NAS 폴더 경로를 한 줄 적어 두면,
  그 폴더가 연결되어 있을 때 '성적상담실_백업' 폴더를 만들어 같은 파일을 복사한다. 연결이 안 되어 있으면 건너뛴다.
- 프로그램이 켜져 있어도 SQLite 백업 기능으로 복사하므로, 저장 중인 자료가 반쯤 섞인 파일이 생기지 않는다.
  다 만든 뒤 파일 검사(integrity_check)를 통과해야 백업으로 인정한다.

되살리기: 성적 상담실을 끄고, 백업 파일 하나를 성적자료 폴더에 복사해 이름을 school.db 로 바꾼다
(지금 school.db 는 다른 이름으로 바꿔 남겨 둔다). school.db-wal, school.db-shm 파일이 있으면 함께 다른 이름으로 옮긴다.
"""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

KEEP = 30
EXTRA_FILE = "백업_복사할_곳.txt"
EXTRA_SUB = "성적상담실_백업"


def backup_dir(db: Path) -> Path:
    return Path(db).parent / "백업"


def _name(day: str, stamp: str | None = None) -> str:
    return f"school_{day}{'_' + stamp if stamp else ''}.db"


def _prune(folder: Path, keep: int):
    """최근 keep일치를 남긴다. 하루에 여러 벌이면 그날의 가장 새 것만 남긴다(오늘 것은 모두 둔다)."""
    days = {}
    for p in folder.glob("school_*.db"):
        days.setdefault(p.name[7:17], []).append(p)
    order = sorted(days, reverse=True)
    drop = [p for d in order[keep:] for p in days[d]]
    for d in order[1:keep]:
        drop += sorted(days[d], key=lambda p: (p.stat().st_mtime, p.name))[:-1]
    for old in drop:
        try:
            old.unlink()
        except OSError:
            pass


def extra_target(db: Path) -> Path | None:
    """백업_복사할_곳.txt 의 첫 줄(빈 줄·# 줄 제외). 파일이 없으면 None."""
    f = Path(db).parent / EXTRA_FILE
    if not f.exists():
        return None
    raw = f.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:          # 메모장의 예전 한글 형식(ANSI)
        text = raw.decode("cp949", "replace")
    for line in text.splitlines():
        line = line.strip().strip('"')
        if line and not line.startswith("#"):
            return Path(line)
    return None


def backup(db, now: datetime | None = None, keep: int = KEEP, force: bool = False) -> dict:
    """백업 한 벌을 만든다. force=False 이면 오늘 것이 이미 있을 때 건너뛴다.
    돌려주는 값: {made: 경로|None, skipped: bool, extra: 경로|None, extra_problem: 글|None, kept: 개수}"""
    db = Path(db)
    now = now or datetime.now()
    day = now.strftime("%Y-%m-%d")
    folder = backup_dir(db)
    folder.mkdir(parents=True, exist_ok=True)
    today = folder / _name(day)
    rep = {"made": None, "skipped": False, "extra": None, "extra_problem": None, "kept": 0}
    if not db.exists():
        raise FileNotFoundError(f"저장 파일이 없습니다: {db}")
    if today.exists() and not force:
        rep["skipped"] = True
        target = today
    else:
        target = today if not today.exists() else folder / _name(day, now.strftime("%H%M%S"))
        tmp = target.with_suffix(".tmp")
        src = sqlite3.connect(str(db))
        try:
            dst = sqlite3.connect(str(tmp))
            try:
                src.backup(dst)
                ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                dst.close()
        finally:
            src.close()
        if ok != "ok":
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"백업 파일 검사에 실패했습니다: {ok}")
        tmp.replace(target)
        rep["made"] = target
        _prune(folder, keep)
    rep["kept"] = len(list(folder.glob("school_*.db")))

    ext = extra_target(db)
    if ext is not None:
        if not ext.is_dir():
            rep["extra_problem"] = f"{ext} 폴더가 연결되어 있지 않아 한 벌 더 복사하지 못했습니다(USB·NAS 연결 확인)."
        else:
            out = ext / EXTRA_SUB
            try:
                out.mkdir(exist_ok=True)
                dest = out / target.name
                if not dest.exists() or rep["made"]:
                    shutil.copy2(target, dest)
                rep["extra"] = dest
                _prune(out, keep)
            except OSError as e:
                rep["extra_problem"] = f"{out} 에 복사하지 못했습니다: {e}"
    return rep


def daily(db, now: datetime | None = None) -> dict | None:
    """오늘 백업이 없으면 만든다. 실패해도 프로그램은 계속 돈다(None)."""
    try:
        return backup(db, now=now)
    except Exception as e:      # 백업 실패로 성적 상담실이 안 열리면 안 된다
        print(f"자동 백업을 만들지 못했습니다: {e}")
        return None


def report(rep: dict) -> str:
    out = []
    if rep["made"]:
        out.append(f"백업을 만들었습니다: {rep['made']}")
    elif rep["skipped"]:
        out.append("오늘 백업은 이미 있습니다.")
    out.append(f"백업 폴더에 {rep['kept']}벌이 있습니다(최근 {KEEP}일치만 남깁니다).")
    if rep["extra"]:
        out.append(f"한 벌 더 복사했습니다: {rep['extra']}")
    if rep["extra_problem"]:
        out.append(rep["extra_problem"])
    return "\n".join(out)
