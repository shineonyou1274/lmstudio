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
from datetime import datetime
from pathlib import Path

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
    con.execute("PRAGMA busy_timeout = 5000")   # 여러 선생님이 동시에 저장할 때 잠깐 기다린다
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


def import_roster(con, year: int, rows: list[dict]) -> dict:
    """그해 명부를 넣는다. 같은 명부를 다시 넣어도 결과가 같다."""
    rep = {"new": 0, "linked": 0, "already": 0, "pending": []}
    for r in rows:
        g, c, n = parse_hakbun(r["hakbun"])
        name = norm_name(r["name"])
        have = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND hakbun=?", (year, r["hakbun"])).fetchone()
        if have:
            if norm_name(have[1]) != name:
                rep["pending"].append((r["hakbun"], name, "이미 다른 이름으로 등록된 학번"))
            else:
                rep["already"] += 1
            continue
        uid, why, created = None, None, False
        if r.get("prev_hakbun"):
            prev = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND hakbun=?",
                               (year - 1, r["prev_hakbun"])).fetchone()
            if not prev:
                why = f"이전학번 {r['prev_hakbun']}이 작년 명부에 없음"
            elif norm_name(prev[1]) != name:
                why = f"이전학번 {r['prev_hakbun']}의 이름이 다름"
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
        out.append({"year": y, "hakbun": hb, "name": name, "grade": g, "class": c, "number": n, "why": why,
                    "cands": cands, "same": sum(1 for x in cands if norm_name(x["name"]) == name)})
    return out


def link(con, year: int, hakbun: str, uid: str | None) -> str:
    """확인 필요로 남은 학생을 직접 잇는다. uid가 'new'면 전입생으로 새 고유번호를 만든다."""
    row = con.execute("SELECT name, grade, class, number FROM roster_pending WHERE school_year=? AND hakbun=?",
                      (year, hakbun)).fetchone()
    if not row:
        raise ValueError(f"{year}년 확인 필요 목록에 학번 {hakbun}이 없음")
    name, g, c, n = row
    if uid in (None, "new"):
        uid = _next_uid(con, year - (g - 1))
        con.execute("INSERT INTO students VALUES (?,?,?,?)", (uid, name, year - (g - 1), datetime.now().isoformat(timespec="seconds")))
    elif not con.execute("SELECT 1 FROM students WHERE uid=?", (uid,)).fetchone():
        raise ValueError(f"고유번호 {uid}가 없음")
    _enroll(con, year, uid, g, c, n, hakbun, name)
    con.commit()
    return uid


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
        if old and not replace:
            rep["held"].append((pg, "이미 저장된 같은 시험 값과 다름 (바꾸려면 --replace)"))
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
    credits = {s["name"]: s["credits"] for s in res["subjects"]}
    for st in res["students"]:
        where = f"{st['row']}행"
        enr = con.execute("SELECT uid, name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?",
                          (m["school_year"], m["grade"], st["class"], st["number"])).fetchone()
        if not enr:
            rep["held"].append((where, f"{m['school_year']}학년도 명부에 {m['grade']}학년 {st['class']}반 {st['number']}번이 없음"))
            continue
        uid = enr[0]
        if norm_name(enr[1]) != norm_name(st["name"]):
            rep["held"].append((where, f"{m['grade']}학년 {st['class']}반 {st['number']}번: 일람표 이름과 명부 이름이 다름"))
            continue
        new = {k: v for k, v in st["scores"].items() if v is not None}
        old = dict(con.execute("SELECT subject, score FROM naesin_scores WHERE nexam_id=? AND uid=?", (nid, uid)).fetchall())
        if old == new:
            rep["same"] += 1
            continue
        if old and not replace:
            rep["held"].append((where, "이미 저장된 같은 시험 값과 다름 (바꾸려면 --replace)"))
            continue
        if old:
            con.execute("DELETE FROM naesin_scores WHERE nexam_id=? AND uid=?", (nid, uid))
            rep["replaced"] += 1
        con.executemany("INSERT INTO naesin_scores VALUES (?,?,?,?,?)",
                        [(nid, uid, k, credits[k], v) for k, v in new.items()])
        rep["saved"] += 1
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
    if not ex0:
        top["file_problems"].append("파일 이름에서 시험 연도·달을 찾지 못함 → 파일 이름을 '2026 6월 …'처럼 바꾸거나 시험 연월을 적어 주세요")
        return top
    prev = con.execute("SELECT imported_at FROM imports WHERE file_hash=? ORDER BY import_id LIMIT 1", (file_hash,)).fetchone()
    for sh in res["sheets"]:
        rep = _empty_rep(sh["problems"])
        rep["seen_before"] = prev[0] if prev else None
        rep["sheet"] = sh.get("title")
        top["parts"].append(rep)
        g = sh["grade"]
        ex = {"year": ex0["year"], "month": ex0["month"], "grade": g}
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
                                            "'명부가 없으면 시트로 만들기'를 켜고 올려 주세요")
                continue
            rows = [{"hakbun": f"{g}{s['class']}{s['number']:02d}", "name": s["name"], "prev_hakbun": ""} for s in sh["students"]]
            r = import_roster(con, ex["year"], rows)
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
            h = hashlib.sha256(json.dumps({"exam": eid, "class": s["class"], "number": s["number"], "name": s["name"],
                                           "areas": s["areas"]}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            old = con.execute("SELECT record_hash FROM mock_sheets WHERE exam_id=? AND uid=?", (eid, uid)).fetchone()
            if old and old[0] == h:
                rep["same"] += 1
                continue
            if old and not replace:
                rep["held"].append((where, "이미 저장된 같은 시험 값과 다름 (바꾸려면 관리자가 '바꾸기'를 켜고 올리기)"))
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


# ---------- 학교생활기록부(나이스) PDF: 교과학습발달상황 ----------

OFFICIAL_FIELDS = ("kind", "area", "credits", "raw", "avg", "std", "achievement", "dist", "rank_grade", "takers")


def _ensure_enrolled(con, stu, make_roster) -> tuple[str | None, str | None]:
    """학생부 학생 → (고유번호, 못 찾은 이유). make_roster면 비어 있는 학년 자리에 명부를 채운다(앞 학년 학번으로 이어서)."""
    import saenggibu
    y, g = stu["school_year"], stu["cur_grade"]
    name = norm_name(stu["name"])
    if make_roster:
        prev_hb = None
        for h in stu["history"]:
            hy = saenggibu.year_of(stu, h["grade"])
            hb = f"{h['grade']}{h['class']}{h['number']:02d}"
            have = con.execute("SELECT name FROM enrollments WHERE school_year=? AND grade=? AND class=? AND number=?",
                               (hy, h["grade"], h["class"], h["number"])).fetchone()
            if not have:
                import_roster(con, hy, [{"hakbun": hb, "name": name, "prev_hakbun": prev_hb or ""}])
            ok = con.execute("SELECT name FROM enrollments WHERE school_year=? AND hakbun=?", (hy, hb)).fetchone()
            prev_hb = hb if ok and norm_name(ok[0]) == name else None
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
        if changed and not replace:
            rep["held"].append((stu["first_page"], f"이미 저장된 학생부 성적과 다른 과목 {len(changed)}개 "
                                                   "(성적 정정이면 관리자가 '바꾸기'를 켜고 올리기)"))
            continue
        if not changed and not added:
            rep["same"] += 1
            continue
        for k in changed + added:
            con.execute("DELETE FROM naesin_official WHERE uid=? AND school_year=? AND semester=? AND subject=?", (uid,) + k)
            v = new[k]
            con.execute("INSERT INTO naesin_official VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (uid, k[0], v[0], k[1], k[2]) + v[1:] + (import_id,))
        if changed:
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
        return import_pdf(con, path, replace)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        import mocksheet
        if mocksheet.is_mock_workbook(path):
            res = mocksheet.read_xlsx(path)
            res["exam"] = mocksheet.exam_from_name(Path(file_name).stem)
            return import_mocksheet(con, res, file_name, hashlib.sha256(path.read_bytes()).hexdigest(), replace,
                                    exam, make_roster)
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
        rep = import_roster(con, int(argv[1]), read_roster_csv(argv[2]))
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
