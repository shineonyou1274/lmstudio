"""관심 전형: 학생이 실제로 써 보려는 전형을 대학·전형·모집단위까지 골라, 무엇이 얼마나 모자라는지 본다.

- 모자란 등급: 마지막 모의에서 과목 등급을 가장 적게 올려 최저를 맞추는 길을 모두 따져 적은 것부터 보여 준다.
  '무엇이 쉬운지'는 자료로 알 수 없으므로 고르지 않는다(학생과 함께 정한다).
- 합격 가능성은 계산하지 않는다.
"""
from __future__ import annotations

import html
import json
import re
from collections import Counter
from itertools import combinations_with_replacement

import admissions
import records
import rural

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731
MAX = 6            # 수시 지원 횟수(6회)만큼
AREAS = ("국어", "수학", "영어", "사회", "과학", "한국사")
SCHEMA = """
CREATE TABLE IF NOT EXISTS goals (            -- 관심 전형. 고칠 때마다 새 줄로 남긴다
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid TEXT NOT NULL REFERENCES students(uid),
  items TEXT NOT NULL, author_id INTEGER, created_at TEXT NOT NULL
);
"""
CSS = """
.goals{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:12px;margin-top:10px}
.gcard{border:1px solid var(--line);border-top:4px solid var(--navy);border-radius:14px;padding:14px 16px;background:var(--surface);min-width:0}
.gcard h4{margin:0;font-size:17px}.gcard .nm{color:var(--ink-2);font-size:13px;margin:2px 0 8px}
.gcard .big{font-size:19px;font-weight:700;margin:6px 0 2px}.gcard .big.ok{color:var(--navy)}.gcard .big.no{color:var(--rose)}
.gcard dl{margin:8px 0 0;display:grid;grid-template-columns:82px minmax(0,1fr);gap:4px 10px;font-size:13.5px}.gcard dt{color:var(--muted)}.gcard dd{margin:0}
.gcard .ways{margin:4px 0 0;padding-left:18px;font-size:13.5px;line-height:1.7}
"""


def key(r, label):
    return "|".join((r["univ"], r["name"], label))


def options():
    """[(대학, [(값, 보이는 글)])] — 고를 수 있는 전형 모두."""
    out = []
    for u in admissions.UNIVS:
        xs = [(key(r, label), f"{r['track'].replace('학생부', '')} · {r['name']} · {label}") for r in admissions.RULES if r["univ"] == u for label, _ in r["rules"]]
        if xs:
            out.append((u, xs))
    return out


def load(con, uid) -> list[dict]:
    r = con.execute("SELECT items FROM goals WHERE uid=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    return json.loads(r[0]) if r else []


def _write(con, uid, items, author_id):
    con.execute("INSERT INTO goals (uid, items, author_id, created_at) VALUES (?,?,?,?)", (uid, json.dumps(items, ensure_ascii=False), author_id, records.now()))
    con.commit()


def add(con, uid, k, dept, author_id=None):
    if k not in {v for _, xs in options() for v, _ in xs}:
        raise ValueError("전형을 골라 주세요.")
    item = {"key": k, "dept": records._clean(dept, 40)}
    items = load(con, uid)
    if item in items:
        raise ValueError("이미 담은 전형입니다.")
    if len(items) >= MAX:
        raise ValueError(f"관심 전형은 {MAX}개까지 담을 수 있습니다. 하나를 뺀 뒤 담아 주세요.")
    _write(con, uid, items + [item], author_id)


def remove(con, uid, k, dept, author_id=None):
    items = load(con, uid)
    left = [i for i in items if (i["key"], i["dept"]) != (k, dept or "")]
    if len(left) == len(items):
        raise ValueError("이미 뺀 전형입니다.")
    _write(con, uid, left, author_id)


def ways(rule, grades, most=6):
    """등급을 모두 합해 가장 적게 올려 최저를 맞추는 길 [{과목: (지금, 목표)}]. 이미 맞췄거나 길이 없으면 []."""
    have = {a: g for a, g in grades.items() if g}
    if rule is None or admissions.judge(rule, grades)[0] is not False:
        return []
    for k in range(1, most + 1):
        found = []
        for combo in combinations_with_replacement(sorted(have, key=AREAS.index), k):
            n = Counter(combo)
            if any(have[a] - c < 1 for a, c in n.items()):
                continue
            if admissions.judge(rule, {**grades, **{a: have[a] - c for a, c in n.items()}})[0]:
                found.append({a: (have[a], have[a] - c) for a, c in n.items()})
        if found:
            # 한 과목을 한꺼번에 많이 올리는 길보다 여러 과목을 조금씩 올리는 길을 앞에
            return sorted(found, key=lambda w: (max(a - b for a, b in w.values()), len(w)))
    return []


def last_grades(mocks):
    """성적이 있는 마지막 모의 (이름, 영역별 등급)."""
    for m in reversed(mocks):
        A = {a: (m["areas"].get(a) or {}).get("grade") for a in AREAS}
        if any(A.values()):
            return m["label"], A
    return None, {}


def _norm(s):
    return re.sub(r"(학과|학부|전공|계열|대학|과|부)$", "", re.sub(r"[\s·()]", "", s or ""))


def build(items, adm, urows, mocks) -> list[dict]:
    """담은 전형마다 카드에 쓸 값."""
    out = []
    label, grades = last_grades(mocks)
    for it in items:
        d = {"key": it["key"], "dept": it["dept"], "univ": it["key"].split("|")[0], "name": it["key"].split("|")[1], "label": it["key"].split("|")[2]}
        out.append(d)
        g, ln = next(((g, ln) for g in adm["groups"] for ln in g["lines"] if key(g["r"], ln["label"]) == it["key"]), (None, None))
        if not g:
            d["gone"] = True           # 해가 바뀌어 전형 이름이 달라진 경우
            continue
        row = next((r for r in urows if (r["univ"], r["name"]) == (d["univ"], d["name"])), None)
        last = ln["hist"][-1] if ln["hist"] else None
        w = ways(ln["rule"], grades)
        dept = _norm(d["dept"])
        d.update(track=g["r"]["track"], rule=ln["rule"], text=ln["text"], met=ln["met"], n=ln["n"], last=last, when=label, ways=w,
                 up=sum(a - b for a, b in w[0].values()) if w else None, score=row["score"] if row and row["first"] and row["type"] == "교과" else None,
                 units=[u for u in g["units"] if len(dept) >= 2 and dept in _norm(u["name"])][:3], has_units=bool(g["units"]))
    return out


def way_text(w):
    return ", ".join(f"{a} {x}→{y}등급" for a, (x, y) in w.items())


def state(d):
    """한 줄 결론 (글, ok 여부)."""
    if d.get("gone"):
        return "올해 전형 자료에 없음", None
    if d["rule"] is None:
        return "수능 최저 없음", None
    if not d["last"]:
        return "모의고사 성적 없음", None
    if d["last"]["ok"] is None:
        return d["last"]["how"], None
    if d["last"]["ok"]:
        return "마지막 모의로는 최저를 맞춤", True
    return (f"{d['up']}등급 더 올리면 맞춤" if d["up"] else "아직 많이 모자람"), False


def _card(d, farm, tools):
    text, ok = state(d)
    head = (f"<div class='gcard'><div style='display:flex;justify-content:space-between;gap:8px'><h4>{E(d['univ'])}{' ' + E(d['dept']) if d['dept'] else ''}</h4>{tools}</div>"
            f"<div class='nm'>{E(d.get('track', ''))} · {E(d['name'])} · {E(d['label'])}</div>"
            f"<div class='big{'' if ok is None else ' ok' if ok else ' no'}'>{E(text)}</div>")
    if d.get("gone"):
        return head + "<p class='sub'>전형 이름이나 모집단위가 바뀌었습니다. 뺀 뒤 다시 골라 주세요.</p></div>"
    if d["ways"]:
        more = len(d["ways"]) - 4
        head += ("<ul class='ways'>" + "".join(f"<li>{E(way_text(w))}</li>" for w in d["ways"][:4])
                 + (f"<li class='na'>그 밖에 {more}가지</li>" if more > 0 else "") + "</ul>")
    dl = ""
    if d["rule"] is not None:
        dl += f"<dt>최저</dt><dd>{E(d['text'])}</dd>"
        if d["n"]:
            dl += f"<dt>최근 모의</dt><dd>{d['n']}회 중 {d['met']}회 맞춤 · 마지막 {E(d['when'])}</dd>"
    if d["score"]:
        dl += f"<dt>교과 점수</dt><dd>{d['score']}</dd>"
    for u in d["units"]:
        cut = u["c2"] if u["c2"] is not None else u["c1"]
        dl += f"<dt>지난 등록자</dt><dd>{E(u['name'])} {'70%' if u['c2'] is not None else '50%'}컷 {cut}등급({u['year']}, 9등급) · <b>{E(u['v'])}</b></dd>"
    if d["has_units"] and d["dept"] and not d["units"]:
        dl += "<dt>지난 등록자</dt><dd class='na'>같은 이름의 학과를 찾지 못함</dd>"
    if farm:
        dl += f"<dt>농어촌</dt><dd>{E(farm)}</dd>"
    return head + (f"<dl>{dl}</dl>" if dl else "") + "</div>"


def html_(cards, uid, csrf=None, saved=None):
    """csrf: 담고 뺄 수 있는 선생님이면 요청 비밀값."""
    note = {"g1": "관심 전형에 담았습니다.", "g2": "관심 전형에서 뺐습니다."}.get(saved)
    hid = f"<input type='hidden' name='token' value='{E(csrf)}'><input type='hidden' name='uid' value='{E(uid)}'>"
    farm = {}
    data = rural.load()
    for d in cards:
        rows = [r for r in data["rows"] if r["when"] == "수시" and rural.alumni.pane_of(r["univ"]) == d["univ"] and d["univ"] != "교대"]
        farm[d["univ"]] = (f"{data['year']}학년도에 " + " · ".join(f"{r['type']} {r['n']}명" for r in rows) + " 선발") if rows else ""
    out = "".join(_card(d, farm[d["univ"]], "" if not csrf else
                        f"<form method='post' action='/goal/remove'>{hid}<input type='hidden' name='key' value='{E(d['key'])}'><input type='hidden' name='dept' value='{E(d['dept'])}'>"
                        f"<button class='linkbtn' type='submit' aria-label='{E(d['univ'])} {E(d['dept'])} 빼기'>빼기</button></form>") for d in cards)
    form = ""
    if csrf and len(cards) < MAX:
        opts = "".join(f"<optgroup label='{E(u)}'>" + "".join(f"<option value='{E(v)}'>{E(u)} · {E(t)}</option>" for v, t in xs) + "</optgroup>" for u, xs in options())
        form = (f"<form method='post' action='/goal/add' style='display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;margin-top:12px'>{hid}"
                f"<label style='flex:2 1 280px;margin:0;min-width:0'>대학 · 전형 · 모집단위<select name='key' required style='width:100%'><option value=''>고르기</option>{opts}</select></label>"
                "<label style='flex:1 1 150px;margin:0'>학과(적으면 지난 등록자 내신도 나옴)<input type='text' name='dept' maxlength='40' placeholder='예: 간호학과'></label>"
                "<button class='btn' type='submit'>담기</button></form>")
    empty = "" if cards else "<p class='sub' style='margin:6px 0 0'>아직 담은 전형이 없습니다.</p>"
    return ((f"<div class='notice'>{note}</div>" if note else "") +
            f"<div class='card' id='goals' style='margin-top:12px'><b>관심 전형</b> <span class='na'>{len(cards)} / {MAX}</span>"
            "<p class='sub' style='margin:2px 0 0'>마지막 모의에서 <b>등급을 가장 적게 올려</b> 최저를 맞추는 길을 적었습니다. 어느 과목이 쉬운지는 학생과 함께 정해 주세요. "
            "고1·2 모의에는 졸업생이 없어 수능에서는 더 어려울 수 있습니다.</p>"
            f"{empty}<div class='goals'>{out}</div>{form}</div>")


def brief_table(cards):
    rows = ""
    for d in cards:
        rows += (f"<tr><td class='l'><b>{E(d['univ'])}</b> {E(d['dept'])}</td><td class='l'>{E(d['name'])}<br>{E(d['label'])}</td>"
                 f"<td class='l'><b>{E(state(d)[0])}</b>" + (f"<br>{E(' / '.join(way_text(w) for w in d['ways'][:2]))}" if d.get("ways") else "")
                 + f"</td><td>{str(d['met']) + '/' + str(d['n']) if d.get('n') else '—'}</td><td>{d.get('score') or '—'}</td></tr>")
    return f"<table><tr><th class='l'>대학 · 학과</th><th class='l'>전형</th><th class='l'>마지막 모의 기준</th><th>맞춘 회차</th><th>교과 점수</th></tr>{rows}</table>"
