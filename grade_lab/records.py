"""담임·교과 의견과 상담 기록. AI는 쓰지 않는다. 선생님이 직접 쓴다.

- 의견: 학생·학년도·학기마다. 담임 의견(반에 하나)과 교과 의견(과목·선생님마다)이 있다.
  고쳐 쓸 때마다 새 판으로 저장하고 이전 판은 지우지 않는다(이력). 누가 썼는지 남긴다.
  학년이 바뀌어도 그대로 남아, 다음 담임이 학생 카드에서 이어 본다(따로 넘기지 않는다).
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
CREATE TABLE IF NOT EXISTS targets (          -- 관심 대학(담임이 상담하며 고름). 고칠 때마다 새 줄로 남긴다
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid TEXT NOT NULL REFERENCES students(uid),
  univs TEXT NOT NULL, memo TEXT NOT NULL DEFAULT '', author_id INTEGER, created_at TEXT NOT NULL
);
"""
TARGETS = ("학생", "학부모", "학생과 학부모")
METHODS = ("대면", "전화", "기타")
MAX_LEN = 5000


def _add_col(con, table, col, decl):
    if col not in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def ensure(con):
    import applied
    import goals
    import survey
    con.executescript(SCHEMA + goals.SCHEMA + survey.SCHEMA + applied.SCHEMA)
    # 교내 공유 이전에 만든 저장 파일에도 '누가 썼는지' 칸을 더한다(이전 글은 담임 의견, 쓴 사람 모름)
    _add_col(con, "opinions", "kind", "TEXT NOT NULL DEFAULT '담임'")
    _add_col(con, "opinions", "subject", "TEXT NOT NULL DEFAULT ''")
    _add_col(con, "opinions", "author_id", "INTEGER")
    _add_col(con, "counsels", "author_id", "INTEGER")
    con.commit()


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


# ---------- 의견 ----------

KINDS = ("담임", "교과")


def _who(kind, subject, author_id):
    """같은 의견으로 이어지는 범위: 담임 의견은 반에 하나(담임이 바뀌어도 이어 씀), 교과 의견은 과목·선생님마다."""
    if kind == "담임":
        return "kind='담임'", ()
    return "kind='교과' AND subject=? AND author_id IS ?", (subject or "", author_id)


def save_opinion(con, uid, year, semester, text, kind="담임", subject="", author_id=None) -> int | None:
    """새 판으로 저장한다. 마지막 판과 같으면 저장하지 않는다."""
    text = _clean(text)
    if int(semester) not in (1, 2):
        raise ValueError("학기는 1 또는 2")
    if kind not in KINDS:
        raise ValueError("의견 구분이 잘못되었습니다")
    if kind == "교과" and not subject:
        raise ValueError("교과 의견은 과목이 필요합니다")
    last = latest_opinion(con, uid, year, semester, kind, subject, author_id)
    if not last and not text:
        raise ValueError("의견을 적어 주세요")
    if last and last["text"] == text:
        return None
    cur = con.execute("INSERT INTO opinions (uid, school_year, semester, text, created_at, kind, subject, author_id) "
                      "VALUES (?,?,?,?,?,?,?,?)",
                      (uid, int(year), int(semester), text, now(), kind, subject if kind == "교과" else "", author_id))
    con.commit()
    return cur.lastrowid


def latest_opinion(con, uid, year, semester, kind="담임", subject="", author_id=None):
    w, args = _who(kind, subject, author_id)
    r = con.execute(f"SELECT id, text, created_at FROM opinions WHERE uid=? AND school_year=? AND semester=? AND {w} "
                    "ORDER BY id DESC LIMIT 1", (uid, int(year), int(semester)) + args).fetchone()
    return {"id": r[0], "text": r[1], "created_at": r[2]} if r else None


def opinion_history(con, uid):
    """모든 판(최근 것부터). 쓴 선생님 이름은 계정이 있으면 붙인다."""
    rows = con.execute("SELECT o.id, o.school_year, o.semester, o.text, o.created_at, o.kind, o.subject, o.author_id, u.name "
                       "FROM opinions o LEFT JOIN users u ON u.id=o.author_id WHERE o.uid=? ORDER BY o.id DESC", (uid,))
    keys = ("id", "year", "semester", "text", "created_at", "kind", "subject", "author_id", "author")
    return [dict(zip(keys, r)) for r in rows]


def latest_opinions(con, uid):
    """학기·구분·과목·선생님마다 마지막 판만(누적 의견 시간표용). 오래된 학기부터."""
    seen, out = set(), []
    for h in opinion_history(con, uid):
        k = (h["year"], h["semester"], h["kind"], h["subject"], h["author_id"] if h["kind"] == "교과" else None)
        if k not in seen:
            seen.add(k)
            out.append(h)
    return sorted(out, key=lambda h: (h["year"], h["semester"], h["kind"] != "담임", h["subject"]))


# ---------- 관심 대학 ----------

def save_targets(con, uid, univs, memo, author_id=None) -> bool:
    import admissions
    univs = [u for u in admissions.UNIVS if u in set(univs)]
    memo = _clean(memo, 200)
    old = targets(con, uid)
    if old and (old["univs"], old["memo"]) == (univs, memo) or (not old and not univs and not memo):
        return False
    con.execute("INSERT INTO targets (uid, univs, memo, author_id, created_at) VALUES (?,?,?,?,?)", (uid, "|".join(univs), memo, author_id, now()))
    con.commit()
    return True


def targets(con, uid) -> dict | None:
    r = con.execute("SELECT univs, memo, created_at FROM targets WHERE uid=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    return {"univs": [u for u in r[0].split("|") if u], "memo": r[1], "at": r[2]} if r else None


# ---------- 상담 기록 ----------

def save_counsel(con, uid, form: dict, counsel_id=None, author_id=None) -> int:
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
    if vals[6] and vals[6] < vals[0]:
        raise ValueError("다음 확인일이 상담한 날보다 앞섭니다")
    if counsel_id:
        cur = con.execute("UPDATE counsels SET day=?, target=?, method=?, topic=?, content=?, agreed=?, next_day=?, updated_at=? "
                          "WHERE id=? AND uid=? AND deleted=0", vals + (now(), int(counsel_id), uid))
        if cur.rowcount != 1:
            raise ValueError("고칠 상담 기록을 찾지 못했습니다")
        con.commit()
        return int(counsel_id)
    cur = con.execute("INSERT INTO counsels (uid, day, target, method, topic, content, agreed, next_day, created_at, updated_at, author_id) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (uid,) + vals + (now(), now(), author_id))
    con.commit()
    return cur.lastrowid


def delete_counsel(con, uid, counsel_id, restore=False):
    cur = con.execute("UPDATE counsels SET deleted=?, updated_at=? WHERE id=? AND uid=? AND deleted=?",
                      (0 if restore else 1, now(), int(counsel_id), uid, 1 if restore else 0))
    con.commit()
    if cur.rowcount != 1:
        raise ValueError("그 상담 기록을 찾지 못했습니다(이미 지웠거나 되살린 기록일 수 있습니다)")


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
