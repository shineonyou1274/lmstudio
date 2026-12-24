"""리로스쿨 '성적조회'를 한 파일로 모은 엑셀(.xlsx)을 읽는다. AI는 쓰지 않는다.

시험마다 시트 하나. 첫 칸의 제목으로 시험을 안다(시트 이름은 보지 않는다).
  '2026년 2학년 10월 학력평가/모의평가'      → 모의고사
  '2026년 2학년 2학기 1차(중간) 정기시험'    → 내신 지필 1회 (2차(기말)은 2회)
  '2026년 2학년 1학기 학기말 종합성적'       → 내신 학기말
학생 줄: 학번(지난 학년 시트에는 '현재학번'도), 이름, 점수. 모의고사는 과목마다 점수·표준·백분·등급, 내신은 '88.5②'처럼 원점수와 예상등급이 한 칸에 있다.

점수만 가져온다. 예상등급·평균등급·Z점수·석차는 리로스쿨이 계산해 보여 주는 값이라 내년에도 있다는 보장이 없다.
등급·석차·Z점수는 점수 전체로 이 프로그램이 직접 계산하고(naesin_view), 이 파일의 예상등급은 우리 계산과 맞는지 견주는 데만 쓴다.
"""
from __future__ import annotations

import re
from collections import Counter

import subjects

TITLE = re.compile(r"(20\d\d)\s*년\s*([123])\s*학년\s*(.+)")
MOCK = re.compile(r"(1[0-2]|0?[1-9])\s*월\s*(학력평가|모의평가|모의고사|대학수학능력시험|수능)")
ROUND = re.compile(r"([12])\s*학기\s*([1-4])\s*차")
FINAL = re.compile(r"([12])\s*학기\s*학기말")
SUBJECT = re.compile(r"^(.+?)\s*\[\s*(\d+)\s*\]$")
CELL = re.compile(r"^(\d+(?:\.\d+)?)\s*([①-⑨])?$")
AREAS = {"국어": "국어", "수학": "수학", "영어": "영어", "한국사": "한국사", "통합사회": "사회", "통합과학": "과학"}
FIELDS = {"점수": "raw", "표준": "std", "백분": "percentile", "등급": "grade"}


def _t(v) -> str:
    return re.sub(r"\s+", "", str(v)) if v is not None else ""


def exam_of(title) -> dict | None:
    m = TITLE.search(str(title or ""))
    if not m:
        return None
    e = {"year": int(m.group(1)), "grade": int(m.group(2))}
    rest = m.group(3)
    if r := ROUND.search(rest):
        return {**e, "type": "내신", "semester": int(r.group(1)), "kind": "지필", "round": int(r.group(2))}
    if r := FINAL.search(rest):
        return {**e, "type": "내신", "semester": int(r.group(1)), "kind": "학기말", "round": None}
    if r := MOCK.search(rest):
        return {**e, "type": "모의", "month": int(r.group(1))}
    return None


def label_of(e) -> str:
    """화면에 쓰는 시험 이름."""
    if e["type"] == "모의":
        return f"{e['year']}년 {e['month']}월 고{e['grade']} (모의고사)"
    return f"{e['year']}학년도 {e['semester']}학기 고{e['grade']} " + (f"지필 {e['round']}회" if e["round"] else "학기말") + " (내신)"


def _when(e):
    """시험 순서. 1차(중간) → 2차(기말) → 학기말, 모의고사는 치른 달."""
    if e["type"] == "모의":
        return e["year"], e["grade"], e["month"]
    return e["year"], e["grade"], (4.5 if e["semester"] == 1 else 10.5) + {1: 0, 2: 2.2}.get(e["round"], 2.4)


def _open(path):
    import openpyxl
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return openpyxl.load_workbook(path, data_only=True, read_only=True)


def _rows(ws, max_row=None):
    """시트의 줄. 파일에 적힌 크기(dimension)가 실제보다 작게 적힌 파일도 있어, 크기를 믿지 않고 끝까지 읽는다."""
    if hasattr(ws, "reset_dimensions"):
        ws.reset_dimensions()
    return [list(r) for r in ws.iter_rows(min_row=1, max_row=max_row, values_only=True)]


def _head(ws):
    return _rows(ws, 8)


def _hb(v) -> str:
    """학번 칸. 엑셀이 숫자로 바꿔 '1101.0'처럼 읽히는 경우도 받는다."""
    if isinstance(v, float) and v == int(v):
        v = int(v)
    return re.sub(r"\.0+$", "", _t(v))


def _head_row(rows) -> int | None:
    return next((i for i, r in enumerate(rows) if {"학번", "이름"} <= {_t(c) for c in r}), None)


def is_riro_workbook(path) -> bool:
    wb = _open(path)
    try:
        for ws in wb.worksheets[:6]:
            top = _head(ws)
            if top and top[0] and exam_of(top[0][0]) and _head_row(top) is not None:
                return True
        return False
    finally:
        wb.close()


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def read_sheet(rows: list[list], title: str) -> dict:
    """→ {exam, title, students:[{row, class, number, name, now, areas|scores, expect, problems}], subjects, problems}"""
    ex = exam_of(rows[0][0])
    out = {"exam": ex, "title": title, "grade": ex["grade"], "students": [], "subjects": [], "problems": [], "warnings": []}
    h = _head_row(rows[:8])
    if h is None or len(rows) < h + 3:
        out["problems"].append("머리줄(학번, 이름)을 찾지 못함")
        return out
    top, sub = rows[h], rows[h + 1]
    col = {_t(c): i for i, c in enumerate(top) if c is not None}
    out["linked"] = "현재학번" in col
    cols, group, unknown = {}, "", []
    for i in range(max(len(top), len(sub))):
        group = _t(top[i]) if i < len(top) and top[i] is not None else group
        f = str(sub[i]).strip() if i < len(sub) and sub[i] is not None else ""
        if ex["type"] == "모의":
            if group in AREAS and f in FIELDS:
                cols[i] = (AREAS[group], FIELDS[f])
            elif group and f in ("표준", "백분") and group not in AREAS and not re.match("국수|국영|수영|전과목|종합|합계|평균", group) and group not in unknown:
                unknown.append(group)
        elif m := SUBJECT.match(f):
            cols[i] = subjects.canon(m.group(1))
            out["subjects"].append({"name": cols[i], "credits": int(m.group(2))})
    out["unknown"] = unknown
    if not cols:
        out["problems"].append("과목 칸을 찾지 못함")
        return out
    names = [s["name"] for s in out["subjects"]]
    if len(set(names)) != len(names):
        out["problems"].append("같은 과목이 두 칸에 있음")
        return out
    seen = {}
    for r_no, row in enumerate(rows[h + 2:], start=h + 3):
        cell = lambda i: row[i] if i is not None and i < len(row) else None  # noqa: E731
        hb, name = _hb(cell(col["학번"])), _t(cell(col["이름"]))
        if not name or not re.fullmatch(r"[123]\d{3,4}", hb):
            continue                          # 아래쪽 학급별 평균·인원 표
        st = {"row": r_no, "class": int(hb[1:-2]), "number": int(hb[-2:]), "name": name, "problems": [], "warnings": []}
        now = _hb(cell(col.get("현재학번")))
        st["now"] = now if re.fullmatch(r"[123]\d{3,4}", now) else (None if "현재학번" in col else hb)
        if int(hb[0]) != ex["grade"]:
            st["problems"].append("학번의 학년이 시험 학년과 다름")
        if hb in seen:
            out["problems"].append(f"{seen[hb]}줄과 {r_no}줄의 학번이 같음")
        seen[hb] = r_no
        if ex["type"] == "모의":
            areas = {}
            for i, (a, f) in cols.items():
                v = cell(i)
                v = _num(re.sub(r"\(.*\)", "", v) if isinstance(v, str) else v)      # '2(공통)' → 2
                if v is not None:
                    areas.setdefault(a, {})[f] = v
            for a, v in list(areas.items()):
                g = v.get("grade")
                if g is None and v.get("raw") is None:
                    del areas[a]
                elif g is not None and (g != int(g) or not 1 <= g <= 9):
                    st["problems"].append(f"{a} 등급이 1~9가 아님")
                elif v.get("percentile") is not None and not 0 <= v["percentile"] <= 100:
                    st["problems"].append(f"{a} 백분위가 0~100이 아님")
                elif g is not None:
                    v["grade"] = int(g)
            st["areas"] = areas
            if not areas:
                continue
        else:
            st["scores"], st["expect"] = {}, {}
            for i, name_ in cols.items():
                v = cell(i)
                m = CELL.match(_t(v)) if v is not None and _t(v) not in ("", "-") else None
                if m and float(m.group(1)) <= 100:
                    st["scores"][name_] = float(m.group(1))
                    if m.group(2):
                        st["expect"][name_] = ord(m.group(2)) - ord("①") + 1
                elif v is not None and _t(v) not in ("", "-"):
                    st["problems"].append(f"{name_} 점수를 읽지 못함")
            if not st["scores"] and not st["problems"]:
                continue
        out["students"].append(st)
    if m := re.search(r"·\s*(\d+)\s*명", str(rows[0][0])):
        if int(m.group(1)) != len(seen):
            out["problems"].append(f"제목에는 {m.group(1)}명인데 {len(seen)}명만 읽음")
    if not out["students"]:
        out["problems"].append("학생 줄이 없음")
    return out


def _now(st):
    return int(st["now"][0]), int(st["now"][1:-2]), int(st["now"][-2:])


def _cohort(sheets) -> dict:
    """입학 연도가 같은 학생들의 시트 → {지금 자리: {name, names:{학년: 이름}, seats:{학년: (반, 번호)}}}, 지금 없는 학생 이름"""
    sheets = sorted(sheets, key=lambda s: _when(s["exam"]))
    last = _when(sheets[-1]["exam"])[:2]
    recent = [s for s in sheets if _when(s["exam"])[:2] == last][-2:]
    # 지금 있는 학생: 최근 두 시험 가운데 하나에 나온 학생. 그 사이 반을 옮긴 학생은 마지막 시험의 자리만 쓴다
    owner = {}
    in_last = Counter(st["name"] for st in recent[-1]["students"])
    for s in recent:
        many = Counter(st["name"] for st in s["students"])
        for st in s["students"]:
            if st["now"] and (s is recent[-1] or in_last[st["name"]] < many[st["name"]]):
                owner[_now(st)] = st["name"]
    who, left = {}, set()
    for s in sheets:
        g = s["exam"]["grade"]
        for st in s["students"]:
            now = _now(st) if st["now"] else None
            # '현재학번'이 없는 시트는 그때 학번이다. 자리 주인의 이름과 다르면 같은 학생이라고 짐작하지 않는다
            if now not in owner or (not s.get("linked") and st["name"] != owner[now]):
                left.add(st["name"])
                continue
            p = who.setdefault(now, {"name": owner[now], "names": {}, "seats": {}})
            p["names"][g] = st["name"]
            p["seats"][g] = (st["class"], st["number"])
    return who, left - set(owner.values())


def people_of(sheets) -> dict:
    """시트들을 학번으로 이어 학생마다 학년별 자리를 모은다. 학년이 다른 시트가 섞여 있으면 입학 연도로 나눈다.
    → {year, students:[{name, names, grade, class, number, history}], groups:[(학년도, 학생들)], left:[지금 없는 학생 이름]}"""
    by = {}
    for s in sheets:
        by.setdefault(s["exam"]["year"] - s["exam"]["grade"], []).append(s)
    groups, left = {}, set()
    for cohort, ss in sorted(by.items()):
        who, gone = _cohort(ss)
        left |= gone
        top = max(s["exam"]["grade"] for s in ss)
        for (g, c, n), p in sorted(who.items()):
            if g >= top:                  # 새 학년이 되어 현재학번만 올라간 파일이면 새 학년도 명부가 된다
                groups.setdefault(cohort + g, []).append(
                    {"name": p["name"], "names": p["names"], "grade": g, "class": c, "number": n,
                     "history": [(gg, *p["seats"][gg]) for gg in sorted(p["seats"]) if gg != g] + [(g, c, n)]})
    groups = sorted(groups.items())
    return {"year": groups[-1][0] if groups else None, "students": [s for _, ss in groups for s in ss], "groups": groups, "left": sorted(left)}


def read_xlsx(path) -> dict:
    """→ {sheets:[read_sheet 결과, 시험 순서], problems}"""
    wb = _open(path)
    sheets, problems = [], []
    try:
        for ws in wb.worksheets:
            top = _head(ws)
            if not top or not top[0] or not exam_of(top[0][0]) or _head_row(top) is None:
                continue
            sheets.append(read_sheet(_rows(ws), ws.title))
    finally:
        wb.close()
    keys = [tuple(sorted((k, str(v)) for k, v in s["exam"].items())) for s in sheets]
    if len(set(keys)) != len(keys):
        problems.append("같은 시험이 두 시트에 있음 → 하나만 남기고 다시 올려 주세요")
    if not sheets:
        problems.append("시험 시트를 찾지 못함")
    return {"sheets": sheets, "problems": problems}
