"""나이스(4세대) '학교생활기록부' PDF에서 '교과학습발달상황'의 성적 표만 읽는다. AI는 쓰지 않는다.

읽는 것
  - 쪽마다 맨 아래 표: 반 · 번호 · 성명, 출력한 날짜, 쪽 번호 → 학생마다 쪽을 나눈다(반 PDF 하나에 여러 명이 있어도 된다).
  - 1쪽 '학년 | 학과 | 반 | 번호 | 담임성명' 표의 학년·반·번호(담임 이름은 읽지 않는다) → 학년마다 학번.
  - '7. 교과학습발달상황'의 [1학년]·[2학년] 아래 성적 표:
      일반 과목      학기 | 교과 | 과목 | 학점 | 원점수/과목평균 | 성취도 | 성취도별 분포비율 | 석차등급 | 수강자수 | 비고
      체육·예술/과학탐구실험   학기 | 교과 | 과목 | 학점 | 성취도 | 비고
      교양          학기 | 교과 | 과목 | 학점 | 이수여부 | 비고
    학기 칸이 비면 위 줄과 같은 학기다. 표가 다음 쪽으로 이어져도 된다. '이수학점 합계'로 학점을 검산한다.

읽지 않는 것: 주민등록번호·주소·가족 등 인적사항, 출결, 수상, 창의적 체험활동, 세부능력 및 특기사항,
  독서, 행동특성 및 종합의견. 이 부분의 글자는 저장하지도, 화면에 내보내지도 않는다.

학년도: 출력 날짜로 지금 학년도를 정하고(3월부터 새 학년도), 1쪽 표의 마지막 학년을 지금 학년으로 본다.
  예) 2026년 12월에 출력, 마지막 학년이 2학년 → 2학년은 2026학년도, 1학년은 2025학년도.
"""
from __future__ import annotations

import re

PE_KIND, LIB_KIND, MAIN_KIND = "체육예술", "교양", "일반"
COLS = {"학기": "semester", "교과": "area", "과목": "subject", "학점": "credits", "단위수": "credits",
        "원점수/과목평균": "raw_avg", "원점수/과목평균(표준편차)": "raw_avg", "성취도": "achievement",
        "성취도(수강자수)": "achievement", "성취도별분포비율": "dist", "석차등급": "rank_grade",
        "수강자수": "takers", "이수여부": "achievement", "비고": "note"}


def _t(v) -> str:
    return re.sub(r"\s+", "", str(v)) if v is not None else ""


def _int(s):
    m = re.fullmatch(r"\d+", _t(s))
    return int(m.group()) if m else None


def is_saenggibu(path) -> bool:
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        for p in pdf.pages[:12]:
            t = _t(p.extract_text() or "")
            if "교과학습발달상황" in t or ("담임성명" in t and "학적사항" in t):
                return True
    return False


def footer(table) -> dict | None:
    """맨 아래 표: [학교, 출력일, 쪽, '/', 전체쪽, '반', 3, '번호', 12, '성명', 이름] 모양. 칸 이름을 보고 찾는다."""
    cells = [_t(c) for row in table for c in row]
    if not {"반", "번호", "성명"} <= set(cells):
        return None

    def after(label):
        i = cells.index(label)
        for c in cells[i + 1:]:
            if c:
                return c
        return ""
    out = {"class": _int(after("반")), "number": _int(after("번호")), "name": after("성명")}
    for c in cells:
        m = re.search(r"(20\d\d)년(\d{1,2})월", c)
        if m:
            out["printed"] = (int(m.group(1)), int(m.group(2)))
            break
    if "/" in cells:
        i = cells.index("/")
        out["page"] = next((_int(c) for c in reversed(cells[:i]) if _int(c) is not None), None)
    return out


def _kind_of_title(title: str) -> str | None:
    if title.startswith("<"):
        if "체육" in title or "예술" in title or "실험" in title:
            return PE_KIND
        if "교양" in title:
            return LIB_KIND
    return None


def _header_map(row) -> dict | None:
    names = [_t(c) for c in row]
    if not names or names[0] != "학기" or "과목" not in names:
        return None
    return {i: COLS[n] for i, n in enumerate(names) if n in COLS}


def _parse_row(cells: dict, kind: str, problems: list) -> dict:
    r = {"kind": kind, "area": re.sub(r"\s+", "", cells.get("area") or "") or None,
         # 칸이 좁아 줄이 바뀐 과목명('인공지능 기⏎초')은 줄바꿈을 지우고 붙인다
         "subject": re.sub(r"\s+", " ", re.sub(r"\s*\n\s*", "", cells.get("subject") or "")).strip(),
         "credits": _int(cells.get("credits")), "raw": None, "avg": None, "std": None, "achievement": None,
         "dist": None, "rank_grade": None, "takers": None}
    ra = _t(cells.get("raw_avg"))
    if ra:
        m = re.fullmatch(r"(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)(?:\((\d+(?:\.\d+)?)\))?", ra)
        if m:
            r["raw"], r["avg"] = float(m.group(1)), float(m.group(2))
            r["std"] = float(m.group(3)) if m.group(3) else None
        else:
            problems.append(f"{r['subject']}: 원점수/과목평균 '{ra}'을 읽지 못함")
    ach = _t(cells.get("achievement"))
    if ach:
        m = re.fullmatch(r"([A-EP])(?:\((\d+)\))?", ach)
        if m:
            r["achievement"] = m.group(1)
            if m.group(2):
                r["takers"] = int(m.group(2))
        else:
            problems.append(f"{r['subject']}: 성취도 '{ach}'를 읽지 못함")
    dist = _t(cells.get("dist"))
    if dist:
        r["dist"] = dist
    rg = _t(cells.get("rank_grade"))
    if rg:
        m = re.fullmatch(r"(\d)(?:\((\d+)\))?", rg)
        if m:
            r["rank_grade"] = int(m.group(1))
            if m.group(2):
                r["takers"] = int(m.group(2))
        else:
            problems.append(f"{r['subject']}: 석차등급 '{rg}'을 읽지 못함")
    tk = _t(cells.get("takers"))
    if tk:
        if _int(tk) is None:
            problems.append(f"{r['subject']}: 수강자수 '{tk}'를 읽지 못함")
        else:
            r["takers"] = _int(tk)
    if r["raw"] is not None and not 0 <= r["raw"] <= 100:
        problems.append(f"{r['subject']}: 원점수가 0~100이 아님")
    if r["rank_grade"] is not None and not 1 <= r["rank_grade"] <= 9:
        problems.append(f"{r['subject']}: 석차등급이 1~9가 아님")
    if r["credits"] is None:
        problems.append(f"{r['subject']}: 학점을 읽지 못함")
    return r


class _Student:
    def __init__(self, foot):
        self.foot = foot
        self.history = []          # [{grade, class, number}]
        self.rows = []
        self.problems = []
        self.started = False       # '교과학습발달상황'에 들어왔는지
        self.grade = None          # 지금 읽는 [N학년]
        self.kind = None           # 지금 이어지는 표의 종류
        self.hmap = None
        self.ncols = 0
        self.semester = None
        self.credit_sum = 0
        self.credit_subjects = []  # 검산이 틀렸을 때 어떤 과목을 읽었는지 보여 주려고
        self.pages = 0


def _history(table) -> list[dict] | None:
    """1쪽 '학년 | 학과 | 반 | 번호 | 담임성명' 표. 담임 이름 칸은 읽지 않는다."""
    for i, row in enumerate(table):
        names = [_t(c) for c in row]
        if "담임성명" in names and "반" in names and "번호" in names:
            ci, ni = names.index("반"), names.index("번호")
            out = []
            for r in table[i + 1:]:
                g, c, n = _int(r[0]), _int(r[ci]), _int(r[ni])
                if g and c and n:
                    out.append({"grade": g, "class": c, "number": n})
            return out
    return None


def _take_table(st: _Student, rows: list[list]):
    if not rows:
        return
    first = _t(rows[0][0])
    kind = _kind_of_title(first)
    if kind:
        st.kind, st.hmap, st.semester, st.credit_sum = kind, _header_map(rows[1]) if len(rows) > 1 else None, None, 0
        st.credit_subjects = []
        st.ncols = len(rows[1]) if len(rows) > 1 else 0
        body = rows[2:]
    elif _header_map(rows[0]):
        if st.kind != MAIN_KIND:                  # 새 일반 과목 표(이어지는 표면 학기·학점 합을 그대로 둔다)
            st.semester, st.credit_sum, st.credit_subjects = None, 0, []
        st.kind, st.hmap, st.ncols = MAIN_KIND, _header_map(rows[0]), len(rows[0])
        body = rows[1:]
    elif st.kind and st.hmap and len(rows[0]) == st.ncols and (first.isdigit() or first == ""):
        body = rows                               # 머리줄 없이 다음 쪽으로 이어진 표
    else:
        st.kind = st.hmap = None                  # 세부능력 및 특기사항 등: 읽지 않는다
        return
    if st.grade is None:
        st.problems.append("[N학년] 표시보다 성적 표가 먼저 나옴")
        return
    for row in body:
        c0 = _t(row[0])
        if c0.startswith("이수학점"):
            tot = next((_int(x) for x in row[1:] if _int(x) is not None), None)
            if tot is not None and tot != st.credit_sum:
                st.problems.append(f"{st.grade}학년 {st.kind} 과목: 학점 합 {st.credit_sum}이 이수학점 합계 {tot}와 다름 "
                                   f"(읽은 과목: {', '.join(st.credit_subjects) or '없음'})")
            st.credit_sum, st.semester, st.credit_subjects = 0, None, []
            continue
        if c0.startswith("※"):
            continue
        cells = {st.hmap[i]: row[i] for i in st.hmap if i < len(row)}
        if not _t(cells.get("subject")):
            continue
        sem = _int(cells.get("semester"))
        if sem is not None:
            st.semester = sem
        if st.semester not in (1, 2):
            st.problems.append(f"{st.grade}학년 {_t(cells.get('subject'))}: 학기를 알 수 없음")
            continue
        r = _parse_row(cells, st.kind, st.problems)
        r["grade"], r["semester"] = st.grade, st.semester
        st.credit_sum += r["credits"] or 0
        st.credit_subjects.append(f"{r['semester']}학기 {r['subject']} {r['credits']}")
        st.rows.append(r)


def read_pdf(path) -> dict:
    """→ {students:[{name, class, number, printed, school_year, cur_grade, history, rows, problems, first_page}], problems}"""
    import logging
    import pdfplumber
    logging.getLogger("pdfminer").setLevel(logging.ERROR)     # 글꼴 정보 경고는 화면에 내지 않는다
    out = {"students": [], "problems": []}
    st = None
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, start=1):
            tables = page.find_tables()
            foot, foot_t = None, None
            for t in tables:
                f = footer(t.extract())
                if f:
                    foot, foot_t = f, t
            if not foot:
                out["problems"].append(f"{pno}쪽: 아래쪽 반·번호·성명 표를 찾지 못함")
                continue
            key = (foot["class"], foot["number"], foot["name"])
            if st is None or foot.get("page") == 1 or key != (st.foot["class"], st.foot["number"], st.foot["name"]):
                st = _Student(foot)
                st.first_page = pno
                out["students"].append(st)
            st.pages += 1
            # 위에서 아래 순서로: [N학년] 표시, '교과학습발달상황' 제목, 표
            events = []
            for w in page.extract_words():
                m = re.fullmatch(r"\[([123])학년\]", w["text"])
                if m:
                    events.append((w["top"], 0, ("grade", int(m.group(1)))))
                if "교과학습발달상황" in w["text"]:
                    events.append((w["top"], 0, ("start", None)))
                if w["text"] in ("독서활동상황", "행동특성"):
                    events.append((w["top"], 0, ("stop", None)))
            for t in tables:
                if t is not foot_t:
                    events.append((t.bbox[1], 1, ("table", t)))
            for _, _, (kind, v) in sorted(events, key=lambda e: (e[0], e[1])):
                if kind == "start":
                    st.started = True
                elif kind == "stop":
                    st.started = False
                elif kind == "grade" and st.started:
                    st.grade, st.kind, st.hmap = v, None, None
                elif kind == "table":
                    rows = v.extract()
                    if not st.history:
                        h = _history(rows)
                        if h:
                            st.history = h
                            continue
                    if st.started:
                        _take_table(st, rows)
    res = []
    for s in out["students"]:
        f = s.foot
        d = {"name": f["name"], "class": f["class"], "number": f["number"], "printed": f.get("printed"),
             "history": s.history, "rows": s.rows, "problems": list(s.problems), "first_page": s.first_page}
        if not s.history:
            d["problems"].append("1쪽의 학년·반·번호 표를 찾지 못함")
        if not f.get("printed"):
            d["problems"].append("출력 날짜를 찾지 못함(학년도를 정할 수 없음)")
        if s.history and f.get("printed"):
            y, m = f["printed"]
            d["school_year"] = y if m >= 3 else y - 1
            cur = s.history[-1]
            d["cur_grade"] = cur["grade"]
            if (cur["class"], cur["number"]) != (f["class"], f["number"]):
                d["problems"].append("1쪽 표의 지금 반·번호와 아래쪽 반·번호가 다름")
        if not s.rows and not d["problems"]:
            d["problems"].append("교과학습발달상황 성적 표를 찾지 못함")
        seen = set()
        for r in s.rows:
            k = (r["grade"], r["semester"], r["subject"])
            if k in seen:
                d["problems"].append(f"{r['grade']}학년 {r['semester']}학기 {r['subject']}이 두 번 나옴")
            seen.add(k)
        res.append(d)
    out["students"] = res
    if not res:
        out["problems"].append("학생부 쪽을 찾지 못함")
    return out


def year_of(stu: dict, grade: int) -> int:
    return stu["school_year"] - (stu["cur_grade"] - grade)
