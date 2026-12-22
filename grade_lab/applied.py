"""지원·결과 관리. 학생이 실제로 어디에 지원했고 어떻게 됐는지 담임이 적어 두고, 해마다 쌓아 전형별·대학별로 모아 본다. AI는 쓰지 않는다.

  - 적는 사람: 지금 담임(상담 기록과 같은 기준). 보는 사람: 지금 담임·학년부장·관리자.
  - 지원을 적을 때 그때의 내신 평균과 최근 모의 평균을 함께 남긴다(나중에 '어느 내신대가 붙었나'를 보려고).
  - 모아 보기에는 이름이 없다. 내신 가운데값은 3건 이상일 때만 적는다(한두 명이면 누구인지 드러나므로).
  - 지운 지원은 줄을 없애지 않고 표시만 한다.
"""
from __future__ import annotations

import html
from statistics import median
from urllib.parse import quote

import records

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid TEXT NOT NULL REFERENCES students(uid),
  entry_year INTEGER NOT NULL,              -- 입학 학년도(2028학년도 입시면 2028)
  period TEXT NOT NULL, univ TEXT NOT NULL, dept TEXT, track TEXT NOT NULL, name TEXT,
  result TEXT NOT NULL, registered INTEGER NOT NULL DEFAULT 0, min_fail INTEGER NOT NULL DEFAULT 0,
  naesin REAL, scale INTEGER, mock REAL,    -- 적을 때의 내신 평균(몇 등급제인지)과 최근 모의 평균 등급
  author_id INTEGER, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS applications_uid ON applications(uid);
"""
PERIODS = ("수시", "정시 가군", "정시 나군", "정시 다군", "그 밖(횟수 제한 없음)")
TRACKS = ("학생부교과", "학생부종합", "논술", "실기·특기", "수능", "그 밖")
RESULTS = ("결과 전", "1단계 합격", "최종 합격", "추가 합격", "불합격", "지원 안 함")
PASS = ("최종 합격", "추가 합격")
MAX_SUSI = 6
SMALL = 3          # 이보다 적으면 내신 가운데값을 적지 않는다

CSS = """
.ap table{font-size:14px}.ap td,.ap th{vertical-align:middle}
.ap .res{display:inline-block;border-radius:999px;padding:3px 11px;font-size:12.5px;font-weight:600;white-space:nowrap;background:var(--grid);color:var(--ink-2)}
.ap .res.ok{background:var(--navy);color:#fff}.ap .res.no{background:var(--tag);color:var(--tag-ink)}.ap .res.mid{background:var(--up-bg);color:var(--ink)}
.ap .res.off{text-decoration:line-through;color:var(--muted)}
.ap form.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0}.ap form.row select{width:auto;max-width:150px}
.ap select,.ap input[type=text]{border:1px solid var(--line);border-radius:9px;padding:7px 9px;font:inherit;font-size:13.5px;background:var(--surface);color:var(--ink);max-width:100%}
.ap .add{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;align-items:end}
.ap .add label{font-size:12.5px;color:var(--muted);display:grid;gap:4px;margin:0}
.ap .ck{display:inline-flex;gap:5px;align-items:center;font-size:13px;color:var(--ink-2)}.ap .ck input{width:auto}
.ap .lnk{background:none;border:0;color:var(--muted);text-decoration:underline;cursor:pointer;font:inherit;font-size:12.5px;padding:0}
.apk{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:12px 0}
.apk>div{border:1px solid var(--line);border-radius:14px;background:var(--surface);padding:12px 14px}
.apk b{font-family:"Noto Serif KR","Batang",serif;font-size:26px}.apk span{display:block;font-size:12.5px;color:var(--muted)}
.apbar{display:flex;height:14px;border-radius:7px;overflow:hidden;background:var(--grid);min-width:120px}
.apbar i{display:block;height:100%}.apbar .ok{background:var(--navy)}.apbar .no{background:var(--rose)}.apbar .wait{background:var(--muted);opacity:.45}
.aplg{display:flex;gap:14px;flex-wrap:wrap;font-size:12.5px;color:var(--ink-2);margin:6px 0}.aplg i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.apst{display:flex;flex-wrap:wrap;gap:5px}
"""


def tone(r) -> str:
    return "ok" if r in PASS else "no" if r == "불합격" else "mid" if r == "1단계 합격" else "off" if r == "지원 안 함" else ""


def entry_year(school_year, grade) -> int:
    """지금 학년도·학년 → 입학 학년도. 2027학년도 3학년이면 2028."""
    return int(school_year) + (3 - int(grade)) + 1


def _pick(v, allowed, what):
    if v not in allowed:
        raise ValueError(f"{what}을(를) 골라 주세요.")
    return v


def add(con, uid, form, year, naesin=None, scale=None, mock=None, author_id=None) -> int:
    univ = records._clean(form.get("univ"), 40)
    if not univ:
        raise ValueError("대학 이름을 적어 주세요.")
    row = (uid, int(year), _pick(form.get("period"), PERIODS, "시기"), univ, records._clean(form.get("dept"), 40),
           _pick(form.get("track"), TRACKS, "전형 유형"), records._clean(form.get("name"), 40),
           _pick(form.get("result") or RESULTS[0], RESULTS, "결과"))
    dup = con.execute("SELECT 1 FROM applications WHERE uid=? AND entry_year=? AND period=? AND univ=? AND dept=? AND track=? AND name=? AND deleted=0",
                      row[:7]).fetchone()
    if dup:
        raise ValueError("이미 적은 지원입니다.")
    t = records.now()
    cur = con.execute("INSERT INTO applications (uid, entry_year, period, univ, dept, track, name, result, naesin, scale, mock, author_id, created_at, updated_at) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row + (naesin, scale, mock, author_id, t, t))
    con.commit()
    return cur.lastrowid


def update(con, uid, app_id, form) -> bool:
    r = con.execute("SELECT result, registered, min_fail FROM applications WHERE id=? AND uid=? AND deleted=0", (app_id, uid)).fetchone()
    if not r:
        raise ValueError("지운 지원이거나 없는 지원입니다.")
    new = (_pick(form.get("result"), RESULTS, "결과"), 1 if form.get("registered") else 0, 1 if form.get("min_fail") else 0)
    if new[1] and new[0] not in PASS:
        raise ValueError("등록은 합격한 지원에만 표시할 수 있습니다.")
    if tuple(r) == new:
        return False
    con.execute("UPDATE applications SET result=?, registered=?, min_fail=?, updated_at=? WHERE id=?", (*new, records.now(), app_id))
    con.commit()
    return True


def remove(con, uid, app_id, restore=False):
    n = con.execute("UPDATE applications SET deleted=?, updated_at=? WHERE id=? AND uid=?", (0 if restore else 1, records.now(), app_id, uid)).rowcount
    con.commit()
    if not n:
        raise ValueError("없는 지원입니다.")


COLS = ("id", "uid", "entry_year", "period", "univ", "dept", "track", "name", "result", "registered", "min_fail", "naesin", "scale", "mock", "deleted")


def load(con, uid, include_deleted=False) -> list[dict]:
    q = f"SELECT {', '.join(COLS)} FROM applications WHERE uid=?" + ("" if include_deleted else " AND deleted=0") + " ORDER BY entry_year DESC, period, id"
    return [dict(zip(COLS, r)) for r in con.execute(q, (uid,))]


def of_uids(con, uids) -> dict:
    out = {}
    uids = list(uids)
    for i in range(0, len(uids), 400):
        part = uids[i:i + 400]
        marks = ",".join("?" * len(part))
        for r in con.execute(f"SELECT {', '.join(COLS)} FROM applications WHERE deleted=0 AND uid IN ({marks}) ORDER BY period, id", part):
            d = dict(zip(COLS, r))
            out.setdefault(d["uid"], []).append(d)
    return out


def years(con) -> list[int]:
    return [y for (y,) in con.execute("SELECT DISTINCT entry_year FROM applications WHERE deleted=0 ORDER BY entry_year DESC")]


# ---------- 학생 카드 ----------

def _res(a):
    extra = (" · 등록" if a["registered"] else "") + (" · 최저 못 맞춤" if a["min_fail"] else "")
    return f"<span class='res {tone(a['result'])}'>{E(a['result'])}{extra}</span>"


def _what(a):
    return (f"<b>{E(a['univ'])}</b> {E(a['dept'])}<div class='na' style='font-size:12.5px'>{E(a['track'])}" + (f" · {E(a['name'])}" if a["name"] else "") + "</div>")


def tab_html(con, uid, year, csrf=None, saved=None, univs=()) -> str:
    """csrf가 있으면 적을 수 있다(담임)."""
    items = load(con, uid, include_deleted=bool(csrf))
    live = [a for a in items if not a["deleted"]]
    gone = [a for a in items if a["deleted"]]
    tok = f"<input type='hidden' name='token' value='{E(csrf)}'><input type='hidden' name='uid' value='{E(uid)}'>" if csrf else ""
    out = f"<div class='notice'>{E(saved)}</div>" if saved else ""
    susi = sum(1 for a in live if a["period"] == "수시" and a["entry_year"] == year and a["result"] != "지원 안 함")
    out += (f"<p class='sub'>{year}학년도 입시 · 실제로 원서를 낸 곳과 결과를 적습니다. 수시 {susi}/{MAX_SUSI}건"
            + (" · <b class='down'>수시는 6회까지입니다. 과기원·사관학교처럼 횟수에 들지 않는 곳은 시기를 '그 밖'으로 골라 주세요.</b>" if susi > MAX_SUSI else "")
            + " · 지금 담임·학년부장·관리자만 봅니다.</p>")
    if live:
        trs = ""
        for a in live:
            if csrf:
                opts = "".join(f"<option{' selected' if r == a['result'] else ''}>{r}</option>" for r in RESULTS)
                act = (f"<form class='row' method='post' action='/applied/update'>{tok}<input type='hidden' name='id' value='{a['id']}'>"
                       f"<select name='result' aria-label='결과'>{opts}</select>"
                       f"<label class='ck'><input type='checkbox' name='registered' value='1'{' checked' if a['registered'] else ''}>등록</label>"
                       f"<label class='ck'><input type='checkbox' name='min_fail' value='1'{' checked' if a['min_fail'] else ''}>최저 못 맞춤</label>"
                       "<button class='btn'>저장</button></form>")
                dele = (f"<form method='post' action='/applied/remove' style='margin:0'>{tok}<input type='hidden' name='id' value='{a['id']}'>"
                        "<button class='lnk'>지우기</button></form>")
            else:
                act, dele = "", ""
            snap = (f"내신 {a['naesin']:.2f}" if a["naesin"] is not None else "") + (f" · 모의 {a['mock']:.1f}" if a["mock"] is not None else "")
            trs += (f"<tr><td>{E(a['period'])}</td><td class='l'>{_what(a)}</td><td>{_res(a)}</td>"
                    f"<td class='na' style='font-size:12.5px'>{snap or '—'}</td>" + (f"<td class='l'>{act}</td><td>{dele}</td>" if csrf else "") + "</tr>")
        out += ("<div class='tablewrap'><table><tr><th>시기</th><th class='l'>대학 · 학과 · 전형</th><th>결과</th><th>적을 때 성적</th>"
                + ("<th class='l'>결과 고치기</th><th></th>" if csrf else "") + f"</tr>{trs}</table></div>")
    else:
        out += "<div class='placeholder'>아직 적은 지원이 없습니다.</div>"
    if csrf:
        sel = lambda n, xs: f"<select name='{n}'>" + "".join(f"<option>{x}</option>" for x in xs) + "</select>"  # noqa: E731
        dl = "".join(f"<option value='{E(u)}'>" for u in univs)
        out += (f"<h3 style='margin-top:20px'>지원 더하기</h3><form class='card add' method='post' action='/applied/add'>{tok}"
                f"<label>시기{sel('period', PERIODS)}</label>"
                f"<label>대학<input type='text' name='univ' maxlength='40' list='apuniv' required placeholder='예: 부산대'></label><datalist id='apuniv'>{dl}</datalist>"
                "<label>학과(모집단위)<input type='text' name='dept' maxlength='40' placeholder='예: 간호학과'></label>"
                f"<label>전형 유형{sel('track', TRACKS)}</label>"
                "<label>전형 이름<input type='text' name='name' maxlength='40' placeholder='예: 지역인재'></label>"
                f"<label>결과{sel('result', RESULTS)}</label>"
                "<div><button class='btn pri'>더하기</button></div></form>"
                "<p class='sub'>더할 때의 내신 평균과 최근 모의 평균이 함께 남습니다. 결과가 나오면 위 표에서 고치면 됩니다.</p>")
        if gone:
            lis = "".join(f"<li>{E(a['period'])} · {E(a['univ'])} {E(a['dept'])} · {E(a['track'])} "
                          f"<form method='post' action='/applied/restore' style='display:inline'>{tok}<input type='hidden' name='id' value='{a['id']}'>"
                          "<button class='lnk'>되살리기</button></form></li>" for a in gone)
            out += f"<details style='margin-top:10px'><summary class='sub'>지운 지원 {len(gone)}건</summary><ul>{lis}</ul></details>"
    return f"<div class='ap'>{out}</div>"


# ---------- 반 화면 ----------

def class_html(members, apps, y, g, c) -> str:
    """members: [{uid, name, number}] 볼 수 있는 학생만. apps: of_uids 결과."""
    alls = [a for m in members for a in apps.get(m["uid"], []) if a["result"] != "지원 안 함"]
    who = sum(1 for m in members if any(a["result"] != "지원 안 함" for a in apps.get(m["uid"], [])))
    passed = {m["uid"] for m in members if any(a["result"] in PASS for a in apps.get(m["uid"], []))}
    out = (f"<div class='apk'><div><b>{who}</b><span>{len(members)}명 가운데 지원을 적은 학생</span></div><div><b>{len(alls)}</b><span>지원 건수</span></div>"
           f"<div><b>{len(passed)}</b><span>한 곳 이상 합격한 학생</span></div>"
           f"<div><b>{sum(1 for a in alls if a['result'] in ('결과 전', '1단계 합격'))}</b><span>결과를 기다리는 지원</span></div></div>")
    trs = ""
    for m in members:
        xs = apps.get(m["uid"], [])
        chips = "".join(f"<span class='res {tone(a['result'])}' title='{E(a['period'])} · {E(a['track'])} · {E(a['result'])}'>{E(a['univ'])} {E(a['dept'])}"
                        + (" ✓" if a["result"] in PASS else " ✕" if a["result"] == "불합격" else "") + ("®" if a["registered"] else "") + "</span>" for a in xs)
        trs += (f"<tr><td>{m['number']}</td><td class='l'><a href='/student?uid={quote(m['uid'])}#applied'><b>{E(m['name'])}</b></a></td>"
                f"<td>{len([a for a in xs if a['period'] == '수시' and a['result'] != '지원 안 함'])}</td>"
                f"<td class='l'><div class='apst'>{chips or '<span class=na>—</span>'}</div></td></tr>")
    out += ("<div class='aplg'><span><i style='background:var(--navy)'></i>합격(✓)</span><span><i style='background:var(--tag)'></i>불합격(✕)</span>"
            "<span><i style='background:var(--up-bg)'></i>1단계 합격</span><span><i style='background:var(--grid)'></i>결과 전</span><span>® 등록</span></div>"
            f"<div class='tablewrap'><table><tr><th>번호</th><th class='l'>이름</th><th>수시</th><th class='l'>지원한 곳</th></tr>{trs}</table></div>"
            "<p class='sub'>이름을 누르면 학생 카드의 '지원 · 결과' 탭으로 갑니다. 지원은 담임이 학생 카드에서 적습니다.</p>")
    return f"<div class='ap'>{out}</div>"


# ---------- 학교 전체 모아 보기(이름 없음) ----------

def _med(xs):
    xs = [x for x in xs if x is not None]
    return median(xs) if len(xs) >= SMALL else None


def summary(con, year=None) -> dict:
    q = "SELECT entry_year, period, univ, dept, track, result, registered, min_fail, naesin, scale, uid FROM applications WHERE deleted=0 AND result!='지원 안 함'"
    rows = [dict(zip(("entry_year", "period", "univ", "dept", "track", "result", "registered", "min_fail", "naesin", "scale", "uid"), r))
            for r in con.execute(q + (" AND entry_year=?" if year else ""), (year,) if year else ())]

    def agg(xs):
        ok = [a for a in xs if a["result"] in PASS]
        no = [a for a in xs if a["result"] == "불합격"]
        return {"n": len(xs), "ok": len(ok), "no": len(no), "wait": len(xs) - len(ok) - len(no), "reg": sum(a["registered"] for a in xs),
                "min_fail": sum(a["min_fail"] for a in xs), "ok_med": _med([a["naesin"] for a in ok]), "no_med": _med([a["naesin"] for a in no])}

    def group(key):
        g = {}
        for a in rows:
            g.setdefault(key(a), []).append(a)
        return sorted(((k, agg(v)) for k, v in g.items()), key=lambda kv: (-kv[1]["n"], str(kv[0])))
    kind = lambda a: "정시" if a["period"].startswith("정시") else a["period"]  # noqa: E731
    return {"year": year, "all": agg(rows), "students": len({a["uid"] for a in rows}),
            "passed": len({a["uid"] for a in rows if a["result"] in PASS}),
            "by_track": group(lambda a: (kind(a), a["track"])), "by_univ": group(lambda a: a["univ"]),
            "scales": sorted({a["scale"] for a in rows if a["scale"]})}


def _bar(s):
    n = s["n"] or 1
    return (f"<div class='apbar' title='합격 {s['ok']} · 불합격 {s['no']} · 결과 전 {s['wait']}'><i class='ok' style='width:{100 * s['ok'] / n:.1f}%'></i>"
            f"<i class='no' style='width:{100 * s['no'] / n:.1f}%'></i><i class='wait' style='width:{100 * s['wait'] / n:.1f}%'></i></div>")


def _rows(items, name):
    trs = ""
    for k, s in items:
        done = s["ok"] + s["no"]
        rate = f"{100 * s['ok'] / done:.0f}%" if done >= SMALL else "—"
        f2 = lambda v: "—" if v is None else f"{v:.2f}"  # noqa: E731
        trs += (f"<tr><td class='l'><b>{E(name(k))}</b></td><td>{s['n']}</td><td>{s['ok']}</td><td>{s['no']}</td><td>{s['wait']}</td>"
                f"<td style='min-width:140px'>{_bar(s)}</td><td>{rate}</td><td>{f2(s['ok_med'])}</td><td>{f2(s['no_med'])}</td><td>{s['min_fail'] or '—'}</td><td>{s['reg'] or '—'}</td></tr>")
    return trs


def summary_html(s, all_years) -> str:
    pick = "".join(f"<a class='btn{' pri' if y == s['year'] else ''}' href='/applied?year={y}'>{y}학년도</a>" for y in all_years)
    pick += f"<a class='btn{'' if s['year'] else ' pri'}' href='/applied'>모든 해</a>"
    out = f"<div class='pn' style='margin:8px 0'>{pick}</div>"
    a = s["all"]
    if not a["n"]:
        return f"<div class='ap'>{out}<div class='placeholder'>아직 적은 지원이 없습니다. 담임이 학생 카드의 '지원 · 결과' 탭에서 적으면 여기에 모입니다.</div></div>"
    out += (f"<div class='apk'><div><b>{s['students']}</b><span>지원을 적은 학생</span></div><div><b>{a['n']}</b><span>지원 건수</span></div>"
            f"<div><b>{s['passed']}</b><span>한 곳 이상 합격한 학생</span></div><div><b>{a['min_fail']}</b><span>수능 최저를 못 맞춘 지원</span></div>"
            f"<div><b>{a['reg']}</b><span>등록</span></div></div>")
    head = ("<th>지원</th><th>합격</th><th>불합격</th><th>결과 전</th><th class='l'>나뉜 모습</th><th>합격률</th><th>합격 내신</th><th>불합격 내신</th><th>최저 못 맞춤</th><th>등록</th>")
    lg = ("<div class='aplg'><span><i style='background:var(--navy)'></i>합격</span><span><i style='background:var(--rose)'></i>불합격</span>"
          "<span><i style='background:var(--muted);opacity:.45'></i>결과 전</span></div>")
    mixed = (" <b class='down'>5등급제와 9등급제 내신이 섞여 있어 내신 가운데값을 그대로 견줄 수 없습니다. 해를 골라 보세요.</b>" if len(s["scales"]) > 1 else "")
    out += ("<h2>전형별</h2><p class='sub'>합격률은 결과가 나온 지원이 3건 이상일 때, 내신은 그 칸의 지원이 3건 이상일 때만 적습니다(가운데값, 지원을 적을 때의 내신 평균)."
            + mixed + f"</p>{lg}<div class='tablewrap'><table><tr><th class='l'>시기 · 전형</th>{head}</tr>"
            + _rows(s["by_track"], lambda k: f"{k[0]} · {k[1]}") + "</table></div>")
    out += (f"<h2>대학별</h2><div class='tablewrap'><table><tr><th class='l'>대학</th>{head}</tr>" + _rows(s["by_univ"], lambda k: k) + "</table></div>"
            "<p class='sub'>이름은 보이지 않습니다. 우리 학교 학생이 적은 지원만 모은 것이라 건수가 적으면 우연이 큽니다. 합격 가능성을 말해 주는 숫자가 아닙니다.</p>")
    return f"<div class='ap'>{out}</div>"
