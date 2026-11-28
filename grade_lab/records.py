"""담임 의견과 상담 기록. AI는 쓰지 않는다. 선생님이 직접 쓴다.

- 담임 의견: 학생·학년도·학기마다. 고쳐 쓸 때마다 새 판으로 저장하고 이전 판은 지우지 않는다(이력).
- 상담 기록: 날짜, 대상(학생/학부모/학생과 학부모), 방법(대면/전화/기타), 주제, 내용, 약속한 것, 다음 확인일.
  지울 때는 바로 없애지 않고 '지운 것'으로 표시한다(실수로 지운 것을 되살릴 수 있게).
"""
from __future__ import annotations

from datetime import date, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS opinions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid TEXT NOT NULL REFERENCES students(uid),
  school_year INTEGER NOT NULL, semester INTEGER NOT NULL,
  text TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS counsels (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid TEXT NOT NULL REFERENCES students(uid),
  day TEXT NOT NULL, target TEXT NOT NULL, method TEXT NOT NULL,
  topic TEXT NOT NULL, content TEXT NOT NULL, agreed TEXT NOT NULL DEFAULT '', next_day TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);
"""
TARGETS = ("학생", "학부모", "학생과 학부모")
METHODS = ("대면", "전화", "기타")
MAX_LEN = 5000


def ensure(con):
    con.executescript(SCHEMA)


def now():
    return datetime.now().isoformat(timespec="seconds")


def current_term(today: date | None = None) -> tuple[int, int]:
    """학년도와 학기. 3~8월은 1학기, 9~2월은 2학기(1·2월은 전 학년도)."""
    d = today or date.today()
    if d.month <= 2:
        return d.year - 1, 2
    return d.year, (1 if d.month <= 8 else 2)


def _clean(s, limit=MAX_LEN) -> str:
    s = (s or "").replace("\r\n", "\n").strip()
    if len(s) > limit:
        raise ValueError(f"글이 너무 깁니다({len(s)}자). {limit}자 이내로 써 주세요.")
    return s


def _day(s, required=True):
    s = (s or "").strip()
    if not s and not required:
        return None
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        raise ValueError(f"날짜 형식이 아닙니다: {s!r} (예: 2026-11-28)")


# ---------- 담임 의견 ----------

def save_opinion(con, uid, year, semester, text) -> int | None:
    """새 판으로 저장한다. 마지막 판과 같으면 저장하지 않는다."""
    text = _clean(text)
    if int(semester) not in (1, 2):
        raise ValueError("학기는 1 또는 2")
    last = latest_opinion(con, uid, year, semester)
    if last and last["text"] == text:
        return None
    cur = con.execute("INSERT INTO opinions (uid, school_year, semester, text, created_at) VALUES (?,?,?,?,?)",
                      (uid, int(year), int(semester), text, now()))
    con.commit()
    return cur.lastrowid


def latest_opinion(con, uid, year, semester):
    r = con.execute("SELECT id, text, created_at FROM opinions WHERE uid=? AND school_year=? AND semester=? "
                    "ORDER BY id DESC LIMIT 1", (uid, int(year), int(semester))).fetchone()
    return {"id": r[0], "text": r[1], "created_at": r[2]} if r else None


def opinion_history(con, uid):
    return [{"id": i, "year": y, "semester": s, "text": t, "created_at": c} for i, y, s, t, c in con.execute(
        "SELECT id, school_year, semester, text, created_at FROM opinions WHERE uid=? ORDER BY id DESC", (uid,))]


# ---------- 상담 기록 ----------

def save_counsel(con, uid, form: dict, counsel_id=None) -> int:
    target = form.get("target", "")
    method = form.get("method", "")
    if target not in TARGETS:
        raise ValueError("상담 대상을 고르세요")
    if method not in METHODS:
        raise ValueError("상담 방법을 고르세요")
    topic = _clean(form.get("topic"), 200)
    content = _clean(form.get("content"))
    if not topic or not content:
        raise ValueError("주제와 내용을 적어 주세요")
    vals = (_day(form.get("day")), target, method, topic, content, _clean(form.get("agreed"), 2000),
            _day(form.get("next_day"), required=False))
    if counsel_id:
        cur = con.execute("UPDATE counsels SET day=?, target=?, method=?, topic=?, content=?, agreed=?, next_day=?, updated_at=? "
                          "WHERE id=? AND uid=? AND deleted=0", vals + (now(), int(counsel_id), uid))
        if cur.rowcount != 1:
            raise ValueError("고칠 상담 기록을 찾지 못했습니다")
        con.commit()
        return int(counsel_id)
    cur = con.execute("INSERT INTO counsels (uid, day, target, method, topic, content, agreed, next_day, created_at, updated_at) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?)", (uid,) + vals + (now(), now()))
    con.commit()
    return cur.lastrowid


def delete_counsel(con, uid, counsel_id, restore=False):
    con.execute("UPDATE counsels SET deleted=?, updated_at=? WHERE id=? AND uid=?", (0 if restore else 1, now(), int(counsel_id), uid))
    con.commit()


def counsels(con, uid, include_deleted=False):
    rows = con.execute("SELECT id, day, target, method, topic, content, agreed, next_day, deleted, updated_at FROM counsels "
                       "WHERE uid=? " + ("" if include_deleted else "AND deleted=0 ") + "ORDER BY day DESC, id DESC", (uid,))
    keys = ("id", "day", "target", "method", "topic", "content", "agreed", "next_day", "deleted", "updated_at")
    return [dict(zip(keys, r)) for r in rows]


def due_followups(con, uids, today: date | None = None, within_days=7):
    """다음 확인일이 지났거나 within_days 안에 오는 상담(학생마다 가장 최근 기록 기준)."""
    d = today or date.today()
    out = []
    for uid in uids:
        r = con.execute("SELECT id, day, topic, next_day FROM counsels WHERE uid=? AND deleted=0 AND next_day IS NOT NULL "
                        "ORDER BY day DESC, id DESC LIMIT 1", (uid,)).fetchone()
        if not r:
            continue
        nd = date.fromisoformat(r[3])
        left = (nd - d).days
        if left <= within_days:
            out.append({"uid": uid, "id": r[0], "day": r[1], "topic": r[2], "next_day": r[3], "days_left": left})
    return sorted(out, key=lambda x: x["days_left"])


def counsel_counts(con, uids):
    q = ",".join("?" * len(uids)) or "''"
    return dict(con.execute(f"SELECT uid, COUNT(*) FROM counsels WHERE deleted=0 AND uid IN ({q}) GROUP BY uid", list(uids)))
