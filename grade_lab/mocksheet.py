"""학교에서 OMR로 읽어 만든 '모의고사 성적 시트'(구글 시트 → 엑셀 .xlsx로 받은 것)를 읽는다. AI는 쓰지 않는다.

시트 모양 (학년마다 시트 하나: '1학년 data', '2학년 data', '3학년_data' 처럼 이름에 'N학년'과 'data')
  1줄: 묶음 이름  예) 2학년 | | | 한국사 | | 국어 | | | | | 수학 … | 통합사회 … | 국수영 …
  2줄: 칸 이름    예) 반 | 번호 | 이름 | 원점수 | 등급 | 영역 | 원점수 | 표준점수 | 백분위 | 등급 …
  묶음 이름은 첫 칸에만 있고 오른쪽 빈칸은 같은 묶음이다.
  3줄부터 학생 한 명이 한 줄.

묶음 → 영역
  한국사·국어·수학·영어 → 그대로
  통합사회·사탐 → 사회,  통합과학·과탐 → 과학
  탐구1·탐구2(3학년 선택 탐구) → 과목명을 보고 사회 또는 과학
  국수영·국수탐 같은 총점, 순위 시트, 탐구 시트는 읽지 않는다(우리가 다시 계산한다).

시험 이름은 파일 이름(구글 시트 제목)에서 찾는다. 예) '6월 모의고사 성적(2026).xlsx' → 2026년 6월.
"""
from __future__ import annotations

import re
from pathlib import Path

SHEET_NAME = re.compile(r"([123])\s*학년.*data", re.I)
GROUP_AREA = {"한국사": "한국사", "국어": "국어", "수학": "수학", "영어": "영어",
              "통합사회": "사회", "사탐": "사회", "사회탐구": "사회",
              "통합과학": "과학", "과탐": "과학", "과학탐구": "과학"}
CHOICE_GROUPS = ("탐구1", "탐구2")
FIELD = {"원점수": "raw", "표준점수": "std", "백분위": "percentile", "등급": "grade", "영역": "subject", "과목명": "subject"}
SCIENCE = re.compile(r"물리|화학|생명|지구|과학")
SOCIAL = re.compile(r"윤리|지리|역사|세계사|동아시아|한국사|경제|정치|법|사회|문화")


def exam_from_name(name: str) -> dict | None:
    """파일 이름에서 연도와 달. 둘 다 있어야 한다."""
    y = re.search(r"(20\d\d)", name)
    m = re.search(r"(?<!\d)(1[0-2]|0?[1-9])\s*월", name)
    if not (y and m):
        return None
    year, month = int(y.group(1)), int(m.group(1))
    # '2027학년도 6월 모의평가'는 2026년에 본 시험이다(평가원은 대입 학년도로 이름을 붙인다)
    if re.search(r"20\d\d\s*학년도", name) and re.search(r"모의평가|모평|수능", name) and month in (6, 9, 11):
        year -= 1
    return {"year": year, "month": month}


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s in ("", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _txt(v) -> str:
    return re.sub(r"\s+", "", str(v)) if v is not None else ""


def is_mock_workbook(path) -> bool:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True)
    try:
        return any(SHEET_NAME.search(ws.title) for ws in wb.worksheets)
    finally:
        wb.close()


def _columns(top, field_row):
    """칸 번호 → (묶음, 칸 이름). 묶음 이름은 오른쪽으로 이어진다."""
    cols, group = {}, ""
    for i, f in enumerate(field_row):
        g = _txt(top[i]) if i < len(top) else ""
        if g:
            group = g
        f = _txt(f)
        if f:
            cols[i] = (group, f)
    return cols


def _area_of_choice(subject: str) -> str | None:
    if SCIENCE.search(subject):
        return "과학"
    if SOCIAL.search(subject):
        return "사회"
    return None


def read_sheet(rows: list[list], grade: int) -> dict:
    """rows: 시트의 모든 줄(값 목록). → {grade, students:[{row, class, number, name, areas, problems}], problems}"""
    res = {"grade": grade, "students": [], "problems": []}
    if len(rows) < 3:
        res["problems"].append("학생 줄이 없음")
        return res
    cols = _columns(rows[0], rows[1])
    key = {f: i for i, (g, f) in cols.items() if f in ("반", "번호", "이름", "성명")}
    if not {"반", "번호"} <= key.keys() or not ({"이름", "성명"} & key.keys()):
        res["problems"].append("2번째 줄에서 반·번호·이름 칸을 찾지 못함")
        return res
    name_col = key.get("이름", key.get("성명"))
    groups: dict[str, dict[str, int]] = {}
    for i, (g, f) in cols.items():
        if f in FIELD and (g in GROUP_AREA or g in CHOICE_GROUPS):
            groups.setdefault(g, {})[FIELD[f]] = i
    if not groups:
        res["problems"].append("영역 칸(국어·수학·영어 …)을 찾지 못함")
        return res
    for r_no, row in enumerate(rows[2:], start=3):
        cell = lambda i: row[i] if i < len(row) else None
        c, n, nm = _num(cell(key["반"])), _num(cell(key["번호"])), _txt(cell(name_col))
        if c is None or n is None or not nm:
            continue                      # 빈 줄, 맨 아래 평균 줄 등
        st = {"row": r_no, "class": int(c), "number": int(n), "name": nm, "areas": {}, "problems": [], "warnings": []}
        for g, f in groups.items():
            a = {k: (_txt(cell(i)) or None) if k == "subject" else _num(cell(i)) for k, i in f.items()}
            if a.get("raw") is None and a.get("grade") is None:
                continue                  # 응시하지 않은 영역
            if a.get("grade") is not None:
                a["grade"] = int(a["grade"])
                if not 1 <= a["grade"] <= 9:
                    st["problems"].append(f"{g} 등급이 1~9가 아님")
                    continue
            if a.get("percentile") is not None and not 0 <= a["percentile"] <= 100:
                st["problems"].append(f"{g} 백분위가 0~100이 아님")
                continue
            area = GROUP_AREA.get(g) or _area_of_choice(a.get("subject") or "")
            if not area:
                st["problems"].append(f"{g} 과목명으로 사회·과학을 정하지 못함")
                continue
            if area in st["areas"]:
                st["warnings"].append(f"탐구 두 과목이 모두 {area} 계열이라 둘째 과목은 넣지 않음")
                continue
            st["areas"][area] = a
        if st["areas"]:
            res["students"].append(st)
    seen = {}
    for s in res["students"]:
        k = (s["class"], s["number"])
        if k in seen:
            res["problems"].append(f"{grade}학년 {k[0]}반 {k[1]}번이 두 줄(시트 {seen[k]}·{s['row']}줄)")
        seen[k] = s["row"]
    return res


def read_xlsx(path) -> dict:
    """→ {exam:{year, month}|None, sheets:[read_sheet 결과 + title], problems}"""
    import openpyxl
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    out = {"exam": exam_from_name(Path(path).stem), "sheets": [], "problems": []}
    try:
        for ws in wb.worksheets:
            m = SHEET_NAME.search(ws.title)
            if not m:
                continue
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            sh = read_sheet(rows, int(m.group(1)))
            sh["title"] = ws.title
            out["sheets"].append(sh)
    finally:
        wb.close()
    if not out["sheets"]:
        out["problems"].append("'N학년 data' 이름의 시트가 없음")
    return out
