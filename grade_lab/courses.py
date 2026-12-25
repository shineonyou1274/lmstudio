"""교과 이수 확인. 학생이 들은 과목을 교과별로 펼쳐 보이고, 가고 싶은 학과의 권장과목과 견준다. AI는 쓰지 않는다.

권장과목 자료: 구글 시트 '학생부 분석기 지식베이스'를 엑셀(.xlsx)로 받은 것. '학과별권장과목' 탭(대학·모집단위·핵심권장과목·권장과목·비고,
2022 개정 교육과정)을 읽는다. 새 파일을 넣으면 예전 자료는 통째로 바뀐다(시트가 원본). 학생 자료는 이 파일에 없다.

밝혀 둘 점
  - 시트는 누군가 대학 자료를 옮겨 적은 것이라 대학 원문과 대조하지 않았다. 화면에 '참고'라고 적는다.
  - 칸의 글에서 교육과정 과목 이름을 찾아 '들음/안 들음'만 표시한다. '3과목 이상' 같은 조건은 글 그대로 보여 주고 판정하지 않는다.
  - '우리 학교에 열린 과목'은 저장된 내신 자료에 한 번이라도 나온 과목이다. 자료가 없는 학년의 과목은 알 수 없다.
"""
from __future__ import annotations

import html
import re
from urllib.parse import quote

import subjects

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731
N = subjects.norm

TABLE = """CREATE TABLE IF NOT EXISTS rec_subjects (
  univ TEXT NOT NULL, unit TEXT NOT NULL, college TEXT, core TEXT, rec TEXT, note TEXT)"""
NEED = ("대학", "모집단위", "핵심권장과목")
SHEET = "학과별권장과목"
MAX_FOUND = 40

# 다섯 교과 밖에서 권장과목에 자주 나오는 과목(교육과정 이름)
EXTRA = {"정보": ("정보", "인공지능 기초", "데이터 과학", "소프트웨어와 생활", "로봇과 공학세계", "창의 공학 설계", "생활과학 탐구", "기술·가정",
                 "지식 재산 일반"),
         "교양": ("진로와 직업", "생태와 환경", "인간과 철학", "논리와 사고", "인간과 심리", "교육의 이해", "삶과 종교", "보건", "인간과 경제활동", "논술"),
         "제2외국어·한문": ("한문", "한문 고전 읽기", "언어생활과 한자", "일본어", "중국어", "독일어", "프랑스어", "스페인어", "러시아어", "아랍어",
                       "베트남어")}
NAMES = {N(s): s for ss in subjects.CATALOG.values() for s in ss}
NAMES.update({N(s): s for ss in EXTRA.values() for s in ss})
BY_LEN = sorted(NAMES, key=len, reverse=True)
# 과학 일반선택 과목에 이어지는 진로선택 과목('화학 관련 과목 3과목 이상' 같은 조건을 볼 때)
FAMILY = {"물리학": ("역학과 에너지", "전자기와 양자"), "화학": ("물질과 에너지", "화학 반응의 세계"),
          "생명과학": ("세포와 물질대사", "생물의 유전"), "지구과학": ("지구시스템과학", "행성우주과학")}
GROUPS = {"국어": "국어", "수학": "수학", "영어": "영어", "사회": "사회", "과학": "과학", "제2외국어": "제2외국어·한문", "한문": "제2외국어·한문",
          "제2외국어한문": "제2외국어·한문", "정보": "정보"}
KIND_NAME = {"일반": "일반선택", "진로": "진로선택", "융합": "융합선택"}

CSS = """
.cs h3{margin:22px 0 2px}.cs .lg{display:flex;gap:14px;flex-wrap:wrap;font-size:12.5px;color:var(--ink-2);margin:6px 0 8px}
.chip{display:inline-flex;align-items:center;gap:5px;border-radius:999px;padding:4px 11px;font-size:13px;line-height:1.3;border:1.5px solid transparent;margin:3px 4px 3px 0;white-space:nowrap}
.chip small{font-size:11px;opacity:.8;font-weight:400}
.chip.on{background:var(--navy);color:#fff;font-weight:600}.chip.now{background:var(--surface);border-color:var(--navy);color:var(--navy);font-weight:600}
.chip.off{border-color:var(--line);border-style:dashed;color:var(--muted)}.chip.miss{border-color:var(--rose);color:var(--rose);font-weight:600}
.chip.grp{background:var(--up-bg);color:var(--ink)}
.cmap{display:grid;grid-template-columns:76px repeat(4,minmax(0,1fr));border:1px solid var(--line);border-radius:14px;background:var(--surface);overflow:hidden}
.cmap>div{padding:8px 10px;border-top:1px solid var(--line);min-width:0}.cmap>.h{border-top:0;font-size:12px;color:var(--muted);background:var(--bg)}
.cmap>.a{font-weight:700;font-size:14px}.cmap>.a small{display:block;font-weight:400;color:var(--muted);font-size:11.5px}
.cmap .chip{white-space:normal}
@media (max-width:760px){.cmap{grid-template-columns:1fr}.cmap>.h{display:none}.cmap>.a{background:var(--bg)}.cmap>div[data-k]:before{content:attr(data-k);display:block;font-size:11px;color:var(--muted)}.cmap>div:empty{display:none}}
.ckpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:10px 0 12px}
.ckpi>div{border:1px solid var(--line);border-radius:14px;background:var(--surface);padding:12px 14px}.ckpi b{font-family:"Noto Serif KR","Batang",serif;font-size:26px}
.ckpi span{display:block;font-size:12.5px;color:var(--muted)}
.rec{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,340px),1fr));gap:12px;margin-top:8px}
.rcard{border:1px solid var(--line);border-top:4px solid var(--navy);border-radius:14px;background:var(--surface);padding:14px 16px;min-width:0}
.rcard .hd{display:flex;gap:12px;align-items:center}.rcard h4{margin:0;font-size:16px}.rcard .u{font-size:12.5px;color:var(--muted)}
.rcard .lb{font-size:12px;color:var(--muted);margin:10px 0 2px}.rcard .nt{font-size:13px;color:var(--ink-2);background:var(--bg);border-radius:8px;padding:7px 10px;margin-top:10px;white-space:pre-line}
.rcard .fam{font-size:12.5px;color:var(--ink-2);margin:2px 0 4px 4px}.rcard .fam .chip{font-size:12px;padding:2px 9px}.rcard details{font-size:12.5px;color:var(--muted);margin-top:6px}
.ring{flex:none}.ring text{font-size:13px;font-weight:700;fill:var(--ink)}
.cfind{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}.cfind input{flex:1;min-width:160px;max-width:340px;border:1px solid var(--line);border-radius:10px;padding:9px 12px;font:inherit;background:var(--surface);color:var(--ink)}
"""


# ---------- 권장과목 자료 ----------

def _t(v) -> str:
    return "" if v is None else str(v).strip()


def _header(ws):
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=5, values_only=True)):
        cells = [_t(c) for c in row]
        if all(n in cells for n in NEED):
            return i + 1, {c: j for j, c in enumerate(cells) if c}
    return None, None


def _pick(wb):
    """'학과별권장과목' 탭을 먼저 본다. 이름이 '권장과목'인 탭은 예전(2015 개정) 과목이라 다른 탭이 없을 때만 쓴다."""
    for ws in sorted(wb.worksheets, key=lambda w: (w.title != SHEET, w.title == "권장과목")):
        hr, col = _header(ws)
        if hr:
            return ws, hr, col
    return None, None, None


def is_course_workbook(path) -> bool:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return _pick(wb)[0] is not None
    finally:
        wb.close()


def read_xlsx(path) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws, hr, col = _pick(wb)
        if not ws:
            return {"rows": [], "sheet": None, "problems": ["대학·모집단위·핵심권장과목 열이 있는 탭을 찾지 못함"]}
        get = lambda row, n: _t(row[col[n]]) if n in col and col[n] < len(row) else ""  # noqa: E731
        rows, seen = [], set()
        for row in ws.iter_rows(min_row=hr + 1, values_only=True):
            r = {"univ": get(row, "대학"), "unit": get(row, "모집단위"), "college": get(row, "계열분류") or get(row, "단과대"),
                 "core": get(row, "핵심권장과목"), "rec": get(row, "권장과목"), "note": get(row, "비고")}
            if not r["univ"] or not r["unit"]:
                continue
            for k in ("core", "rec"):
                if r[k] in ("-", "–", "—"):
                    r[k] = ""
            key = tuple(r.values())
            if key not in seen:
                seen.add(key)
                rows.append(r)
        return {"rows": rows, "sheet": ws.title, "problems": [] if rows else ["읽은 줄이 없습니다."]}
    finally:
        wb.close()


def save(con, res) -> dict:
    con.execute(TABLE)
    con.execute("DELETE FROM rec_subjects")
    con.executemany("INSERT INTO rec_subjects VALUES (:univ,:unit,:college,:core,:rec,:note)", res["rows"])
    con.commit()
    return {"rows": len(res["rows"]), "univs": len({r["univ"] for r in res["rows"]})}


def load(con) -> list[dict]:
    con.execute(TABLE)
    cols = ("univ", "unit", "college", "core", "rec", "note")
    return [dict(zip(cols, r)) for r in con.execute("SELECT univ, unit, college, core, rec, note FROM rec_subjects")]


def parse(text: str) -> dict:
    """칸의 글에서 교육과정 과목 이름과 교과 이름을 찾는다. → {subjects:[이름], groups:[교과], plain: 못 읽은 글이 남았는지}"""
    text = text or ""
    n = N(re.sub(r"\([^)]*\)", "", text))
    found, groups = [], []
    for w in ("제2외국어/한문", "제2외국어"):          # '제2외국어/한문'은 교과 이름이다(과목 '한문'으로 읽지 않는다)
        if w in n:
            groups = ["제2외국어·한문"]
            n = n.replace(w, "\0")
    for k in BY_LEN:
        i = n.find(k)
        while i >= 0:
            found.append((i, NAMES[k]))
            n = n[:i] + "\0" * len(k) + n[i + len(k):]
            i = n.find(k)
    subs = []
    for _, s in sorted(found):
        if s not in subs:
            subs.append(s)
    for tok in re.split(r"[,|/\n]", n):
        tok = re.sub(r"(교과|군|\[|\]|관련|과목|전공|\0|-|:)", "", tok)
        g = GROUPS.get(tok)
        if g and g not in groups and g not in subs:
            groups.append(g)
    left = re.sub(r"[\0,|/\n\-:·\s]", "", n)
    return {"subjects": subs, "groups": groups, "plain": bool(left) and not groups}


# ---------- 학생이 들은 과목 ----------

def taken(sems) -> dict:
    """{과목 이름(다듬은 것): {name, label, credits, area, kind, done}} — done은 학기말 성적까지 나온 과목."""
    out = {}
    for S in sems:
        for r in S["subjects"]:
            k = N(r["subject"])
            done = r.get("total") is not None or r.get("grade") is not None or r.get("achievement") is not None
            if k in out and out[k]["done"] and not done:
                continue
            out[k] = {"name": r["subject"], "label": S["label"], "credits": r.get("credits") or 0, "area": r.get("area"),
                      "kind": subjects.kind_of(r["subject"]) if hasattr(subjects, "kind_of") else None, "done": done,
                      "pe_arts": r.get("pe_arts"), "liberal": r.get("liberal")}
    return out


def offered(con) -> dict:
    """{과목: {학년…}} — 저장된 내신 자료에 나온 과목(우리 학교에 열린 적이 있는 과목)."""
    out = {}
    for g, s in con.execute("SELECT DISTINCT e.grade, s.subject FROM naesin_scores s JOIN naesin_exams e USING (nexam_id)"):
        out.setdefault(N(subjects.canon(s)), set()).add(g)
    for g, s in con.execute("SELECT DISTINCT grade, subject FROM naesin_official"):
        out.setdefault(N(subjects.canon(s)), set()).add(g)
    return out


def _group_of(t):
    if t["area"] in ("국어", "수학", "영어", "사회", "과학", "한국사"):
        return t["area"]
    k = N(t["name"])
    for g, ss in EXTRA.items():
        if any(k.startswith(N(s)) for s in ss):
            return g
    return "체육·예술" if t["pe_arts"] else "그 밖"


def _kind(t):
    k = N(t["name"])
    if k in subjects.KIND:
        return subjects.KIND[k]
    return "공통" if any(k.startswith(N(p)) for p in subjects.COMMON_PREFIX) else None


def status(name, tk, off, grade) -> dict:
    """과목 하나의 상태. state: on 들음 · now 듣는 중 · later 뒤 학년에 열림 · past 지난 학년 과목 · none 우리 학교 자료에 없음"""
    k = N(name)
    t = tk.get(k)
    if t:
        return {"name": name, "state": "on" if t["done"] else "now", "label": t["label"]}
    gs = off.get(k) or set()
    if any(g > grade for g in gs):
        return {"name": name, "state": "later", "label": f"{min(g for g in gs if g > grade)}학년에 열림"}
    if gs:
        return {"name": name, "state": "past", "label": f"{max(gs)}학년 과목"}
    return {"name": name, "state": "none", "label": ""}


def match(row, tk, off, grade) -> dict:
    out = {"univ": row["univ"], "unit": row["unit"], "college": row["college"], "note": row["note"], "parts": []}
    named = {N(s) for key in ("core", "rec") for s in parse(row[key])["subjects"]}
    for key, title in (("core", "핵심 권장과목"), ("rec", "권장과목")):
        text = row[key]
        if not text:
            continue
        p = parse(text)
        subs = [status(s, tk, off, grade) for s in p["subjects"]]
        for s in subs:
            fam = FAMILY.get(s["name"])
            if fam:
                s["family"] = [status(f, tk, off, grade) for f in fam if N(f) not in named]
        groups = []
        for g in p["groups"]:
            mine = [t for t in tk.values() if _group_of(t) == g and _kind(t) in KIND_NAME]
            groups.append({"name": g, "mine": sorted(mine, key=lambda t: t["label"])})
        out["parts"].append({"title": title, "text": text, "subjects": subs, "groups": groups, "plain": p["plain"] or not (subs or groups)})
    core = next((p for p in out["parts"] if p["title"] == "핵심 권장과목" and p["subjects"]), None) or next((p for p in out["parts"] if p["subjects"]), None)
    out["count"] = (sum(1 for s in core["subjects"] if s["state"] in ("on", "now")), len(core["subjects"]), core["title"]) if core else None
    return out


# ---------- 학과 찾기 ----------

def _u(s):
    s = re.sub(r"\s+", "", s or "").replace("대학교", "대")
    return {"KAIST": "한국과학기술원", "카이스트": "한국과학기술원", "포스텍": "POSTECH", "포항공대": "POSTECH"}.get(s, s)


def _d(s):
    return re.sub(r"[\s·\-()]", "", s or "")


def same_univ(want, univ) -> bool:
    w, u = _u(want), _u(univ)
    if not w:
        return False
    if w == "교대":
        return "교육대" in u or u.endswith("교대")
    if "과기원" in w or "POSTECH" in w.upper():
        return any(x in u.upper() for x in ("POSTECH", "과학기술원", "KAIST", "UNIST", "GIST", "DGIST", "과기원", "KENTECH", "에너지공"))
    w = re.sub(r"교대$", "교육대", w)
    return u.startswith(w) or w.startswith(u.split("(")[0]) and len(u.split("(")[0]) >= 3


def find(rows, univ="", dept="", most=MAX_FOUND) -> list[dict]:
    d = re.sub(r"(학과|학부|전공|과)$", "", _d(dept))
    out = []
    for r in rows:
        if univ and not same_univ(univ, r["univ"]):
            continue
        if d and d not in _d(r["unit"]) and d not in _d(r["college"]):
            continue
        out.append(r)
    out.sort(key=lambda r: (d not in _d(r["unit"]), r["univ"], r["unit"]))
    return out[:most]


def search(rows, q, most=MAX_FOUND) -> list[dict]:
    """찾는 글 한 줄: 낱말마다 대학·모집단위·단과대 어디엔가 들어 있어야 한다."""
    words = [w for w in re.split(r"\s+", (q or "").strip()) if w][:4]
    if not words:
        return []
    out = []
    for r in rows:
        hay = _u(r["univ"]) + " " + _d(r["unit"]) + " " + _d(r["college"])
        if all(re.sub(r"(학과|학부|전공)$", "", _d(_u(w))) in hay for w in words):
            out.append(r)
    return sorted(out, key=lambda r: (r["univ"], r["unit"]))[:most]


def wishes(goal_items, survey_answers=None) -> list[tuple]:
    """[(대학, 학과, 어디에 적힌 것)] — 관심 전형과 학생 조사에서."""
    out = []
    for i in goal_items or []:
        u = i["key"].split("|")[0]
        if i.get("dept") and (u, i["dept"]) not in [(a, b) for a, b, _ in out]:
            out.append((u, i["dept"], "관심 전형"))
    a = survey_answers or {}
    if a.get("dept"):
        for d in [x.strip() for x in re.split(r"[,/]", a["dept"]) if x.strip()][:3]:
            us = [x.strip() for x in re.split(r"[,/]", a.get("univ") or "") if x.strip()][:3] or [""]
            for u in us:
                if (u, d) not in [(x, y) for x, y, _ in out]:
                    out.append((u, d, "학생 조사"))
    return out[:8]


def build(con, sems, grade, goal_items=(), survey_answers=None, q="") -> dict:
    tk, off, rows = taken(sems), offered(con), load(con)
    groups = {}
    for t in tk.values():
        groups.setdefault(_group_of(t), {}).setdefault(_kind(t) or "기타", []).append(t)
    # 안 들었지만 우리 학교에 열린 적이 있는 선택 과목
    open_ = {}
    for (area, kind), ss in subjects.CATALOG.items():
        for s in ss:
            if N(s) not in tk and N(s) in off:
                open_.setdefault(area, {}).setdefault(kind, []).append(status(s, tk, off, grade))
    cards = []
    for u, d, src in wishes(goal_items, survey_answers):
        found = find(rows, u, d, 6)
        cards.append({"univ": u, "dept": d, "src": src, "rows": [match(r, tk, off, grade) for r in found]})
    return {"taken": tk, "groups": groups, "open": open_, "has_data": bool(rows), "n_rows": len(rows), "cards": cards, "q": (q or "")[:40],
            "found": [match(r, tk, off, grade) for r in search(rows, q)] if q else [], "grade": grade,
            "credits": sum(t["credits"] for t in tk.values()),
            "n_kind": {k: sum(1 for t in tk.values() if _kind(t) == k) for k in ("일반", "진로", "융합")}}


# ---------- 화면 ----------

def _chip(s):
    cls = {"on": "on", "now": "now", "later": "miss", "past": "miss", "none": "off"}[s["state"]]
    mark = {"on": "✓", "now": "●", "later": "＋", "past": "✕", "none": "?"}[s["state"]]
    tip = {"on": "들음", "now": "듣는 중", "later": "아직 안 들음 · 뒤 학년에 열림", "past": "안 들음 · 지난 학년 과목", "none": "안 들음 · 우리 학교 자료에 없는 과목"}[s["state"]]
    return f"<span class='chip {cls}' title='{tip}'>{mark} {E(s['name'])}" + (f" <small>{E(s['label'])}</small>" if s["label"] else "") + "</span>"


def _ring(a, b):
    r, c = 19, 2 * 3.14159 * 19
    return (f"<svg class='ring' style='width:52px;height:52px' width='52' height='52' viewBox='0 0 52 52' role='img' aria-label='{b}과목 가운데 {a}과목'>"
            f"<circle cx='26' cy='26' r='{r}' fill='none' stroke='var(--grid)' stroke-width='6'/>"
            f"<circle cx='26' cy='26' r='{r}' fill='none' stroke='var(--navy)' stroke-width='6' stroke-linecap='round' "
            f"stroke-dasharray='{c * a / b:.1f} {c:.1f}' transform='rotate(-90 26 26)'/>"
            f"<text x='26' y='30.5' text-anchor='middle'>{a}/{b}</text></svg>")


def _rcard(m):
    ring = _ring(m["count"][0], m["count"][1]) if m["count"] else ""
    head = (f"<div class='hd'>{ring}<div><h4>{E(m['unit'])}</h4><div class='u'>{E(m['univ'])}" + (f" · {E(m['college'])}" if m["college"] and m["college"] != m["unit"] else "")
            + (f"<br>{m['count'][2]} {m['count'][1]}과목 가운데 <b>{m['count'][0]}과목</b> 들음" if m["count"] else "") + "</div></div></div>")
    body = ""
    for p in m["parts"]:
        body += f"<div class='lb'>{p['title']}</div>"
        body += "".join(_chip(s) for s in p["subjects"])
        for s in p["subjects"]:
            if s.get("family"):
                body += f"<div class='fam'>{E(s['name'])}에 이어지는 과목: " + "".join(_chip(f) for f in s["family"]) + "</div>"
        for g in p["groups"]:
            mine = "".join(f"<span class='chip {'on' if t['done'] else 'now'}'>{E(t['name'])} <small>{E(t['label'])}</small></span>" for t in g["mine"])
            none = "<span class='na'>아직 들은 선택 과목 없음</span>"
            body += f"<div><span class='chip grp'>{E(g['name'])} 교과</span> {mine or none}</div>"
        if p["plain"]:
            body += (f"<div class='nt'>{E(p['text'])}</div>" if not (p["subjects"] or p["groups"]) else f"<details><summary>적힌 글 그대로 보기</summary>{E(p['text'])}</details>")
    if not m["parts"]:
        body += "<div class='lb'>권장과목</div><span class='na'>적힌 과목이 없습니다.</span>"
    return f"<div class='rcard'>{head}{body}" + (f"<div class='nt'><b>조건</b> {E(m['note'])}</div>" if m["note"] else "") + "</div>"


def html_(d, uid, can_upload=False) -> str:
    tk = d["taken"]
    if not tk:
        out = "<div class='notice'>저장된 내신 자료가 없어 들은 과목을 알 수 없습니다. 일람표나 학생부를 올리면 채워집니다.</div>"
    else:
        nk = d["n_kind"]
        out = (f"<div class='ckpi'><div><b>{len(tk)}</b><span>들은 과목(듣는 중 포함)</span></div><div><b>{d['credits']:g}</b><span>학점 합</span></div>"
               f"<div><b>{nk['일반']}</b><span>일반선택</span></div><div><b>{nk['진로']}</b><span>진로선택</span></div><div><b>{nk['융합']}</b><span>융합선택</span></div></div>")
        # 1. 이수 지도
        out += ("<h3>교과별로 들은 과목</h3><p class='sub'>저장된 내신 자료에 나온 과목입니다. 점선은 우리 학교에 열린 적이 있지만 이 학생은 듣지 않은 선택 과목입니다.</p>"
                "<div class='lg'><span><span class='chip on'>✓ 들음</span></span><span><span class='chip now'>● 듣는 중</span></span>"
                "<span><span class='chip off'>안 들음</span></span></div>")
        cols = ("공통", "일반", "진로", "융합")
        grid = "<div class='h'>교과</div>" + "".join(f"<div class='h'>{KIND_NAME.get(k, '공통 과목')}</div>" for k in cols)
        order = ("국어", "수학", "영어", "한국사", "사회", "과학", "정보", "제2외국어·한문", "교양", "체육·예술", "그 밖")
        for a in order:
            g = d["groups"].get(a)
            if not g and a not in d["open"]:
                continue
            g = g or {}
            cr = sum(t["credits"] for ts in g.values() for t in ts)
            grid += f"<div class='a'>{a}<small>{cr:g}학점</small></div>"
            for k in cols:
                ts = list(g.get(k, [])) + (list(g.get("기타", [])) if k == "공통" else [])
                cell = "".join(f"<span class='chip {'on' if t['done'] else 'now'}'>{E(t['name'])} <small>{E(t['label'].replace('학기', ''))}</small></span>"
                               for t in sorted(ts, key=lambda t: (t["label"], t["name"])))
                cell += "".join(f"<span class='chip off' title='우리 학교 {E(s['label'])}'>{E(s['name'])}</span>" for s in d["open"].get(a, {}).get(k, []))
                grid += f"<div data-k='{KIND_NAME.get(k, '공통 과목')}'>{cell}</div>"
        out += f"<div class='cmap'>{grid}</div>"
    # 2. 권장과목
    out += "<h3>가고 싶은 학과의 권장과목</h3>"
    if not d["has_data"]:
        out += ("<div class='notice'>권장과목 자료가 아직 없습니다. 구글 시트 '학생부 분석기 지식베이스'를 엑셀(.xlsx)로 내려받아 "
                + ("<a href='/upload'>자료 올리기</a>에 넣으면" if can_upload else "관리자가 자료 올리기에 넣으면") + " 이 자리에 학과별 권장과목과 이 학생이 들은 과목이 나란히 보입니다.</div>")
        return f"<div class='cs'>{out}</div>"
    out += ("<p class='sub'>대학이 밝힌 권장과목을 옮겨 적은 참고 자료입니다(대학 원문과 대조하지 않음). 조건('3과목 이상' 등)은 글 그대로 보여 주고 판정하지 않습니다. "
            "최종 확인은 대학 모집요강과 전공 안내서로 해 주세요.</p>"
            "<div class='lg'><span><span class='chip on'>✓ 들음</span></span><span><span class='chip now'>● 듣는 중</span></span>"
            "<span><span class='chip miss'>＋ 뒤 학년에 열림</span></span><span><span class='chip miss'>✕ 지난 학년 과목</span></span>"
            "<span><span class='chip off'>? 우리 학교 자료에 없음</span></span></div>")
    if not d["cards"]:
        out += "<p class='sub'>관심 전형이나 학생 조사에 적힌 학과가 없습니다. 아래에서 학과를 찾아보세요.</p>"
    for c in d["cards"]:
        name = " ".join(x for x in (c["univ"], c["dept"]) if x)
        out += f"<p style='margin:14px 0 0'><b>{E(name)}</b> <span class='na'>{c['src']}에 적힌 학과</span></p>"
        if c["rows"]:
            out += f"<div class='rec'>{''.join(_rcard(m) for m in c['rows'])}</div>"
        else:
            link = f"/student?uid={quote(uid)}&rq={quote(c['dept'])}#course"
            out += (f"<p class='sub'>자료에서 이 학과를 찾지 못했습니다. 이름이 다르게 적혔거나 단과대 단위로 적혔을 수 있습니다. "
                    f"<a href='{link}'>'{E(c['dept'])}'(으)로 모든 대학에서 찾기</a></p>")
    out += ("<h3>학과 찾아보기</h3>"
            f"<form class='cfind' method='get' action='/student#course'><input type='hidden' name='uid' value='{E(uid)}'>"
            f"<input name='rq' value='{E(d['q'])}' placeholder='예: 간호 · 부산대 기계 · 경북대 공과대학' aria-label='대학이나 학과'>"
            "<button class='btn pri'>찾기</button></form>")
    if d["q"]:
        out += (f"<p class='sub'>'{E(d['q'])}' · {len(d['found'])}개" + (f"(처음 {MAX_FOUND}개만)" if len(d["found"]) >= MAX_FOUND else "") + "</p>"
                + (f"<div class='rec'>{''.join(_rcard(m) for m in d['found'])}</div>" if d["found"] else "<div class='notice'>찾는 학과가 없습니다. 낱말을 줄여 보세요.</div>"))
    return f"<div class='cs'>{out}</div>"
