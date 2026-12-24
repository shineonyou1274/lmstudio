"""성적 누적 저장소. 선생님 PC 안의 파일 하나(SQLite)에 1~3학년 성적을 쌓는다. AI는 쓰지 않는다.

학번은 해마다 바뀐다(예: 2103 = 2학년 1반 3번). 그래서 학생마다 3년 동안 바뀌지 않는 '고유번호'를 따로 붙이고,
해마다 학년 명부를 넣어 그해 학번과 고유번호를 잇는다.

실행 (선생님 PC, 프로젝트 폴더에서):
  python grade_lab\\store.py roster 2026 명부2026.csv      그해 학년 명부 넣기 (학번, 이름 / 선택: 이전학번)
  python grade_lab\\store.py import 통지표.pdf              모의고사 성적통지표(PDF) 넣기
  python grade_lab\\store.py import 일람표.xlsx             내신 전과목 성적 일람표(엑셀, 지필 회차·학기말) 넣기
  python grade_lab\\store.py import 학생부.pdf             나이스 학교생활기록부 PDF의 교과 성적 넣기(반 PDF 하나에 여러 명도 됨)
  python grade_lab\\store.py import "6월 모의고사 성적(2026).xlsx"   학교 모의고사 성적 시트(시트 이름 'N학년 data') 넣기
  python grade_lab\\store.py link 2026 2103 2025-0007      명부에서 자동으로 못 이은 학생을 직접 잇기
  python grade_lab\\store.py status                        저장된 시험·인원 요약 (이름 없음)
  python grade_lab\\store.py backup                        지금 바로 백업 한 벌 만들기 (성적자료\\백업)
  --db 경로   를 붙이면 다른 저장 파일을 쓴다. 기본: 프로그램 폴더 옆의 성적자료\\school.db

원칙
- 이름만 같다고 자동으로 같은 학생으로 잇지 않는다. 같은 이름이 둘 이상이거나 못 찾으면 '확인 필요'로 남긴다.
- 검산을 통과하지 못했거나 명부와 맞지 않는 쪽은 저장하지 않고 이유를 알려 준다.
- 이미 저장된 학생의 같은 시험 값이 새 파일과 다르면 덮어쓰지 않는다(--replace를 붙여야 바꾼다).
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from naesin import round_half_up
from subjects import canon

HERE = Path(__file__).parent
# 실제 자료는 프로그램 폴더 밖에 둔다. 새 버전으로 프로그램 폴더를 바꿔도 쌓인 성적이 지워지지 않게.
# 예: 프로그램이 C:\ai-lab\lmstudio 이면 자료는 C:\ai-lab\성적자료\school.db
DEFAULT_DB = HERE.parent.parent / "성적자료" / "school.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
  uid TEXT PRIMARY KEY,               -- 고유번호 (입학년도-순번)
  name TEXT NOT NULL,
  entry_year INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS enrollments (
  school_year INTEGER NOT NULL,
  uid TEXT NOT NULL REFERENCES students(uid),
  grade INTEGER NOT NULL, class INTEGER NOT NULL, number INTEGER NOT NULL,
  hakbun TEXT NOT NULL,
  name TEXT NOT NULL,                 -- 그해 명부에 적힌 이름
  PRIMARY KEY (school_year, uid),
  UNIQUE (school_year, grade, class, number)
);
CREATE TABLE IF NOT EXISTS roster_pending (   -- 명부에서 자동으로 잇지 못한 학생
  school_year INTEGER NOT NULL, hakbun TEXT NOT NULL, name TEXT NOT NULL,
  grade INTEGER NOT NULL, class INTEGER NOT NULL, number INTEGER NOT NULL,
  reason TEXT NOT NULL,
  PRIMARY KEY (school_year, hakbun)
);
CREATE TABLE IF NOT EXISTS exams (
  exam_id TEXT PRIMARY KEY,           -- 예: 2026-10-고2-전국연합
  kind TEXT NOT NULL, school_year INTEGER NOT NULL, month INTEGER NOT NULL, grade INTEGER NOT NULL,
  date TEXT, school TEXT
);
CREATE TABLE IF NOT EXISTS imports (
  import_id INTEGER PRIMARY KEY AUTOINCREMENT,
  file_name TEXT NOT NULL, file_hash TEXT NOT NULL, imported_at TEXT NOT NULL,
  exam_id TEXT, n_pages INTEGER, n_saved INTEGER, n_same INTEGER, n_held INTEGER
);
CREATE TABLE IF NOT EXISTS mock_sheets (      -- 학생 한 명의 통지표 한 장
  exam_id TEXT NOT NULL REFERENCES exams(exam_id),
  uid TEXT NOT NULL REFERENCES students(uid),
  grade INTEGER, class INTEGER, number INTEGER,
  record_hash TEXT NOT NULL, import_id INTEGER NOT NULL, pdf_page INTEGER,
  PRIMARY KEY (exam_id, uid)
);
CREATE TABLE IF NOT EXISTS mock_scores (
  exam_id TEXT NOT NULL, uid TEXT NOT NULL, area TEXT NOT NULL,
  max REAL, raw REAL, std REAL, std_range TEXT, class_rank TEXT, school_rank TEXT,
  percentile REAL, grade INTEGER, takers INTEGER, subject_name TEXT,
  PRIMARY KEY (exam_id, uid, area)
);
CREATE TABLE IF NOT EXISTS mock_subareas (
  exam_id TEXT NOT NULL, uid TEXT NOT NULL, area TEXT NOT NULL, seq INTEGER NOT NULL,
  name TEXT NOT NULL, max REAL, got REAL, national REAL,
  PRIMARY KEY (exam_id, uid, area, seq)
);
CREATE TABLE IF NOT EXISTS mock_items (
  exam_id TEXT NOT NULL, uid TEXT NOT NULL, subject TEXT NOT NULL, item_no INTEGER NOT NULL,
  answer TEXT, key TEXT, ok INTEGER, band TEXT,
  PRIMARY KEY (exam_id, uid, subject, item_no)
);
CREATE TABLE IF NOT EXISTS naesin_exams (      -- 내신: 지필 회차 또는 학기말
  nexam_id TEXT PRIMARY KEY,           -- 예: 2026-1-고2-지필2, 2026-1-고2-학기말
  school_year INTEGER NOT NULL, semester INTEGER NOT NULL, grade INTEGER NOT NULL,
  kind TEXT NOT NULL, round INTEGER
);
CREATE TABLE IF NOT EXISTS naesin_scores (
  nexam_id TEXT NOT NULL REFERENCES naesin_exams(nexam_id),
  uid TEXT NOT NULL REFERENCES students(uid),
  subject TEXT NOT NULL, credits INTEGER, score REAL NOT NULL,
  PRIMARY KEY (nexam_id, uid, subject)
);
CREATE TABLE IF NOT EXISTS naesin_dist (        -- 일람표에 있던 그 과목 점수 전체(누구 것인지는 적지 않음). 석차등급을 맞게 내려고 둔다
  nexam_id TEXT NOT NULL, subject TEXT NOT NULL, scores TEXT NOT NULL,
  PRIMARY KEY (nexam_id, subject)
);
CREATE TABLE IF NOT EXISTS naesin_expect (      -- 학기말 원점수가 정수뿐인 자료(리로스쿨)에 적힌 예상등급. 소수 점수가 있는 일람표를 넣으면 지운다
  nexam_id TEXT NOT NULL, uid TEXT NOT NULL REFERENCES students(uid), subject TEXT NOT NULL, grade INTEGER NOT NULL,
  PRIMARY KEY (nexam_id, uid, subject)
);
CREATE TABLE IF NOT EXISTS roster_left (        -- 새 명부에 없어 자리를 비운 학생(전출 등). 성적은 지우지 않는다
  school_year INTEGER NOT NULL, uid TEXT NOT NULL, grade INTEGER, class INTEGER, number INTEGER, hakbun TEXT, name TEXT, at TEXT,
  PRIMARY KEY (school_year, uid)
);
CREATE TABLE IF NOT EXISTS naesin_official (    -- 학생부(나이스) 교과학습발달상황의 학기 성적. 계산값보다 먼저 쓴다
  uid TEXT NOT NULL REFERENCES students(uid),
  school_year INTEGER NOT NULL, grade INTEGER NOT NULL, semester INTEGER NOT NULL,
  subject TEXT NOT NULL, kind TEXT NOT NULL, area TEXT, credits INTEGER,
  raw REAL, avg REAL, std REAL, achievement TEXT, dist TEXT, rank_grade INTEGER, takers INTEGER,
  import_id INTEGER NOT NULL,
  PRIMARY KEY (uid, school_year, semester, subject)
);
CREATE TABLE IF NOT EXISTS mock_supplement (
  exam_id TEXT NOT NULL, uid TEXT NOT NULL, subject TEXT NOT NULL, item_nos TEXT NOT NULL,
  PRIMARY KEY (exam_id, uid, subject)
);
"""

INQUIRY_OF = {"사회": "사회탐구", "과학": "과학탐구"}


def connect(db_path=DEFAULT_DB) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 30000")   # 여러 선생님이 동시에 저장할 때 잠깐 기다린다
    con.execute("PRAGMA journal_mode = WAL")    # 읽는 사람과 저장하는 사람이 서로 막지 않게
    con.executescript(SCHEMA)
    import accounts  # 선생님 계정·맡은 일·열람 기록 표
    import records  # 담임·교과 의견, 상담 기록 표
    accounts.ensure(con)
    records.ensure(con)
    return con


def norm_name(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


# ---------- 학번 ----------

def parse_hakbun(h: str) -> tuple[int, int, int]:
    """'2103' → (2, 1, 3), '21003'·'21203' 같은 5자리 → (2, 10, 3)·(2, 12, 3). 끝 두 자리가 번호."""
    h = str(h).strip()
    if not re.fullmatch(r"\d{4,5}", h):
        raise ValueError(f"학번 형식을 알 수 없음: {h!r} (4~5자리 숫자)")
    return int(h[0]), int(h[1:-2]), int(h[-2:])


# ---------- 명부 ----------

def read_roster_csv(path) -> list[dict]:
    """열: 학번, 이름 (선택: 이전학번). 엑셀에서 저장한 CSV(UTF-8 또는 CP949)를 읽는다."""
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("명부 파일의 글자 인코딩을 알 수 없음 (UTF-8 또는 CP949로 저장)")
    rows = []
    for r in csv.DictReader(text.splitlines()):
        r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        if not r.get("학번") and r.get("학년") and r.get("반") and r.get("번호"):
            # 나이스 명렬표처럼 학년·반·번호가 따로 있으면 학번을 만든다(3학년 1반 5번 → 3105, 10반 이상은 5자리)
            try:
                r["학번"] = f"{int(r['학년'])}{int(r['반'])}{int(r['번호']):02d}"
            except ValueError:
                continue
        if not r.get("학번"):
            continue
        if not (r.get("이름") or r.get("성명")):
            raise ValueError(f"학번 {r['학번']} 줄에 이름이 없습니다. 이름을 채운 뒤 다시 올려 주세요")
        rows.append({"hakbun": r["학번"], "name": r.get("이름") or r.get("성명", ""),
                     "prev_hakbun": r.get("이전학번", "")})
    return rows


def _next_uid(con, entry_year: int) -> str:
    n = con.execute("SELECT COUNT(*) FROM students WHERE entry_year = ?", (entry_year,)).fetchone()[0]
    while True:
        n += 1
        uid = f"{entry_year}-{n:04d}"
        if not con.execute("SELECT 1 FROM students WHERE uid = ?", (uid,)).fetchone():
            return uid


def _enroll(con, year, uid, g, c, n, hakbun, name):
    con.execute("INSERT INTO enrollments VALUES (?,?,?,?,?,?,?)", (year, uid, g, c, n, hakbun, name))
    con.execute("DELETE FROM roster_pending WHERE school_year = ? AND hakbun = ?", (year, hakbun))


def _roster_exists(con, year, grade) -> bool:
    return con.execute("SELECT 1 FROM enrollments WHERE school_year=? AND grade=? LIMIT 1", (year, grade)).fetchone() is not None


def _candidates(con, other_year, other_grade, name, year) -> list[str]:
    """다른 해 명부에서 이름이 같고, 아직 올해 명부에 이어지지 않은 학생."""
    taken = {u for (u,) in con.execute("SELECT uid FROM enrollments WHERE school_year=?", (year,)).fetchall()}
    return [u for (u, nm) in con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=?",
                                         (other_year, other_grade)).fetchall()
            if norm_name(nm) == name and u not in taken]


FULL_ROSTER = 0.8     # 새 명부가 이미 등록된 학생의 이 비율 이상을 담고 있으면 '그 학년 전체 명부'로 본다


def _same_name_now(con, year, g, name):
    """올해 그 학년에 이미 등록된 같은 이름 [(uid, 반, 번호)]."""
    return [(u, c, n) for u, c, n, nm in con.execute(
        "SELECT uid, class, number, name FROM enrollments WHERE school_year=? AND grade=?", (year, g)).fetchall() if norm_name(nm) == name]


def _move_seats(con, year, rows, rep):
    """학기 중에 반·번호가 바뀐 전체 명부를 다시 넣은 경우: 이름이 하나뿐인 학생은 같은 학생으로 보고 자리만 옮긴다.
    옮길 자리에 새 명부에 없는 학생(전출 등)이 있으면 그 자리를 비운다(roster_left에 남기고 성적은 그대로)."""
    by_grade = {}
    for r in rows:
        g, c, n = parse_hakbun(r["hakbun"])
        by_grade.setdefault(g, []).append((c, n, norm_name(r["name"]), r["hakbun"]))
    for g, rs in by_grade.items():
        now = {u: (c, n, norm_name(nm), hb, nm) for u, c, n, hb, nm in con.execute(
            "SELECT uid, class, number, hakbun, name FROM enrollments WHERE school_year=? AND grade=?", (year, g))}
        names_new = Counter(nm for _, _, nm, _ in rs)
        names_now = Counter(v[2] for v in now.values())
        if not now or sum(1 for v in now.values() if v[2] in names_new) < FULL_ROSTER * len(now):
            continue
        uid_of = {v[2]: u for u, v in now.items() if names_now[v[2]] == 1}
        moves = {uid_of[nm]: (c, n, hb) for c, n, nm, hb in rs
                 if names_new[nm] == 1 and nm in uid_of and now[uid_of[nm]][:2] != (c, n)}
        gone = {u for u, v in now.items() if v[2] not in names_new}
        while True:       # 자리에 남아 있는 다른 학생(같은 이름이 여럿이라 못 옮긴 학생)과 부딪히는 것은 뺀다
            stay = {v[:2] for u, v in now.items() if u not in moves and u not in gone}
            bad = [u for u, (c, n, _) in moves.items() if (c, n) in stay]
            if not bad:
                break
            for u in bad:
                del moves[u]
        want = {(c, n) for c, n, _ in moves.values()}      # 옮겨 올 학생이 있는 자리만 비운다(이름만 고친 경우는 건드리지 않음)
        for u in gone:
            c, n, _, hb, nm = now[u]
            if (c, n) in want:
                con.execute("INSERT OR REPLACE INTO roster_left VALUES (?,?,?,?,?,?,?,?)",
                            (year, u, g, c, n, hb, nm, datetime.now().isoformat(timespec="seconds")))
                con.execute("DELETE FROM enrollments WHERE school_year=? AND uid=?", (year, u))
                rep["left"].append((hb, nm))
        for u in moves:
            con.execute("DELETE FROM enrollments WHERE school_year=? AND uid=?", (year, u))
        for u, (c, n, hb) in moves.items():
            _enroll(con, year, u, g, c, n, hb, now[u][4])
            rep["moved"].append((now[u][3], hb, now[u][4]))


def import_roster(con, year: int, rows: list[dict], commit=True) -> dict:
    """그해 명부를 넣는다. 같은 명부를 다시 넣어도 결과가 같다."""
    rep = {"new": 0, "linked": 0, "already": 0, "pending": [], "moved": [], "left": []}
    _move_seats(con, year, rows, rep)
    seats = {parse_hakbun(r["hakbun"]) for r in rows}
    for r in rows:
        g, c, n = parse_hakbun(r["hakbun"])
        name = norm_name(r["name"])
        have = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?", (year, g, c, n)).fetchone()
        if have:
            if norm_name(have[1]) != name:
                why = f"이 번호에 '{have[1]}'(으)로 등록되어 있음 → 이름이 잘못 적혔던 같은 학생이면 '이름 고치기'"
                con.execute("INSERT OR REPLACE INTO roster_pending VALUES (?,?,?,?,?,?,?)", (year, r["hakbun"], name, g, c, n, why))
                rep["pending"].append((r["hakbun"], name, why))
            else:
                rep["already"] += 1
                con.execute("DELETE FROM roster_pending WHERE school_year=? AND hakbun=?", (year, r["hakbun"]))
            continue
        uid, why, created = None, None, False
        # 같은 이름이 올해 이 학년의 다른 자리에 있고, 그 자리가 이번 명부에 없으면 번호·반이 바뀐 같은 학생일 수 있다
        moved = [x for x in _same_name_now(con, year, g, name) if (g, x[1], x[2]) not in seats]
        if moved and not r.get("prev_hakbun"):
            why = f"올해 {moved[0][1]}반 {moved[0][2]}번에 같은 이름이 있음 → 번호·반이 바뀐 학생이면 그 학생과 잇기, 다른 학생이면 새로 등록"
        elif r.get("prev_hakbun"):
            try:
                pg, pc, pn = parse_hakbun(r["prev_hakbun"])
            except ValueError:
                pg = pc = pn = None
            prev = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?",
                               (year - 1, pg, pc, pn)).fetchone()
            if not prev:
                why = f"이전학번 {r['prev_hakbun']}이 작년 명부에 없음"
            elif norm_name(prev[1]) != name:
                why = f"이전학번 {r['prev_hakbun']}의 이름이 다름"
            elif con.execute("SELECT 1 FROM enrollments WHERE school_year=? AND uid=?", (year, prev[0])).fetchone():
                why = f"이전학번 {r['prev_hakbun']} 학생은 올해 명부의 다른 학번과 이미 이어져 있음"
            else:
                uid = prev[0]
        else:
            # 앞뒤 해 명부와 이름으로 잇는다. 어느 학년부터, 어떤 순서로 넣어도 된다.
            #  - 작년(한 학년 아래) 명부가 있으면 거기서 찾는다.
            #  - 작년 명부가 없거나 거기서 못 찾았고 내년(한 학년 위) 명부가 있으면 거기서 찾는다(나중에 지난 명부를 넣는 경우).
            #  - 앞뒤 명부가 모두 없으면 이 학년부터 시작하는 학생으로 새로 등록한다.
            # 같은 이름이 둘 이상이면 자동으로 잇지 않는다.
            same_now = sum(1 for x in rows if norm_name(x["name"]) == name and parse_hakbun(x["hakbun"])[0] == g)
            prev_exists = g > 1 and _roster_exists(con, year - 1, g - 1)
            next_exists = _roster_exists(con, year + 1, g + 1)
            prev_c = _candidates(con, year - 1, g - 1, name, year) if prev_exists else []
            next_c = _candidates(con, year + 1, g + 1, name, year) if next_exists else []
            if (prev_c or next_c) and same_now > 1:
                why = "같은 이름이 여러 명 → 이전학번 열을 채우거나 '관리자 → 명부 확인'에서 잇기"
            elif len(prev_c) == 1:
                uid = prev_c[0]
            elif len(prev_c) > 1:
                why = "작년 명부에 같은 이름이 여러 명 → 이전학번 열을 채우거나 '관리자 → 명부 확인'에서 잇기"
            elif len(next_c) == 1:
                uid = next_c[0]
            elif len(next_c) > 1:
                why = "다음 해 명부에 같은 이름이 여러 명 → '관리자 → 명부 확인'에서 잇기"
            elif prev_exists:
                why = "작년 명부에서 같은 이름을 찾지 못함 (전입생이면 '관리자 → 명부 확인'에서 새로 등록)"
            else:
                entry = year - (g - 1)
                uid = _next_uid(con, entry)
                con.execute("INSERT INTO students VALUES (?,?,?,?)", (uid, name, entry, datetime.now().isoformat(timespec="seconds")))
                rep["new"] += 1
                created = True
        if uid:
            if not created:
                rep["linked"] += 1
            _enroll(con, year, uid, g, c, n, r["hakbun"], name)
        else:
            con.execute("INSERT OR REPLACE INTO roster_pending VALUES (?,?,?,?,?,?,?)", (year, r["hakbun"], name, g, c, n, why))
            rep["pending"].append((r["hakbun"], name, why))
    if commit:
        con.commit()
    return rep


def import_history(con, year: int, students: list[dict]) -> dict:
    """나이스 학년이력(hakjeok.read_pdf)으로 명부를 넣는다. 지난 학년의 반·번호가 적혀 있어 이름이 아니라 자리로 잇고, 지난 학년도 명부도 함께 채운다.
    돌려주는 값: import_roster와 같고 past(지난 학년도에 채운 자리 수)가 더 있다."""
    rep = {"new": 0, "linked": 0, "already": 0, "pending": [], "moved": [], "left": [], "past": 0}
    stamp = datetime.now().isoformat(timespec="seconds")

    def seat(y, g, c, n):
        return con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?", (y, g, c, n)).fetchone()

    def at(y, uid):
        return con.execute("SELECT grade, class, number, hakbun, name FROM enrollments WHERE school_year=? AND uid=?", (y, uid)).fetchone()

    def hold(s, why):
        con.execute("INSERT OR REPLACE INTO roster_pending VALUES (?,?,?,?,?,?,?)", (year, s["hb"], s["name"], s["grade"], s["class"], s["number"], why))
        rep["pending"].append((s["hb"], s["name"], why))

    ready = []
    for s in students:
        s = dict(s, name=norm_name(s["name"]), hb=f"{s['grade']}{s['class']}{s['number']:02d}")
        cohort = year - s["grade"]
        # 1) 지난 학년 자리(학년 중에 반을 옮겼으면 옮기기 전 자리도)에 같은 이름이 있으면 그 학생
        past = {}
        for g, c, n in s["history"]:
            if g < s["grade"]:
                past[(cohort + g, g)] = (c, n)        # 그 학년의 마지막 자리
        aka = {s["name"], *map(norm_name, (s.get("names") or {}).values())}      # 개명한 학생은 예전 이름으로도 찾는다
        found = {r[0] for g, c, n in s["history"] if g < s["grade"] for r in [seat(cohort + g, g, c, n)] if r and norm_name(r[1]) in aka}
        here = seat(year, s["grade"], s["class"], s["number"])
        if here and norm_name(here[1]) in aka:
            found.add(here[0])
        if not found:           # 학년 중에 자리를 비웠던 학생이 다른 반으로 돌아온 경우
            found = {u for u, g, c, n, nm in con.execute("SELECT uid, grade, class, number, name FROM roster_left WHERE school_year=?", (year,))
                     if norm_name(nm) in aka and (g, c, n) in s["history"] and not at(year, u)}
        if len(found) > 1:
            hold(s, "학년마다 서로 다른 학생으로 저장되어 있음 → 같은 학생인지 확인")
            continue
        ready.append(dict(s, uid=next(iter(found), None), past=past, cohort=cohort))
    mine = {s["uid"] for s in ready if s["uid"]}
    # 2) 자리로 못 찾았는데 같은 학년에 같은 이름이 이미 있으면 짐작하지 않고 확인을 받는다
    todo, taken = [], set()
    names = Counter((s["cohort"], s["name"]) for s in ready)
    for s in ready:
        if not s["uid"]:
            twin = [u for u, nm in con.execute("SELECT uid, name FROM enrollments WHERE school_year - grade = ? UNION "
                                               "SELECT uid, name FROM roster_left WHERE school_year - grade = ?", (s["cohort"], s["cohort"]))
                    if norm_name(nm) == s["name"] and u not in mine]
            # 같은 이름이 이 파일에도, 저장된 같은 학년에도 한 명뿐이고 그 학생이 이 파일이 채울 학년도에 자리가 없으면
            # (다음 학년도 명부를 먼저 넣은 경우) 같은 학생으로 잇는다. 명부를 이름으로 잇는 import_roster와 같은 기준이다.
            years = {year, *(y for y, _ in s["past"])}
            if (len(set(twin)) == 1 and names[(s["cohort"], s["name"])] == 1 and twin[0] not in taken
                    and not any(at(y, twin[0]) for y in years)
                    and con.execute("SELECT 1 FROM enrollments WHERE uid=? AND school_year>?", (twin[0], year)).fetchone()
                    and not con.execute("SELECT 1 FROM roster_left WHERE uid=?", (twin[0],)).fetchone()):
                s["uid"] = twin[0]
                taken.add(twin[0])
            elif twin:
                hold(s, "같은 학년에 같은 이름이 다른 자리로 저장되어 있음 → 같은 학생이면 잇고, 다른 학생이면 새로 등록한 뒤 다시 올리기")
                continue
        todo.append(s)
    # 3) 올해 자리가 바뀐 학생은 모두 비우고 나서 새 자리에 앉힌다(서로 자리를 바꿔도 되게)
    old = {}
    for s in todo:
        cur = at(year, s["uid"]) if s["uid"] else None
        if cur and cur[:3] != (s["grade"], s["class"], s["number"]):
            old[s["uid"]] = cur[3]
    for u in old:
        con.execute("DELETE FROM enrollments WHERE school_year=? AND uid=?", (year, u))
    for s in todo:
        here = seat(year, s["grade"], s["class"], s["number"])
        if here and here[0] != s["uid"]:
            if not s["uid"]:
                hold(s, f"이 번호에 '{here[1]}'(으)로 등록되어 있음 → 이름이 잘못 적혔던 같은 학생이면 '이름 고치기'")
                continue
            # 지난해 자리로 이 학생임이 확인되었으니, 자리에 있던 학생은 전출 등으로 떠난 것이다(성적은 지우지 않는다)
            con.execute("INSERT OR REPLACE INTO roster_left VALUES (?,?,?,?,?,?,?,?)",
                        (year, here[0], s["grade"], s["class"], s["number"], s["hb"], here[1], stamp))
            con.execute("DELETE FROM enrollments WHERE school_year=? AND uid=?", (year, here[0]))
            rep["left"].append((s["hb"], here[1]))
            here = None
        if not s["uid"]:
            s["uid"] = _next_uid(con, s["cohort"] + 1)
            con.execute("INSERT INTO students VALUES (?,?,?,?)", (s["uid"], s["name"], s["cohort"] + 1, stamp))
            rep["new"] += 1
        elif here:
            rep["already"] += 1
        elif s["uid"] in old:
            rep["moved"].append((old[s["uid"]], s["hb"], s["name"]))
        else:
            rep["linked"] += 1
        if not here:
            _enroll(con, year, s["uid"], s["grade"], s["class"], s["number"], s["hb"], s["name"])
        con.execute("DELETE FROM roster_pending WHERE school_year=? AND grade=? AND class=? AND number=?", (year, s["grade"], s["class"], s["number"]))
        con.execute("DELETE FROM roster_left WHERE school_year=? AND uid=?", (year, s["uid"]))
        for (y, g), (c, n) in s["past"].items():
            if at(y, s["uid"]):
                continue
            r = seat(y, g, c, n)
            if r:
                rep.setdefault("notes", []).append(f"{s['hb']} {s['name']}: {y}학년도 {g}학년 {c}반 {n}번에 '{r[1]}' 학생이 있어 지난 자리는 넣지 않음")
                continue
            _enroll(con, y, s["uid"], g, c, n, f"{g}{c}{n:02d}", norm_name((s.get("names") or {}).get(g) or s["name"]))
            rep["past"] += 1
    con.commit()
    return rep


def pending(con) -> list[dict]:
    """명부 확인 필요 학생과 이어 줄 후보(한 학년 아래 작년 명부에서 아직 올해 명부에 없는 학생, 같은 이름 먼저)."""
    out = []
    for y, hb, name, g, c, n, why in con.execute(
            "SELECT school_year, hakbun, name, grade, class, number, reason FROM roster_pending ORDER BY school_year DESC, hakbun"):
        cands = []
        if g > 1:
            taken = {u for (u,) in con.execute("SELECT uid FROM enrollments WHERE school_year=?", (y,))}
            cands = [{"uid": u, "name": nm, "hakbun": h} for u, nm, h in con.execute(
                "SELECT uid, name, hakbun FROM enrollments WHERE school_year=? AND grade=? ORDER BY hakbun", (y - 1, g - 1))
                if u not in taken]
            cands.sort(key=lambda x: norm_name(x["name"]) != name)
        cands = [{"uid": u, "name": nm, "hakbun": h, "gone": True} for u, nm, h in con.execute(
            "SELECT uid, name, hakbun FROM roster_left WHERE school_year=? AND grade=?", (y, g)) if norm_name(nm) == name
            and not any(x["uid"] == u for x in cands)] + cands
        cands = [{"uid": u, "name": nm, "hakbun": h, "now": True} for u, nm, h in con.execute(
            "SELECT uid, name, hakbun FROM enrollments WHERE school_year=? AND grade=? ORDER BY hakbun", (y, g))
            if norm_name(nm) == name] + cands
        out.append({"year": y, "hakbun": hb, "name": name, "grade": g, "class": c, "number": n, "why": why,
                    "seat": (con.execute("SELECT name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?", (y, g, c, n)).fetchone() or [None])[0],
                    "cands": cands, "same": sum(1 for x in cands if norm_name(x["name"]) == name)})
    return out


def link(con, year: int, hakbun: str, uid: str | None) -> str:
    """확인 필요로 남은 학생을 직접 잇는다. uid가 'new'면 전입생으로 새 고유번호를 만든다.
    'rename': 그 번호에 있는 학생의 이름을 고친다. 'move:고유번호': 올해 다른 번호에 있는 학생을 이 번호로 옮긴다."""
    move = (uid or "").startswith("move:")
    uid = uid[5:] if move else uid
    row = con.execute("SELECT name, grade, class, number FROM roster_pending WHERE school_year=? AND hakbun=?",
                      (year, hakbun)).fetchone()
    if not row:
        raise ValueError(f"{year}년 확인 필요 목록에 학번 {hakbun}이 없음")
    name, g, c, n = row
    if uid == "rename":
        seat = con.execute("SELECT uid FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?", (year, g, c, n)).fetchone()
        if not seat:
            raise ValueError(f"{g}학년 {c}반 {n}번에 등록된 학생이 없음")
        con.execute("UPDATE enrollments SET name=? WHERE school_year=? AND uid=?", (name, year, seat[0]))
        con.execute("UPDATE students SET name=? WHERE uid=?", (name, seat[0]))
        con.execute("DELETE FROM roster_pending WHERE school_year=? AND hakbun=?", (year, hakbun))
        con.commit()
        return seat[0]
    if uid in (None, "new"):
        uid = _next_uid(con, year - (g - 1))
        con.execute("INSERT INTO students VALUES (?,?,?,?)", (uid, name, year - (g - 1), datetime.now().isoformat(timespec="seconds")))
    elif not con.execute("SELECT 1 FROM students WHERE uid=?", (uid,)).fetchone():
        raise ValueError(f"고유번호 {uid}가 없음")
    seat = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?", (year, g, c, n)).fetchone()
    if seat and seat[0] != uid:
        raise ValueError(f"{g}학년 {c}반 {n}번에 이미 {seat[1]} 학생이 있음 (그 학년 전체 명부를 다시 올리면 자리가 함께 정리됩니다)")
    now = con.execute("SELECT grade FROM enrollments WHERE school_year=? AND uid=?", (year, uid)).fetchone()
    if now and now[0] != g:
        raise ValueError(f"이 학생은 올해 {now[0]}학년으로 등록되어 있음")
    if now and not move:       # 다른 창에서 이미 이은 학생을 또 고른 경우
        at = con.execute("SELECT class, number FROM enrollments WHERE school_year=? AND uid=?", (year, uid)).fetchone()
        raise ValueError(f"이 학생은 이미 올해 {g}학년 {at[0]}반 {at[1]}번으로 이어져 있음")
    con.execute("DELETE FROM enrollments WHERE school_year=? AND uid=?", (year, uid))      # 올해 다른 자리에 있었으면 옮긴다
    _enroll(con, year, uid, g, c, n, hakbun, name)
    con.execute("DELETE FROM roster_left WHERE school_year=? AND uid=?", (year, uid))
    con.commit()
    return uid


def unlink(con, year: int, hakbun: str) -> str:
    """잘못 이은 학생을 그해 명부에서 떼어 확인 필요 목록으로 돌려보낸다. 그해 성적이 이미 있으면 떼지 않는다. 학생 이름을 돌려준다."""
    row = con.execute("SELECT uid, name, grade, class, number, hakbun FROM enrollments WHERE school_year=? AND hakbun=?", (year, hakbun)).fetchone()
    if not row:
        raise ValueError(f"{year}학년도 명부에 학번 {hakbun}이 없음")
    uid, name, g, c, n, hb = row
    has = (con.execute("SELECT 1 FROM mock_sheets s JOIN exams e USING (exam_id) WHERE s.uid=? AND e.school_year=?", (uid, year)).fetchone()
           or con.execute("SELECT 1 FROM naesin_scores s JOIN naesin_exams e USING (nexam_id) WHERE s.uid=? AND e.school_year=?", (uid, year)).fetchone()
           or con.execute("SELECT 1 FROM naesin_official WHERE uid=? AND school_year=?", (uid, year)).fetchone())
    if has:
        raise ValueError(f"{name} 학생은 {year}학년도 성적이 이미 저장되어 있어 뗄 수 없음 (지금 떼면 그 성적이 다른 학생에게 남습니다)")
    if con.execute("SELECT COUNT(*) FROM enrollments WHERE uid=?", (uid,)).fetchone()[0] == 1:
        raise ValueError(f"{name} 학생은 다른 해와 이어져 있지 않아 뗄 것이 없음")
    con.execute("DELETE FROM enrollments WHERE school_year=? AND uid=?", (year, uid))
    con.execute("INSERT OR REPLACE INTO roster_pending VALUES (?,?,?,?,?,?,?)", (year, hb, name, g, c, n, "관리자가 잇기를 취소함"))
    con.commit()
    return name


# ---------- 모의고사 통지표 넣기 ----------

def exam_kind(ex: dict) -> str:
    """고3 6월·9월은 평가원 모의평가, 나머지는 전국연합학력평가."""
    return "평가원" if ex["grade"] == 3 and ex["month"] in (6, 9) else "전국연합"


def exam_id_of(ex: dict) -> str:
    return f"{ex['year']}-{ex['month']:02d}-고{ex['grade']}-{ex.get('kind') or '전국연합'}"


def record_hash(rec: dict) -> str:
    keep = {k: rec[k] for k in ("exam", "student", "areas", "subareas", "supplement", "items", "inquiry_names")}
    return hashlib.sha256(json.dumps(keep, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _delete_sheet(con, exam_id, uid):
    for t in ("mock_sheets", "mock_scores", "mock_subareas", "mock_items", "mock_supplement"):
        con.execute(f"DELETE FROM {t} WHERE exam_id=? AND uid=?", (exam_id, uid))


def _save_sheet(con, exam_id, uid, rec, h, import_id):
    s = rec["student"]
    con.execute("INSERT INTO mock_sheets VALUES (?,?,?,?,?,?,?,?)",
                (exam_id, uid, s["grade"], s["class"], s["number"], h, import_id, rec["page"].get("pdf_page")))
    for area, a in rec["areas"].items():
        con.execute("INSERT INTO mock_scores VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (exam_id, uid, area, a.get("max"), a.get("raw"), a.get("std"), a.get("std_range"),
                     a.get("class_rank"), a.get("school_rank"), a.get("percentile"), a.get("grade"), a.get("takers"),
                     rec["inquiry_names"].get(INQUIRY_OF.get(area, ""), None)))
    for area, rows in rec["subareas"].items():
        for i, r in enumerate(rows):
            con.execute("INSERT INTO mock_subareas VALUES (?,?,?,?,?,?,?,?)",
                        (exam_id, uid, area, i, r["name"], r["max"], r["got"], r["national"]))
    for subj, rows in rec["items"].items():
        con.executemany("INSERT INTO mock_items VALUES (?,?,?,?,?,?,?,?)",
                        [(exam_id, uid, subj, r["no"], r["answer"], r["key"],
                          None if r["ok"] is None else int(r["ok"]), r["band"]) for r in rows])
    for subj, nos in rec["supplement"].items():
        con.execute("INSERT INTO mock_supplement VALUES (?,?,?,?)", (exam_id, uid, subj, ",".join(map(str, nos))))


def _same_scores(con, exam_id, uid, areas) -> bool:
    """저장된 점수와 새 점수가 (둘 다 적힌 칸에서) 모두 같은가. 파일 종류가 달라도 값으로 견준다."""
    # 백분위는 자료마다 정수 또는 소수로 적혀 있어, 한쪽이 정수면 반올림 차이까지 같은 값으로 본다
    old = {a: v for a, *v in con.execute("SELECT area, raw, std, percentile, grade FROM mock_scores WHERE exam_id=? AND uid=?", (exam_id, uid))}
    if set(old) != set(areas):
        return False
    for a, v in areas.items():
        for i, (x, y) in enumerate(zip(old[a], (v.get("raw"), v.get("std"), v.get("percentile"), v.get("grade")))):
            whole = i == 2 and x is not None and y is not None and (float(x).is_integer() or float(y).is_integer())
            if x is not None and y is not None and abs(float(x) - float(y)) > (0.5 if whole else 0) + 1e-6:
                return False
    return True


def _has_items(con, exam_id, uid) -> bool:
    return con.execute("SELECT 1 FROM mock_items WHERE exam_id=? AND uid=? LIMIT 1", (exam_id, uid)).fetchone() is not None


def import_records(con, result: dict, file_name: str, file_hash: str, replace=False) -> dict:
    """tongjipyo.read_pdf 결과를 저장한다. 저장하지 못한 쪽은 이유와 함께 돌려준다."""
    rep = {"exam_id": None, "saved": 0, "same": 0, "replaced": 0, "held": [], "file_problems": list(result["problems"]),
           "seen_before": None}
    prev = con.execute("SELECT imported_at FROM imports WHERE file_hash=? ORDER BY import_id LIMIT 1", (file_hash,)).fetchone()
    if prev:
        rep["seen_before"] = prev[0]
    pages = result["pages"]
    if not pages:
        rep["file_problems"].append("읽은 쪽이 없음")
        return rep
    if result["problems"]:
        # 한 파일에 서로 다른 시험이 섞였거나 같은 학생이 두 번 있으면 아무것도 저장하지 않는다
        rep["held"] = [(p["page"].get("pdf_page"), "파일 전체 문제") for p in pages]
        return rep
    ex = pages[0]["exam"]
    if any(not ex.get(k) for k in ("year", "month", "grade")):
        rep["file_problems"].append("통지표 제목에서 시험 연도·달·학년을 읽지 못함")
        return rep
    exam_id = exam_id_of(ex)
    rep["exam_id"] = exam_id
    con.execute("INSERT OR IGNORE INTO exams VALUES (?,?,?,?,?,?,?)",
                (exam_id, "전국연합", ex["year"], ex["month"], ex["grade"], ex.get("date"), ex.get("school")))
    cur = con.execute("INSERT INTO imports (file_name, file_hash, imported_at, exam_id, n_pages) VALUES (?,?,?,?,?)",
                      (file_name, file_hash, datetime.now().isoformat(timespec="seconds"), exam_id, len(pages)))
    import_id = cur.lastrowid
    for rec in pages:
        pg = rec["page"].get("pdf_page")
        if rec["problems"]:
            rep["held"].append((pg, f"검산 확인 필요 {len(rec['problems'])}건"))
            continue
        s = rec["student"]
        enr = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?",
                          (ex["year"], s["grade"], s["class"], s["number"])).fetchone()
        if not enr:
            rep["held"].append((pg, f"{ex['year']}학년도 명부에 {s['grade']}학년 {s['class']}반 {s['number']}번이 없음"))
            continue
        uid, roster_name = enr
        if norm_name(roster_name) != norm_name(s["name"]):
            rep["held"].append((pg, f"{s['grade']}학년 {s['class']}반 {s['number']}번: 통지표 이름과 명부 이름이 다름"))
            continue
        h = record_hash(rec)
        old = con.execute("SELECT record_hash FROM mock_sheets WHERE exam_id=? AND uid=?", (exam_id, uid)).fetchone()
        if old and old[0] == h:
            rep["same"] += 1
            continue
        upgrade = old and not _has_items(con, exam_id, uid) and _same_scores(con, exam_id, uid, rec["areas"])
        if old and not replace and not upgrade:     # 같은 점수를 성적 시트로 먼저 넣었으면 문항 자료가 있는 통지표로 채운다
            rep["held"].append((pg, "이미 저장된 같은 시험 성적과 다름 (성적 정정이면 관리자가 '바꾸기'를 켜고 올리기)"))
            continue
        if old:
            _delete_sheet(con, exam_id, uid)
            rep["replaced"] += 1
        _save_sheet(con, exam_id, uid, rec, h, import_id)
        rep["saved"] += 1
    con.execute("UPDATE imports SET n_saved=?, n_same=?, n_held=? WHERE import_id=?",
                (rep["saved"], rep["same"], len(rep["held"]), import_id))
    con.commit()
    return rep


def import_pdf(con, pdf_path, replace=False) -> dict:
    import tongjipyo
    data = Path(pdf_path).read_bytes()
    res = tongjipyo.read_pdf(pdf_path)
    return import_records(con, res, Path(pdf_path).name, hashlib.sha256(data).hexdigest(), replace)


def nexam_id_of(meta: dict) -> str:
    tail = f"지필{meta['round']}" if meta["kind"] == "지필" else "학기말"
    return f"{meta['school_year']}-{meta['semester']}-고{meta['grade']}-{tail}"


def import_ilram(con, res: dict, file_name: str, file_hash: str, replace=False) -> dict:
    """ilramphyo.read_xlsx 결과(학년 전체 일람표)를 저장한다. 검산 문제가 있으면 아무것도 저장하지 않는다."""
    rep = {"exam_id": None, "saved": 0, "same": 0, "replaced": 0, "held": [], "file_problems": list(res["problems"]),
           "seen_before": None}
    prev = con.execute("SELECT imported_at FROM imports WHERE file_hash=? ORDER BY import_id LIMIT 1", (file_hash,)).fetchone()
    if prev:
        rep["seen_before"] = prev[0]
    if res["problems"] or not res.get("meta"):
        return rep
    m = res["meta"]
    nid = nexam_id_of(m)
    rep["exam_id"] = nid
    con.execute("INSERT OR IGNORE INTO naesin_exams VALUES (?,?,?,?,?,?)",
                (nid, m["school_year"], m["semester"], m["grade"], m["kind"], m["round"]))
    cur = con.execute("INSERT INTO imports (file_name, file_hash, imported_at, exam_id, n_pages) VALUES (?,?,?,?,?)",
                      (file_name, file_hash, datetime.now().isoformat(timespec="seconds"), nid, len(res["students"])))
    credits = {canon(s["name"]): s["credits"] for s in res["subjects"]}
    for t in ("naesin_scores", "naesin_dist", "naesin_expect"):       # 예전에 '영어2'로 저장한 과목도 '영어Ⅱ'로 맞춘다
        for (name,) in con.execute(f"SELECT DISTINCT subject FROM {t} WHERE nexam_id=?", (nid,)).fetchall():
            if canon(name) != name:
                con.execute(f"UPDATE OR IGNORE {t} SET subject=? WHERE nexam_id=? AND subject=?", (canon(name), nid, name))
    whole = bool(res.get("whole")) and m["kind"] == "학기말"            # 원점수가 정수뿐인 자료

    def near(a, b):      # 학기말: 88.46과 88은 같은 성적(정수로 반올림한 값)
        return a == b or (m["kind"] == "학기말" and (float(a).is_integer() or float(b).is_integer())
                          and round_half_up(a) == round_half_up(b))
    def everyone():
        q = {}
        for k, v in con.execute("SELECT subject, score FROM naesin_scores WHERE nexam_id=?", (nid,)):
            q.setdefault(k, []).append(v)
        return q
    rest = {}            # 지난번 자료에서 명부 밖 학생(전출 등)의 점수
    for k, js in con.execute("SELECT subject, scores FROM naesin_dist WHERE nexam_id=?", (nid,)).fetchall():
        left = Counter(json.loads(js))
        left.subtract(everyone().get(k, []))
        rest[k] = [v for v, c in left.items() for _ in range(max(c, 0))]
    outside = {}

    def outsider(st):    # 저장하지 못하는 학생도 석차 계산에는 들어간다
        for k, v in st["scores"].items():
            if v is not None:
                k = canon(k)
                fine = next((x for x in rest.get(k, []) if near(x, v)), v) if whole else v      # 소수까지 아는 점수가 있으면 그것을 쓴다
                if fine in rest.get(k, []):
                    rest[k].remove(fine)
                outside.setdefault(k, []).append(fine)
    had = con.execute("SELECT 1 FROM naesin_scores WHERE nexam_id=? LIMIT 1", (nid,)).fetchone() is not None
    for st in res["students"]:
        where = f"{st['row']}행"
        enr = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?",
                          (m["school_year"], m["grade"], st["class"], st["number"])).fetchone()
        if (st.get("problems") or not enr or norm_name(enr[1]) != norm_name(st["name"])) and not (
                enr and con.execute("SELECT 1 FROM naesin_scores WHERE nexam_id=? AND uid=?", (nid, enr[0])).fetchone()):
            outsider(st)
        if st.get("problems"):
            rep["held"].append((where, " · ".join(st["problems"])))
            continue
        if not enr:
            rep["held"].append((where, f"{m['school_year']}학년도 명부에 {m['grade']}학년 {st['class']}반 {st['number']}번이 없음"))
            continue
        uid = enr[0]
        if norm_name(enr[1]) != norm_name(st["name"]):
            rep["held"].append((where, f"{m['grade']}학년 {st['class']}반 {st['number']}번: 일람표 이름과 명부 이름이 다름"))
            continue
        new = {canon(k): v for k, v in st["scores"].items() if v is not None}
        rows = con.execute("SELECT subject, score, credits FROM naesin_scores WHERE nexam_id=? AND uid=?", (nid, uid)).fetchall()
        old = {k: v for k, v, _ in rows}
        if whole and old.keys() == new.keys():       # 다른 학생의 성적이 고쳐지면 점수가 그대로인 학생의 예상등급도 바뀐다
            for k, gr in st.get("expect", {}).items():
                con.execute("UPDATE naesin_expect SET grade=? WHERE nexam_id=? AND uid=? AND subject=?", (gr, nid, uid, canon(k)))
            if replace and any(credits[k] != cr for k, _, cr in rows) and all(near(old[k], new[k]) for k in new):
                con.executemany("UPDATE naesin_scores SET credits=? WHERE nexam_id=? AND uid=? AND subject=?", [(credits[k], nid, uid, k) for k in new])
                rep["replaced"] += 1
                continue
        if old == new and all(credits[k] == cr for k, _, cr in rows):
            rep["same"] += 1
            continue
        # 반올림만 다른 같은 성적인가: 한쪽이 정수뿐인 자료일 때만 그렇게 본다(88.00→88.46은 정정이다)
        finer = (old.keys() == new.keys() and all(near(old[k], new[k]) for k in new)
                 and (whole or old == new or all(float(v).is_integer() for v in old.values())))
        if finer and whole:            # 이미 소수까지 있는 성적이 있으면 그대로 둔다
            rep["same"] += 1
            continue
        if old and not replace and not finer:
            rep["held"].append((where, "이미 저장된 같은 시험 성적과 다름 (성적 정정이면 관리자가 '바꾸기'를 켜고 올리기)"))
            continue
        if old:
            con.execute("DELETE FROM naesin_scores WHERE nexam_id=? AND uid=?", (nid, uid))
            con.execute("DELETE FROM naesin_expect WHERE nexam_id=? AND uid=?", (nid, uid))
            rep["replaced"] += 1
        con.executemany("INSERT INTO naesin_scores VALUES (?,?,?,?,?)",
                        [(nid, uid, k, credits[k], v) for k, v in new.items()])
        if whole:
            con.executemany("INSERT OR REPLACE INTO naesin_expect VALUES (?,?,?,?)",
                            [(nid, uid, canon(k), g) for k, g in st.get("expect", {}).items() if canon(k) in new])
        rep["saved"] += 1
    if not (whole and had and not rep["saved"]):       # 석차를 매길 전체 = 지금 저장된 점수 + 이 파일의 명부 밖 학생
        dist = everyone()
        for k, v in outside.items():
            dist.setdefault(k, []).extend(v)
        con.execute("DELETE FROM naesin_dist WHERE nexam_id=?", (nid,))
        con.executemany("INSERT INTO naesin_dist VALUES (?,?,?)", [(nid, k, json.dumps(sorted(v, reverse=True))) for k, v in dist.items()])
    con.execute("UPDATE imports SET n_saved=?, n_same=?, n_held=? WHERE import_id=?",
                (rep["saved"], rep["same"], len(rep["held"]), cur.lastrowid))
    con.commit()
    return rep


# ---------- 학교 모의고사 성적 시트(구글 시트 → 엑셀) ----------

AREA_MAX = {"국어": 100, "수학": 100, "영어": 100, "한국사": 50, "사회": 50, "과학": 50}


def _empty_rep(file_problems=()):
    return {"exam_id": None, "saved": 0, "same": 0, "replaced": 0, "held": [], "file_problems": list(file_problems),
            "seen_before": None}


def import_mocksheet(con, res: dict, file_name: str, file_hash: str, replace=False, exam: dict | None = None,
                     make_roster=False) -> dict:
    """mocksheet.read_xlsx 결과를 학년(시트)마다 저장한다. → {parts:[시트마다 보고], file_problems, ...}
    exam: 파일 이름에 연도·달이 없을 때 화면에서 적은 {year, month}.
    make_roster: 그해 그 학년 명부가 아예 없으면 시트의 반·번호·이름으로 명부를 만든다(관리자만)."""
    top = _empty_rep(res["problems"])
    top["parts"] = []
    ex0 = exam or res.get("exam")
    if not ex0 and not all(sh.get("exam") for sh in res["sheets"]):
        top["file_problems"].append("파일 이름에서 시험 연도·달을 찾지 못함 → 파일 이름을 '2026 6월 …'처럼 바꾸거나 시험 연월을 적어 주세요")
        return top
    prev = con.execute("SELECT imported_at FROM imports WHERE file_hash=? ORDER BY import_id LIMIT 1", (file_hash,)).fetchone()
    for sh in res["sheets"]:
        rep = _empty_rep(sh["problems"])
        rep["seen_before"] = prev[0] if prev else None
        rep["sheet"] = sh.get("title")
        top["parts"].append(rep)
        g = sh["grade"]
        when = sh.get("exam") or ex0
        ex = {"year": when["year"], "month": when["month"], "grade": g}
        ex["kind"] = exam_kind(ex)
        eid = exam_id_of(ex)
        rep["exam_id"] = eid
        if sh["problems"] or not sh["students"]:
            if not sh["students"]:
                rep["file_problems"].append("학생 줄이 없음")
            continue
        if not _roster_exists(con, ex["year"], g):
            if not make_roster:
                rep["file_problems"].append(f"{ex['year']}학년도 {g}학년 명부가 없음 → 관리자가 명부를 먼저 넣거나, "
                                            "'명부에 없는 학생도 넣기'를 켜고 올려 주세요")
                continue
            rows = [{"hakbun": f"{g}{s['class']}{s['number']:02d}", "name": s["name"], "prev_hakbun": ""} for s in sh["students"]]
            r = import_roster(con, ex["year"], rows, commit=False)
            rep["roster_made"] = r
        con.execute("INSERT OR IGNORE INTO exams VALUES (?,?,?,?,?,?,?)",
                    (eid, ex["kind"], ex["year"], ex["month"], g, None, None))
        cur = con.execute("INSERT INTO imports (file_name, file_hash, imported_at, exam_id, n_pages) VALUES (?,?,?,?,?)",
                          (file_name, file_hash, datetime.now().isoformat(timespec="seconds"), eid, len(sh["students"])))
        import_id = cur.lastrowid
        for s in sh["students"]:
            where = f"{sh.get('title', '')} {s['row']}줄"
            if s["problems"]:
                rep["held"].append((where, " · ".join(s["problems"])))
                continue
            enr = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?",
                              (ex["year"], g, s["class"], s["number"])).fetchone()
            if not enr:
                rep["held"].append((where, f"{ex['year']}학년도 명부에 {g}학년 {s['class']}반 {s['number']}번이 없음"))
                continue
            uid = enr[0]
            if norm_name(enr[1]) != norm_name(s["name"]):
                rep["held"].append((where, f"{g}학년 {s['class']}반 {s['number']}번: 시트 이름과 명부 이름이 다름"))
                continue
            if s.get("warnings"):
                rep.setdefault("warnings", []).append((where, " · ".join(s["warnings"])))
            h = hashlib.sha256(json.dumps({"exam": eid, "class": s["class"], "number": s["number"], "name": s["name"],
                                           "areas": s["areas"]}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            old = con.execute("SELECT record_hash FROM mock_sheets WHERE exam_id=? AND uid=?", (eid, uid)).fetchone()
            if old and (old[0] == h or _same_scores(con, eid, uid, s["areas"])):
                if old[0] != h:         # 먼저 넣은 자료에 비어 있던 칸(원점수 등)만 채운다
                    for area, a in s["areas"].items():
                        con.execute("UPDATE mock_scores SET raw=COALESCE(raw,?), std=COALESCE(std,?), percentile=COALESCE(percentile,?), "
                                    "grade=COALESCE(grade,?) WHERE exam_id=? AND uid=? AND area=?",
                                    (a.get("raw"), a.get("std"), a.get("percentile"), a.get("grade"), eid, uid, area))
                rep["same"] += 1
                continue
            if old and not replace:
                rep["held"].append((where, "이미 저장된 같은 시험 값과 다름 (바꾸려면 관리자가 '바꾸기'를 켜고 올리기)"))
                continue
            if old and _has_items(con, eid, uid):
                # 통지표(PDF)로 넣은 문항·세부영역은 시트에 없다. 점수만 고치고 문항 자료는 남긴다
                for area, a in s["areas"].items():
                    was = con.execute("SELECT raw FROM mock_scores WHERE exam_id=? AND uid=? AND area=?", (eid, uid, area)).fetchone()
                    if was is None:
                        con.execute("INSERT INTO mock_scores (exam_id, uid, area, max) VALUES (?,?,?,?)", (eid, uid, area, AREA_MAX.get(area)))
                    elif was[0] is not None and a.get("raw") is not None and was[0] != a["raw"]:
                        rep.setdefault("warnings", []).append((where, f"{area} 원점수를 {was[0]:g}→{a['raw']:g}로 고침(통지표의 문항 자료는 그대로)"))
                    con.execute("UPDATE mock_scores SET raw=COALESCE(?,raw), std=COALESCE(?,std), percentile=COALESCE(?,percentile), "
                                "grade=COALESCE(?,grade) WHERE exam_id=? AND uid=? AND area=?",
                                (a.get("raw"), a.get("std"), a.get("percentile"), a.get("grade"), eid, uid, area))
                rep["replaced"] += 1
                rep["saved"] += 1
                continue
            if old:
                _delete_sheet(con, eid, uid)
                rep["replaced"] += 1
            con.execute("INSERT INTO mock_sheets VALUES (?,?,?,?,?,?,?,?)",
                        (eid, uid, g, s["class"], s["number"], h, import_id, s["row"]))
            for area, a in s["areas"].items():
                con.execute("INSERT INTO mock_scores VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (eid, uid, area, AREA_MAX.get(area), a.get("raw"), a.get("std"), None, None, None,
                             a.get("percentile"), a.get("grade"), None, a.get("subject")))
            rep["saved"] += 1
        con.execute("UPDATE imports SET n_saved=?, n_same=?, n_held=? WHERE import_id=?",
                    (rep["saved"], rep["same"], len(rep["held"]), import_id))
    con.commit()
    return top


def import_riro(con, res: dict, file_name: str, file_hash: str, replace=False, make_roster=False) -> dict:
    """riroschool.read_xlsx 결과를 시험마다 저장한다. → {parts:[시험마다 보고], file_problems, …}
    make_roster(관리자): 파일의 학번·현재학번으로 학년별 명부도 채운다. 지금 없는 학생(전출 등)은 명부에 넣지 않는다."""
    import riroschool
    top = _empty_rep(res["problems"])
    top["parts"] = []
    if res["problems"]:
        return top
    prev = con.execute("SELECT imported_at FROM imports WHERE file_hash=? ORDER BY import_id LIMIT 1", (file_hash,)).fetchone()
    people = riroschool.people_of(res["sheets"])
    made = None
    for y, students in people["groups"] if make_roster else ():
        one = import_history(con, y, students)
        made = one if made is None else {k: made[k] + one[k] for k in ("new", "linked", "already", "pending", "moved", "left", "past")}
    terms = {(s["exam"]["year"], s["exam"]["grade"]) for s in res["sheets"]}
    if not any(_roster_exists(con, y, g) for y, g in terms):
        if made and made["pending"]:      # 켜고 올렸는데 한 명도 넣지 못했다: 까닭을 그대로 보여 준다
            top["file_problems"].append(f"명부에 넣지 못함: 학생 {len(made['pending'])}명을 저장된 학생과 잇지 못했습니다 → '관리자 → 명부 확인'에서 이어 주세요")
            top["file_problems"] += [f"명부 확인 필요 · {hb} {nm}: {why}" for hb, nm, why in made["pending"]]
        elif make_roster:                 # 켜고 올렸는데 넣을 학생을 찾지 못했다: 어디서 막혔는지 숫자로 보여 준다
            rows_all = sum(len(s["students"]) for s in res["sheets"])
            rows_now = sum(1 for s in res["sheets"] for st in s["students"] if st.get("now"))
            got = "없음" if made is None else f"새 학생 {made['new']}명 · 이음 {made['linked']}명 · 이미 있음 {made['already']}명"
            top["file_problems"].append(
                f"명부를 만들지 못함 → 시트 {len(res['sheets'])}개 · 학생 줄 {rows_all}개 · 그중 '현재학번'을 읽은 줄 {rows_now}개 · "
                f"지금 있는 학생 {len(people['students'])}명 · 명부 묶음 {', '.join(f'{y}학년도 {len(ss)}명' for y, ss in people['groups']) or '없음'} · 넣은 결과 {got}. "
                + (f"시트에서 읽지 못한 까닭: {'; '.join(sorted({p for s in res['sheets'] for p in s['problems']}))[:300]}. "
                   if any(s["problems"] for s in res["sheets"]) else "")
                + "이 줄을 그대로 알려 주세요")
        else:
            top["file_problems"].append("명부가 없음 → 관리자가 '명부에 없는 학생도 넣기'를 켜고 이 파일을 올리거나, 나이스 학년이력 PDF로 명부를 먼저 넣어 주세요")
        return top
    now = {f"{s['grade']}{s['class']:02d}{s['number']:02d}" for s in people["students"]}
    for sh in res["sheets"]:
        ex = sh["exam"]
        gone = []           # 지금은 없고 명부에도 없는 학생: 저장하지 않지만 석차 계산에는 들어간다
        for st in sh["students"]:
            key = st["now"] and f"{st['now'][0]}{int(st['now'][1:-2]):02d}{st['now'][-2:]}"
            if key not in now and not con.execute("SELECT 1 FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?",
                                                  (ex["year"], ex["grade"], st["class"], st["number"])).fetchone():
                gone.append(st["row"])
        if sh["problems"]:
            part = _empty_rep(f"{sh['title']}: {p}" for p in sh["problems"])
        elif not _roster_exists(con, ex["year"], ex["grade"]):
            part = _empty_rep([f"{sh['title']}: {ex['year']}학년도 {ex['grade']}학년 명부가 없음 → 관리자가 '명부에 없는 학생도 넣기'를 켜고 올려 주세요"])
        elif ex["type"] == "모의":
            part = import_mocksheet(con, {"problems": [], "sheets": [sh]}, file_name, file_hash, replace)["parts"][0]
            part.pop("sheet", None)
        else:
            meta = {"school_year": ex["year"], "semester": ex["semester"], "grade": ex["grade"], "kind": ex["kind"], "round": ex["round"]}
            part = import_ilram(con, {"meta": meta, "subjects": sh["subjects"], "students": sh["students"], "problems": [], "whole": True},
                                file_name, file_hash, replace)
        part["title"] = riroschool.label_of(ex)
        if sh.get("unknown"):
            part.setdefault("warnings", []).append((sh["title"], f"{', '.join(sh['unknown'])} 칸은 아직 읽지 못해 저장하지 않았습니다"))
        if gone and part["exam_id"]:
            tails = tuple(f"{r}{u}" for r in gone for u in ("행", "줄"))
            part["held"] = [h for h in part["held"] if not str(h[0]).endswith(tuple(" " + t for t in tails)) and str(h[0]) not in tails]
            part["gone"], part["ranked"] = len(gone), ex["type"] == "내신"
        part["seen_before"] = prev[0] if prev and not top["parts"] else None      # 시험마다 되풀이하지 않고 처음에 한 번만
        top["parts"].append(part)
    if made and top["parts"]:
        top["parts"][0]["roster_made"] = made
    return top


# ---------- 학교생활기록부(나이스) PDF: 교과학습발달상황 ----------

OFFICIAL_FIELDS = ("kind", "area", "credits", "raw", "avg", "std", "achievement", "dist", "rank_grade", "takers")


def _enroll_from_history(con, stu, name) -> str | None:
    """학생부에 적힌 학년·반·번호를 근거로 명부 자리를 채운다. 이름만으로 다른 학생과 잇지 않는다. 못 하면 이유."""
    import saenggibu
    y, g = stu["school_year"], stu["cur_grade"]
    seats = {(saenggibu.year_of(stu, h["grade"]), h["grade"], h["class"], h["number"]) for h in stu["history"]}
    seats = {s for s in seats if s[1] != g} | {(y, g, stu["class"], stu["number"])}
    who = {}
    for s in seats:
        row = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?", s).fetchone()
        if row and norm_name(row[1]) != name:
            return f"{s[0]}학년도 {s[1]}학년 {s[2]}반 {s[3]}번: 학생부 이름과 명부 이름이 다름"
        if row:
            who[s] = row[0]
    if len(set(who.values())) > 1:
        return "학년마다 서로 다른 학생으로 저장되어 있음 → '관리자 → 명부 확인'에서 확인"
    uid = next(iter(who.values()), None)
    entry = y - (g - 1)
    if uid is None:
        twin = [u for u, nm in con.execute("SELECT DISTINCT e.uid, e.name FROM enrollments e WHERE e.school_year - e.grade = ?", (y - g,))
                if norm_name(nm) == name]
        if twin:
            why = "같은 학년에 같은 이름이 다른 번호로 저장되어 있음 → '관리자 → 명부 확인'에서 같은 학생이면 잇고, 다른 학생이면 새로 등록한 뒤 다시 올리기"
            con.execute("INSERT OR REPLACE INTO roster_pending VALUES (?,?,?,?,?,?,?)",
                        (y, f"{g}{stu['class']}{stu['number']:02d}", name, g, stu["class"], stu["number"], why))
            return why
        uid = _next_uid(con, entry)
        con.execute("INSERT INTO students VALUES (?,?,?,?)", (uid, name, entry, datetime.now().isoformat(timespec="seconds")))
    for sy, sg, sc, sn in sorted(seats):
        if (sy, sg, sc, sn) not in who and not con.execute("SELECT 1 FROM enrollments WHERE school_year=? AND uid=?", (sy, uid)).fetchone():
            _enroll(con, sy, uid, sg, sc, sn, f"{sg}{sc}{sn:02d}", name)
    return None


def _ensure_enrolled(con, stu, make_roster) -> tuple[str | None, str | None]:
    """학생부 학생 → (고유번호, 못 찾은 이유). make_roster면 비어 있는 학년 자리에 명부를 채운다(앞 학년 학번으로 이어서)."""
    import saenggibu
    y, g = stu["school_year"], stu["cur_grade"]
    name = norm_name(stu["name"])
    if make_roster:
        why = _enroll_from_history(con, stu, name)
        if why:
            return None, why
    enr = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?",
                      (y, g, stu["class"], stu["number"])).fetchone()
    if not enr:
        return None, f"{y}학년도 명부에 {g}학년 {stu['class']}반 {stu['number']}번이 없음"
    if norm_name(enr[1]) != name:
        return None, f"{g}학년 {stu['class']}반 {stu['number']}번: 학생부 이름과 명부 이름이 다름"
    return enr[0], None


def import_saenggibu(con, res: dict, file_name: str, file_hash: str, replace=False, make_roster=False) -> dict:
    """saenggibu.read_pdf 결과를 저장한다. 학생마다: 새 학기 성적은 더하고, 이미 있는 값과 다르면 바꾸지 않는다(관리자 '바꾸기'만)."""
    import saenggibu
    rep = _empty_rep(res["problems"])
    prev = con.execute("SELECT imported_at FROM imports WHERE file_hash=? ORDER BY import_id LIMIT 1", (file_hash,)).fetchone()
    rep["seen_before"] = prev[0] if prev else None
    if not res["students"]:
        return rep
    rep["exam_id"] = "학생부"
    cur = con.execute("INSERT INTO imports (file_name, file_hash, imported_at, exam_id, n_pages) VALUES (?,?,?,?,?)",
                      (file_name, file_hash, datetime.now().isoformat(timespec="seconds"), "학생부", len(res["students"])))
    import_id = cur.lastrowid
    for stu in res["students"]:
        if stu["problems"]:
            rep["held"].append((stu["first_page"], f"{stu['class']}반 {stu['number']}번: " + " · ".join(stu["problems"][:3])
                                + (f" 외 {len(stu['problems']) - 3}건" if len(stu["problems"]) > 3 else "")))
            continue
        uid, why = _ensure_enrolled(con, stu, make_roster)
        if not uid:
            rep["held"].append((stu["first_page"], why))
            continue
        new = {}
        for r in stu["rows"]:
            new[(saenggibu.year_of(stu, r["grade"]), r["semester"], r["subject"])] = (r["grade"],) + tuple(r[k] for k in OFFICIAL_FIELDS)
        old = {(y, s_, sj): rest for y, s_, sj, *rest in con.execute(
            "SELECT school_year, semester, subject, grade, " + ", ".join(OFFICIAL_FIELDS)
            + " FROM naesin_official WHERE uid=?", (uid,))}
        old = {k: tuple(v) for k, v in old.items()}
        changed = [k for k in new if k in old and old[k] != new[k]]
        added = [k for k in new if k not in old]
        terms = {k[:2] for k in new}
        gone = [k for k in old if k[:2] in terms and k not in new]      # 과목 이름이 정정되면 예전 이름이 남지 않게
        if gone and not added:
            gone = gone if replace else []
        if (changed or gone) and not replace:
            changed = changed + gone
            rep["held"].append((stu["first_page"], f"이미 저장된 학생부 성적과 다른 과목 {len(changed)}개 "
                                                   "(성적 정정이면 관리자가 '바꾸기'를 켜고 올리기)"))
            continue
        for k in gone:
            con.execute("DELETE FROM naesin_official WHERE uid=? AND school_year=? AND semester=? AND subject=?", (uid,) + k)
        if not changed and not added and not gone:
            rep["same"] += 1
            continue
        for k in changed + added:
            con.execute("DELETE FROM naesin_official WHERE uid=? AND school_year=? AND semester=? AND subject=?", (uid,) + k)
            v = new[k]
            con.execute("INSERT INTO naesin_official VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (uid, k[0], v[0], k[1], k[2]) + v[1:] + (import_id,))
        if changed or gone:
            rep["replaced"] += 1
        else:
            rep["saved"] += 1
    con.execute("UPDATE imports SET n_saved=?, n_same=?, n_held=? WHERE import_id=?",
                (rep["saved"], rep["same"], len(rep["held"]), import_id))
    con.commit()
    return rep


def import_file(con, path, replace=False, file_name=None, exam=None, make_roster=False) -> dict:
    """PDF(모의고사 통지표), 엑셀(학교 모의고사 성적 시트 또는 내신 일람표)을 구분해 넣는다.
    file_name: 원래 파일 이름(화면에서 올리면 임시 이름으로 저장되므로). 시트의 시험 연월을 여기서 찾는다."""
    path = Path(path)
    file_name = file_name or path.name
    if path.suffix.lower() == ".pdf":
        import saenggibu
        if saenggibu.is_saenggibu(path):
            return import_saenggibu(con, saenggibu.read_pdf(path), file_name,
                                    hashlib.sha256(path.read_bytes()).hexdigest(), replace, make_roster)
        import hakjeok
        if hakjeok.is_history(path):
            return _empty_rep([f"{file_name}: 나이스 학년이력(명부)입니다. 화면의 '자료 올리기'에서 관리자가 올리거나 '3_명부_넣기.bat'에 넣어 주세요"])
        return import_pdf(con, path, replace)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        import mocksheet
        if mocksheet.is_mock_workbook(path):
            res = mocksheet.read_xlsx(path)
            res["exam"] = mocksheet.exam_from_name(Path(file_name).stem)
            return import_mocksheet(con, res, file_name, hashlib.sha256(path.read_bytes()).hexdigest(), replace,
                                    exam, make_roster)
        import riroschool
        if riroschool.is_riro_workbook(path):
            return import_riro(con, riroschool.read_xlsx(path), file_name, hashlib.sha256(path.read_bytes()).hexdigest(), replace, make_roster)
        import ilramphyo
        res = ilramphyo.read_xlsx(path)
        return import_ilram(con, res, path.name, hashlib.sha256(path.read_bytes()).hexdigest(), replace)
    return {"exam_id": None, "saved": 0, "same": 0, "replaced": 0, "held": [],
            "file_problems": [f"{path.name}: PDF(모의고사 통지표)나 엑셀(내신 일람표)만 넣을 수 있음"], "seen_before": None}


def status(con) -> str:
    lines = ["[학생]"]
    for y, g, n in con.execute("SELECT school_year, grade, COUNT(*) FROM enrollments GROUP BY school_year, grade ORDER BY 1, 2"):
        lines.append(f"  {y}학년도 {g}학년: {n}명")
    pend = con.execute("SELECT school_year, COUNT(*) FROM roster_pending GROUP BY school_year").fetchall()
    for y, n in pend:
        lines.append(f"  {y}학년도 명부 확인 필요: {n}명")
    lines.append("[모의고사]")
    for eid, n in con.execute("SELECT exam_id, COUNT(*) FROM mock_sheets GROUP BY exam_id ORDER BY exam_id"):
        lines.append(f"  {eid}: {n}명")
    lines.append("[내신]")
    for y, sem, g, n in con.execute("SELECT school_year, semester, grade, COUNT(DISTINCT uid) FROM naesin_official "
                                    "GROUP BY school_year, semester, grade ORDER BY 1, 2"):
        lines.append(f"  학생부 {y}학년도 {sem}학기 고{g}: {n}명")
    for nid, n in con.execute("SELECT nexam_id, COUNT(DISTINCT uid) FROM naesin_scores GROUP BY nexam_id ORDER BY nexam_id"):
        lines.append(f"  {nid}: {n}명")
    return "\n".join(lines)


def _report_import(rep) -> str:
    if "parts" in rep:
        return "\n".join([f"  파일 전체: {m}" for m in rep["file_problems"]] + [_report_import(p) for p in rep["parts"]])
    out = [f"시험: {rep['exam_id']}", f"저장 {rep['saved']}명 · 이미 있음 {rep['same']}명 · 바꿈 {rep['replaced']}명 · 보류 {len(rep['held'])}쪽"]
    if rep["seen_before"]:
        out.append(f"(이 파일은 {rep['seen_before']}에 넣은 적이 있습니다)")
    for msg in rep["file_problems"]:
        out.append(f"  파일 전체: {msg}")
    for pg, why in rep["held"]:
        out.append(f"  {pg}{'쪽' if isinstance(pg, int) else ''} 보류: {why}")
    return "\n".join(out)


def main(argv):
    db = DEFAULT_DB
    if "--db" in argv:
        i = argv.index("--db")
        db = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    replace = "--replace" in argv
    argv = [a for a in argv if a != "--replace"]
    if not argv:
        print(__doc__)
        return 1
    con = connect(db)
    cmd = argv[0]
    if cmd == "roster":
        if argv[2].lower().endswith(".pdf"):
            import hakjeok
            res = hakjeok.read_pdf(argv[2])
            rep = import_history(con, int(argv[1]), res["students"])
            rep["pending"] = [("", who, why) for who, why in res["problems"]] + rep["pending"]
        else:
            rep = import_roster(con, int(argv[1]), read_roster_csv(argv[2]))
        for a, b, nm in rep["moved"]:
            print(f"  자리 옮김 {nm}: {a} → {b}")
        for hb, nm in rep["left"]:
            print(f"  새 명부에 없어 자리를 비움 {nm}: {hb}")
        print(f"새 학생 {rep['new']}명 · 작년과 이음 {rep['linked']}명 · 이미 있음 {rep['already']}명 · 확인 필요 {len(rep['pending'])}명")
        for hb, nm, why in rep["pending"]:
            print(f"  {hb} {nm}: {why}")
    elif cmd == "import":
        for p in argv[1:]:
            print(_report_import(import_file(con, p, replace)))
    elif cmd == "link":
        uid = link(con, int(argv[1]), argv[2], argv[3] if len(argv) > 3 else "new")
        print(f"이었습니다: {argv[2]} → {uid}")
    elif cmd == "status":
        print(status(con))
    elif cmd == "backup":
        con.close()
        import backup as bk
        print(bk.report(bk.backup(db, force=True)))
        return 0
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
