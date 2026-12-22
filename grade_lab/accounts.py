"""선생님 계정, 로그인, 권한, 열람 기록. 교내 공유(학교 안 컴퓨터 한 대에 두고 여러 선생님이 접속)를 위한 것.

권한:
  보기 범위    관리자가 고른다(관리자 화면 '학생 보기 범위').
               학년별(기본, 2026-12-18 정보부장 결정): 그 학년도에 그 학년을 맡은 선생님(담임·교과·학년부장)이
                 그 학년 학생 전체를 본다. 지난해에 맡았던 학년의 학생도 그 학생의 지난 기록과 함께 계속 본다.
               전교생: 모든 선생님이 전교생을 본다(2026-11-28 결정, 다시 고를 수 있게 남겨 둠).
               관리자는 늘 전교생을 본다.
  의견 쓰기   담임은 맡은 반 학생에게 담임 의견, 교과는 가르치는 반 학생에게 교과 의견.
  상담 기록   학생의 지금 학년(가장 최근 명부)의 담임·학년부장(학년)·관리자만 보고, 담임만 쓴다.
  관리자      계정 관리.
누가 언제 어느 학생 카드를 열었는지는 모두 열람 기록에 남는다.

비밀번호는 원문을 저장하지 않는다(PBKDF2-SHA256, 학생 자료와 같은 저장 파일 안).
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import secrets
import threading
import time
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  login TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  pw_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0,
  must_change INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assignments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  school_year INTEGER NOT NULL, kind TEXT NOT NULL,      -- 담임 / 교과 / 학년
  grade INTEGER NOT NULL, class INTEGER, subject TEXT,
  UNIQUE (user_id, school_year, kind, grade, class, subject)
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL, user_id INTEGER, action TEXT NOT NULL, uid TEXT, detail TEXT
);
"""
KINDS = ("담임", "교과", "학년")
SCOPES = {"grade": "학년별", "all": "전교생"}
DEFAULT_SCOPE = "grade"
ITER = 200_000
MIN_PW = 8
IDLE_SECONDS = 60 * 60          # 한 시간 동안 아무것도 안 하면 다시 로그인
LOCK_AFTER, LOCK_SECONDS = 5, 5 * 60
IP_LIMIT, IP_WINDOW = 60, 10 * 60      # 한 곳(주소)에서 10분에 60번 넘게 틀리면 그곳을 10분 막는다(여러 아이디를 번갈아 시도하는 것 막기).
                                       # 클라우드에서는 학교 전체가 한 주소로 보이므로 비밀번호 나눠 주는 날 막히지 않을 만큼 둔다


def ensure(con):
    con.executescript(SCHEMA)
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='assignments_once'").fetchone():
        # 반·과목이 빈 칸이면 UNIQUE가 걸리지 않아 같은 일이 두 줄 생기던 것을 정리하고 막는다
        key = "user_id, school_year, kind, grade, IFNULL(class, 0), IFNULL(subject, '')"
        con.execute(f"DELETE FROM assignments WHERE id NOT IN (SELECT MIN(id) FROM assignments GROUP BY {key})")
        con.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS assignments_once ON assignments ({key})")
        con.commit()


def now():
    return datetime.now().isoformat(timespec="seconds")


# ---------- 비밀번호 ----------

def hash_pw(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, ITER)
    return f"pbkdf2${ITER}${salt.hex()}${dk.hex()}"


def check_pw(pw: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(got.hex(), dk)
    except (ValueError, TypeError):
        return False


def _valid_pw(pw: str):
    if len(pw or "") < MIN_PW:
        raise ValueError(f"비밀번호는 {MIN_PW}자 이상이어야 합니다")


def temp_password() -> str:
    # 헷갈리는 글자(0/O, 1/l/I)는 뺀다
    abc = "abcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(abc) for _ in range(10))


# ---------- 계정 ----------

def add_user(con, login, name, password, is_admin=False, must_change=True) -> int:
    login = (login or "").strip()
    if not login or not (name or "").strip():
        raise ValueError("아이디와 이름을 적어 주세요")
    _valid_pw(password)
    if con.execute("SELECT 1 FROM users WHERE login=?", (login,)).fetchone():
        raise ValueError(f"이미 있는 아이디입니다: {login}")
    cur = con.execute("INSERT INTO users (login, name, pw_hash, is_admin, must_change, created_at) VALUES (?,?,?,?,?,?)",
                      (login, name.strip(), hash_pw(password), int(is_admin), int(must_change), now()))
    con.commit()
    return cur.lastrowid


def set_password(con, user_id, password, must_change=False):
    _valid_pw(password)
    con.execute("UPDATE users SET pw_hash=?, must_change=? WHERE id=?", (hash_pw(password), int(must_change), user_id))
    con.commit()


def get_user(con, user_id):
    r = con.execute("SELECT id, login, name, is_admin, must_change, active FROM users WHERE id=?", (user_id,)).fetchone()
    if not r:
        return None
    u = dict(zip(("id", "login", "name", "is_admin", "must_change", "active"), r))
    u["assignments"] = [dict(zip(("id", "year", "kind", "grade", "class", "subject"), a)) for a in con.execute(
        "SELECT id, school_year, kind, grade, class, subject FROM assignments WHERE user_id=? ORDER BY school_year DESC, kind, grade, class",
        (user_id,))]
    u["scope"] = get_scope(con)
    return u


def get_scope(con) -> str:
    r = con.execute("SELECT value FROM settings WHERE key='view_scope'").fetchone()
    return r[0] if r and r[0] in SCOPES else DEFAULT_SCOPE


def get_school(con) -> dict:
    """첫 화면에 적는 학교 이름과 한 줄 소개(관리자가 정한다). 없으면 빈 글."""
    got = dict(con.execute("SELECT key, value FROM settings WHERE key IN ('school_name', 'school_line')").fetchall())
    return {"name": got.get("school_name", ""), "line": got.get("school_line", "")}


def set_school(con, name: str, line: str):
    for k, v, limit in (("school_name", name, 30), ("school_line", line, 80)):
        v = " ".join(str(v or "").split())[:limit]
        con.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, v))
    con.commit()


def set_scope(con, scope: str):
    if scope not in SCOPES:
        raise ValueError("보기 범위는 학년별 또는 전교생만 고를 수 있습니다")
    con.execute("INSERT INTO settings (key, value) VALUES ('view_scope', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (scope,))
    con.commit()


def _admins_left(con, except_id):
    return con.execute("SELECT COUNT(*) FROM users WHERE is_admin=1 AND active=1 AND id<>?", (except_id,)).fetchone()[0]


def set_active(con, user_id, active: bool):
    if not active and _admins_left(con, user_id) == 0 and get_user(con, user_id)["is_admin"]:
        raise ValueError("마지막 관리자 계정은 막을 수 없습니다")
    con.execute("UPDATE users SET active=? WHERE id=?", (int(active), user_id))
    con.commit()


def set_admin(con, user_id, is_admin: bool):
    if not is_admin and _admins_left(con, user_id) == 0:
        raise ValueError("관리자가 한 명은 있어야 합니다")
    con.execute("UPDATE users SET is_admin=? WHERE id=?", (int(is_admin), user_id))
    con.commit()


def job_text(a) -> str:
    return f"{a['year']}학년도 {a['grade']}학년" + (f" {a['class']}반" if a["class"] else "") + f" {a['kind']}" + (f"({a['subject']})" if a["subject"] else "")


def unassign(con, assignment_id) -> str | None:
    """맡은 일 하나를 뺀다. 무엇을 뺐는지(선생님 이름 · 맡은 일)를 돌려준다."""
    r = con.execute("SELECT u.name, a.school_year, a.kind, a.grade, a.class, a.subject FROM assignments a JOIN users u ON u.id=a.user_id "
                    "WHERE a.id=?", (int(assignment_id),)).fetchone()
    con.execute("DELETE FROM assignments WHERE id=?", (int(assignment_id),))
    con.commit()
    return f"{r[0]} · {job_text(dict(zip(('year', 'kind', 'grade', 'class', 'subject'), r[1:])))}" if r else None


def parse_pasted(text: str) -> list[dict]:
    """엑셀에서 복사해 붙여 넣은 표(탭 구분) 또는 CSV 글. 첫 줄이 머리말(아이디, 이름, …)이면 그대로, 아니면 양식 순서로 읽는다."""
    lines = [ln for ln in (text or "").replace("\r\n", "\n").split("\n") if ln.strip()]
    if not lines:
        return []
    delim = "\t" if "\t" in lines[0] else ","
    rows = list(csv.reader(lines, delimiter=delim))
    head = [h.strip() for h in rows[0]]
    if "아이디" in head:
        keys, rows = head, rows[1:]
    else:
        keys = list(TEACHER_COLS)
    return [dict(zip(keys, r)) for r in rows]


def users(con):
    return [get_user(con, i) for (i,) in con.execute("SELECT id FROM users ORDER BY id")]


def assign(con, user_id, year, kind, grade, cls=None, subject=None):
    if kind not in KINDS:
        raise ValueError(f"구분은 {', '.join(KINDS)} 중 하나입니다: {kind}")
    if not 2000 <= int(year) <= 2100 or not 1 <= int(grade) <= 3:
        raise ValueError("학년도는 2026처럼, 학년은 1~3으로 적어 주세요")
    if cls is not None and not 1 <= int(cls) <= 30:
        raise ValueError("반은 1~30으로 적어 주세요")
    if kind in ("담임", "교과") and cls is None:
        raise ValueError(f"{kind}은(는) 반을 적어야 합니다")
    if kind == "교과" and not subject:
        raise ValueError("교과는 과목을 적어야 합니다")
    if kind != "교과":
        subject = None
    if kind == "학년":
        cls = None
    con.execute("INSERT OR IGNORE INTO assignments (user_id, school_year, kind, grade, class, subject) VALUES (?,?,?,?,?,?)",
                (user_id, int(year), kind, int(grade), None if cls is None else int(cls), subject))
    con.commit()


TEACHER_COLS = ("아이디", "이름", "학년도", "구분", "학년", "반", "과목")


def import_teachers(con, rows: list[dict]) -> dict:
    """교사 명단(한 줄에 맡은 일 하나). 처음 보는 아이디는 계정을 만들고 임시 비밀번호를 돌려준다.
    반 칸에는 '1,3,5'처럼 여러 반을 적을 수 있다(교과)."""
    created, assigned, problems = [], 0, []
    for i, r in enumerate(rows, start=2):
        r = {k: (v or "").strip() for k, v in r.items() if k}
        login, name = r.get("아이디", ""), r.get("이름", "")
        if not login:
            continue
        try:
            if r.get("구분"):          # 계정을 만들기 전에 줄 내용부터 확인(틀린 줄로 계정만 생기지 않게)
                if r["구분"] not in KINDS:
                    raise ValueError(f"구분은 {', '.join(KINDS)} 중 하나입니다: {r['구분']}")
                if not 2000 <= int(r["학년도"]) <= 2100 or not 1 <= int(r["학년"]) <= 3:
                    raise ValueError("학년도는 2026처럼, 학년은 1~3으로 적어 주세요")
                cls_ = [c for c in r.get("반", "").replace(" ", "").split(",") if c]
                if any(not 1 <= int(c) <= 30 for c in cls_):
                    raise ValueError("반은 1~30으로 적어 주세요")
                if r["구분"] in ("담임", "교과") and not cls_:
                    raise ValueError(f"{r['구분']}은(는) 반을 적어야 합니다")
                if r["구분"] == "교과" and not r.get("과목"):
                    raise ValueError("교과는 과목을 적어야 합니다")
            row = con.execute("SELECT id FROM users WHERE login=?", (login,)).fetchone()
            if row:
                uid_ = row[0]
            else:
                pw = temp_password()
                uid_ = add_user(con, login, name or login, pw)
                created.append({"아이디": login, "이름": name, "임시비밀번호": pw})
            if r.get("구분"):
                classes = [c for c in r.get("반", "").replace(" ", "").split(",") if c] or [None]
                for c in classes:
                    assign(con, uid_, int(r["학년도"]), r["구분"], int(r["학년"]), None if c is None else int(c), r.get("과목") or None)
                    assigned += 1
        except KeyError as e:
            problems.append(f"{i}번째 줄({login}): {e} 칸이 비었습니다")
        except ValueError as e:
            msg = str(e) if any("가" <= ch <= "힣" for ch in str(e)) else "학년도·학년·반은 숫자로 적어 주세요"
            problems.append(f"{i}번째 줄({login}): {msg}")
    return {"created": created, "assigned": assigned, "problems": problems}


def read_teacher_csv(path) -> list[dict]:
    for enc in ("utf-8-sig", "cp949"):
        try:
            with open(path, encoding=enc, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
    raise ValueError("CSV 글자 형식을 읽지 못했습니다(UTF-8 또는 엑셀 기본 형식으로 저장해 주세요)")


# ---------- 로그인과 세션 ----------

_DUMMY = hash_pw("not-a-real-password")


class Sessions:
    """로그인한 선생님을 기억한다. 메모리에만 두므로 프로그램을 다시 켜면 모두 다시 로그인한다."""

    def __init__(self, clock=time.monotonic):
        self._s, self._fail, self._lock, self.clock = {}, {}, threading.Lock(), clock
        self._ipfail = {}

    def login(self, con, login, password, ip=None):
        """성공하면 (세션값, 사용자), 실패하면 ValueError(안내 문장)."""
        login = (login or "").strip()
        t = self.clock()
        with self._lock:
            if ip:
                c, start = self._ipfail.get(ip, (0, t))
                if t - start > IP_WINDOW:
                    c, start = 0, t
                    self._ipfail.pop(ip, None)
                if c >= IP_LIMIT:
                    raise ValueError("이 곳에서 로그인 실패가 너무 많아 잠시 막았습니다. 10분 뒤에 다시 해 주세요.")
            n, until = self._fail.get(login, (0, 0))
            if until > t:
                raise ValueError(f"비밀번호를 여러 번 틀려 잠시 잠겼습니다. {int(until - t) // 60 + 1}분 뒤에 다시 해 주세요.")
        r = con.execute("SELECT id, pw_hash, active FROM users WHERE login=?", (login,)).fetchone()
        # 없는 아이디도 같은 시간이 걸리게 한다(응답 시간으로 아이디가 있는지 알 수 없게)
        ok = check_pw(password or "", r[1] if r else _DUMMY)
        if not r or not r[2] or not ok:
            with self._lock:
                # 동시에 여러 번 틀려도 빠짐없이 센다(잠금을 피하지 못하게): 지금 값을 다시 읽어 늘린다
                n, until = self._fail.get(login, (0, 0))
                n += 1
                self._fail[login] = (0, t + LOCK_SECONDS) if n >= LOCK_AFTER else (n, 0)
                if ip:
                    c, start = self._ipfail.get(ip, (0, t))
                    self._ipfail[ip] = (c + 1, start)
                if len(self._fail) > 5000:          # 오래된 기록이 끝없이 쌓이지 않게
                    for k in [k for k, (_, u) in self._fail.items() if u <= t][:2500]:
                        self._fail.pop(k, None)
            log(con, r[0] if r else None, "login_fail", detail=f"{login}" + (f" · {ip}" if ip else ""))
            raise ValueError("아이디 또는 비밀번호가 맞지 않습니다.")
        with self._lock:
            self._fail.pop(login, None)
            sid = secrets.token_urlsafe(32)
            self._s[sid] = {"user_id": r[0], "csrf": secrets.token_urlsafe(24), "seen": t}
        log(con, r[0], "login", detail=ip)
        return sid, get_user(con, r[0])

    def get(self, sid):
        """살아 있는 세션이면 {'user_id', 'csrf'}."""
        if not sid:
            return None
        t = self.clock()
        with self._lock:
            s = self._s.get(sid)
            if not s:
                return None
            if t - s["seen"] > IDLE_SECONDS:
                del self._s[sid]
                return None
            s["seen"] = t
            return dict(s)

    def logout(self, sid):
        with self._lock:
            self._s.pop(sid, None)

    def drop_user(self, user_id, keep=None):
        """그 선생님의 로그인을 모두 끝낸다(keep: 남겨 둘 세션 하나)."""
        with self._lock:
            for k in [k for k, v in self._s.items() if v["user_id"] == user_id and k != keep]:
                del self._s[k]


def log(con, user_id, action, uid=None, detail=None):
    con.execute("INSERT INTO audit (at, user_id, action, uid, detail) VALUES (?,?,?,?,?)", (now(), user_id, action, uid, detail))
    con.commit()


ACTION_NAME = {"view": "학생 카드 열람", "denied": "열람 거절", "login": "로그인", "login_fail": "로그인 실패", "logout": "로그아웃",
               "password": "비밀번호 바꿈", "opinion": "의견 저장", "counsel": "상담 기록 저장", "counsel_delete": "상담 기록 지움",
               "counsel_restore": "상담 기록 되살림", "admin": "계정 관리", "upload": "자료 올리기", "letter": "가정 통신문",
               "class": "반 화면 열람", "class_denied": "반 화면 거절", "save_denied": "저장 거절", "upload_fail": "올리기 실패",
               "brief": "상담 한 장", "target": "관심 대학 저장", "goal": "관심 전형 고침",
               "survey": "학생 조사 저장", "survey_view": "반 학생 조사 봄", "survey_file": "반 학생 조사 엑셀 받음",
               "applied": "지원·결과 고침", "applied_view": "지원·결과 모아 봄", "applied_file": "반 지원·결과 엑셀 받음", "board": "반 상담 진행판 봄", "brief_all": "반 전체 상담 한 장 봄"}


def audit_rows(con, limit=200, uid=None, user_id=None, action=None):
    """열람 기록(최근 것부터). 학생 이름은 가장 최근 명부의 이름."""
    where, args = [], []
    for col, v in (("a.uid", uid), ("a.user_id", user_id), ("a.action", action)):
        if v not in (None, ""):
            where.append(f"{col}=?")
            args.append(v)
    q = ("SELECT a.at, u.name, u.login, a.action, a.uid, a.detail, "
         "(SELECT name FROM enrollments e WHERE e.uid=a.uid ORDER BY school_year DESC LIMIT 1) "
         "FROM audit a LEFT JOIN users u ON u.id=a.user_id " + (("WHERE " + " AND ".join(where) + " ") if where else "")
         + "ORDER BY a.id DESC LIMIT ?")
    keys = ("at", "name", "login", "action", "uid", "detail", "student")
    return [dict(zip(keys, r)) for r in con.execute(q, tuple(args) + (int(limit),))]


# ---------- 권한 ----------

def _enrollments(con, uid):
    return con.execute("SELECT school_year, grade, class FROM enrollments WHERE uid=?", (uid,)).fetchall()


def _matches(a, y, g, c):
    if a["year"] != y or a["grade"] != g:
        return False
    return a["kind"] == "학년" or a["class"] == c


def _active(user) -> bool:
    return bool(user) and bool(user.get("active", 1))


def _sees_all(user) -> bool:
    return bool(user["is_admin"]) or user.get("scope", DEFAULT_SCOPE) == "all"


def _my_grades(user) -> set[tuple]:
    """맡은 일이 있는 (학년도, 학년). 담임·교과·학년부장 모두."""
    return {(a["year"], a["grade"]) for a in user.get("assignments", [])}


def can_view_student(con, user, uid) -> bool:
    """학년별: 학생이 다닌 (학년도, 학년) 가운데 하나라도 선생님이 맡은 (학년도, 학년)이면 본다. 전교생: 모두 본다."""
    if not _active(user) or con.execute("SELECT 1 FROM students WHERE uid=?", (uid,)).fetchone() is None:
        return False
    if _sees_all(user):
        return True
    mine = _my_grades(user)
    return any((y, g) in mine for y, g, _ in _enrollments(con, uid))


def can_view_class(user, y, g, c) -> bool:
    return _active(user) and (_sees_all(user) or (y, g) in _my_grades(user))


def _latest(con, uid):
    return con.execute("SELECT school_year, grade, class FROM enrollments WHERE uid=? ORDER BY school_year DESC LIMIT 1",
                       (uid,)).fetchone()


def can_see_counsels(con, user, uid) -> bool:
    """상담 기록: 지금 학년의 담임·학년부장, 관리자."""
    if not _active(user):
        return False
    if user["is_admin"]:
        return True
    cur = _latest(con, uid)
    return bool(cur) and can_see_class_counsels(user, *cur)


def can_write_counsels(con, user, uid) -> bool:
    cur = _latest(con, uid)
    return _active(user) and bool(cur) and is_homeroom(user, *cur)


def can_see_class_counsels(user, y, g, c) -> bool:
    if not _active(user):
        return False
    return bool(user["is_admin"]) or any(a["kind"] in ("담임", "학년") and _matches(a, y, g, c) for a in user["assignments"])


def is_homeroom(user, y, g, c) -> bool:
    return bool(user) and any(a["kind"] == "담임" and _matches(a, y, g, c) for a in user["assignments"])


def my_classes(user) -> set[tuple]:
    """맡은 반(담임·교과)과 맡은 학년: 첫 화면에서 먼저 보여 준다."""
    out = set()
    for a in (user or {}).get("assignments", []):
        out.add((a["year"], a["grade"], a["class"]))
    return out


def opinion_roles(con, user, uid, year) -> list[tuple[str, str | None]]:
    """이 학년도에 이 학생에게 쓸 수 있는 의견: [('담임', None)] 또는 [('교과', '수학'), …]."""
    if not user:
        return []
    out = []
    for y, g, c in _enrollments(con, uid):
        if y != int(year):
            continue
        for a in user["assignments"]:
            if a["kind"] in ("담임", "교과") and _matches(a, y, g, c):
                k = (a["kind"], a["subject"])
                if k not in out:
                    out.append(k)
    return sorted(out, key=lambda k: (k[0] != "담임", k[1] or ""))


def visible_classes(con, user, rows):
    """insights.classes 결과 중 이 선생님이 볼 수 있는 반만."""
    return [r for r in rows if can_view_class(user, r[0], r[1], r[2])]


# ---------- 명령줄: 관리자 계정·교사 명단 ----------

def _main(argv):
    import getpass
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    import store
    db = store.DEFAULT_DB
    if "--db" in argv:
        i = argv.index("--db")
        db = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    con = store.connect(db)
    cmd = argv[0] if argv else ""
    if cmd == "admin":
        print("관리자 계정을 만듭니다(정보부장 등). 학생 자료 전체와 계정 관리 권한이 있습니다.")
        login = input("아이디: ").strip()
        name = input("이름: ").strip()
        pw = getpass.getpass(f"비밀번호({MIN_PW}자 이상, 화면에 보이지 않음): ")
        if pw != getpass.getpass("비밀번호 한 번 더: "):
            print("두 비밀번호가 다릅니다. 다시 해 주세요.")
            return 1
        try:
            add_user(con, login, name, pw, is_admin=True, must_change=False)
        except ValueError as e:
            print(f"만들지 못했습니다: {e}")
            return 1
        print(f"관리자 계정을 만들었습니다: {login}")
    elif cmd == "teachers":
        rows = read_teacher_csv(argv[1])
        rep = import_teachers(con, rows)
        print(f"맡은 일 {rep['assigned']}건 저장, 새 계정 {len(rep['created'])}개")
        for p in rep["problems"]:
            print("  확인 필요:", p)
        if rep["created"]:
            out = Path(db).parent / f"임시비밀번호_{datetime.now():%Y%m%d_%H%M%S}.csv"
            with open(out, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["아이디", "이름", "임시비밀번호"])
                w.writeheader()
                w.writerows(rep["created"])
            print(f"새 계정의 임시 비밀번호를 저장했습니다: {out}")
            print("선생님마다 따로 전하고, 다 전했으면 이 파일을 지워 주세요. 첫 로그인 때 비밀번호를 바꾸게 됩니다.")
    elif cmd == "reset":
        r = con.execute("SELECT id FROM users WHERE login=?", (argv[1],)).fetchone()
        if not r:
            print("그런 아이디가 없습니다.")
            return 1
        pw = temp_password()
        set_password(con, r[0], pw, must_change=True)
        print(f"{argv[1]} 임시 비밀번호: {pw}  (첫 로그인 때 바꾸게 됩니다)")
    elif cmd == "list":
        for u in users(con):
            jobs = ", ".join(f"{a['year']} {a['kind']} {a['grade']}학년" + (f" {a['class']}반" if a["class"] else "")
                             + (f" {a['subject']}" if a["subject"] else "") for a in u["assignments"])
            print(f"{u['login']:12} {u['name']:6} {'관리자 ' if u['is_admin'] else ''}{jobs}")
    else:
        print("사용법: accounts.py admin | teachers 명단.csv | reset 아이디 | list   [--db 경로]")
        return 1
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(_main(sys.argv[1:]))
