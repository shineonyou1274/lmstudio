"""우리 학교 선배 대입 기록(졸업생 지원·결과)을 넣고, 학생 카드에서 '비슷한 내신 선배' 사례로 보여 준다. AI는 쓰지 않는다.

넣는 파일: 학교가 만든 구글 시트 '대입 univ_master'를 엑셀(.xlsx)로 받은 것. '통합_master' 탭(또는 첫 줄에
졸업연도·내신등급·대학·결과가 있는 탭)을 읽는다. 한 줄 = 학생 한 명의 지원 하나.

개인정보: 이름·반·번호·학생ID는 읽지 않는다(저장하지 않는다). 같은 학생의 여러 지원을 묶으려고 파일 안의
학생ID 순서로 매긴 일련번호(p1, p2 …)만 남긴다. 새 파일을 넣으면 예전 기록은 통째로 바뀐다(시트가 원본).

선배 내신은 9등급이다. 이 학생은 학년 안 위치를 9등급으로 환산(grade_conv, 부산교육청 실측 대응표)해 견준다.
공식 환산이 아니므로 화면에 '참고'라고 밝힌다.
"""
from __future__ import annotations

import re
from statistics import median

TABLE = """CREATE TABLE IF NOT EXISTS alumni_apps (
  person TEXT NOT NULL, grad_year INTEGER, rural INTEGER NOT NULL DEFAULT 0, naesin REAL, pct_sum REAL,
  period TEXT, univ TEXT NOT NULL, major TEXT, track TEXT, result TEXT NOT NULL, outcome TEXT NOT NULL)"""
NEED = ("졸업연도", "내신등급", "대학", "결과")
NEAR = 0.3          # 비슷한 내신: 9등급 환산값 ±0.3


def _t(v) -> str:
    return "" if v is None else str(v).strip()


def _num(v):
    try:
        return float(_t(v))
    except ValueError:
        return None


def outcome(r: str) -> str:
    """결과 글자 → 합격 · 1차합격 · 불합격 · 기타."""
    r = (r or "").replace(" ", "")
    if any(k in r for k in ("불합", "탈락", "미합격")) or r in ("불", "X", "x"):
        return "불합격"
    if ("미등록" in r or "등록포기" in r) and "합" not in r:
        return "기타"             # 합격했는지 적혀 있지 않다
    if ("1차" in r or "1단계" in r) and not any(k in r for k in ("최종", "최초", "추합", "충원")):
        return "1차합격"
    if any(k in r for k in ("합격", "추합", "충원", "등록", "최초")) or r in ("합", "O", "o"):
        return "합격"
    return "기타"


def _header(ws):
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=5, values_only=True)):
        cells = [_t(c) for c in row]
        if all(n in cells for n in NEED):
            return i + 1, {c: j for j, c in enumerate(cells) if c}
    return None, None


def is_alumni_workbook(path) -> bool:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return any(_header(ws)[0] for ws in wb.worksheets)
    finally:
        wb.close()


def read_xlsx(path) -> dict:
    """→ {rows:[...], sheet, problems}. 이름·반·번호 칸은 읽지 않는다."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheets = sorted(wb.worksheets, key=lambda w: w.title != "통합_master")
        for ws in sheets:
            hr, col = _header(ws)
            if hr:
                break
        else:
            return {"rows": [], "sheet": None, "problems": ["졸업연도·내신등급·대학·결과 열이 있는 탭을 찾지 못함"]}
        get = lambda row, *names: next((row[col[n]] for n in names if n in col and col[n] < len(row)), None)  # noqa: E731
        rows, people, problems = [], {}, []
        for k, row in enumerate(ws.iter_rows(min_row=hr + 1, values_only=True), start=hr + 1):
            univ = _t(get(row, "대학_표준", "대학")) or _t(get(row, "대학"))
            res = _t(get(row, "결과"))
            if not univ and not res:
                continue
            if not univ or not res:
                problems.append(f"{k}줄: 대학 또는 결과가 비어 넣지 않음")
                continue
            key = _t(get(row, "학생ID")) or f"{_t(get(row, '졸업연도'))}-{_t(get(row, '반'))}-{_t(get(row, '번호'))}"
            person = people.setdefault(key, f"p{len(people) + 1}")
            gy = _num(get(row, "졸업연도"))
            major = _t(get(row, "학과")).split("|")[0].strip()
            rows.append({"person": person, "grad_year": int(gy) if gy else None,
                         "rural": 1 if _t(get(row, "농어촌")).upper() in ("O", "○", "Y", "1") else 0,
                         "naesin": _num(get(row, "내신등급")), "pct_sum": _num(get(row, "백분위합")),
                         "period": _t(get(row, "시기", "구분")) or "수시", "univ": univ, "major": major,
                         "track": _t(get(row, "전형유형", "전형")), "result": res, "outcome": outcome(res)})
        return {"rows": rows, "sheet": ws.title, "problems": problems, "people": len(people)}
    finally:
        wb.close()


def save(con, res) -> dict:
    con.execute(TABLE)
    con.execute("DELETE FROM alumni_apps")
    con.executemany("INSERT INTO alumni_apps VALUES (:person,:grad_year,:rural,:naesin,:pct_sum,:period,:univ,:major,:track,:result,:outcome)",
                    res["rows"])
    con.commit()
    years = sorted({r["grad_year"] for r in res["rows"] if r["grad_year"]})
    return {"rows": len(res["rows"]), "people": res.get("people", 0), "years": years}


def load(con) -> list[dict]:
    con.execute(TABLE)
    cols = ("person", "grad_year", "rural", "naesin", "pct_sum", "period", "univ", "major", "track", "result", "outcome")
    return [dict(zip(cols, r)) for r in con.execute(f"SELECT {', '.join(cols)} FROM alumni_apps")]


# ---------- 대학 탭과 잇기 ----------

def norm_univ(s: str) -> str:
    s = re.sub(r"\(.*?\)", "", (s or "").replace(" ", ""))
    return s.replace("대학교", "대").replace("캠퍼스", "")


ALIAS = {"서울대": ("서울대",), "연세대": ("연세대",), "고려대": ("고려대",), "서강대": ("서강대",), "성균관대": ("성균관대",),
         "한양대": ("한양대",), "이화여대": ("이화여대", "이화여자대"), "중앙대": ("중앙대",), "경희대": ("경희대",),
         "한국외대": ("한국외대", "한국외국어대"), "서울시립대": ("서울시립대", "시립대"), "국민대": ("국민대",),
         "부산대": ("부산대",), "경북대": ("경북대",), "전남대": ("전남대",),
         "건국대": ("건국대",), "홍익대": ("홍익대",), "아주대": ("아주대",), "인하대": ("인하대",), "인천대": ("인천대", "국립인천대"),
         "한동대": ("한동대",), "경상국립대": ("경상국립대", "국립경상대", "경상대"), "충남대": ("충남대",), "충북대": ("충북대",), "전북대": ("전북대",)}
GROUP = {"과기원·POSTECH": re.compile(r"KAIST|카이스트|한국과학기술원|포스텍|POSTECH|포항공|GIST|UNIST|DGIST|과학기술원|KENTECH|켄텍|에너지공과?대", re.I),
         "교대": re.compile(r"교대|(?<!기술)교육대|교원대"),
         "사관학교": re.compile(r"사관학교|^(육사|해사|공사)$")}


# 이름만 같은 다른 캠퍼스는 본교 탭에 넣지 않는다(합격선이 크게 다르다)
BRANCH = re.compile(r"세종|미래|원주|ERICA|에리카|안산|글로벌|용인|다빈치|안성|천안|와이즈|WISE|경주|글로컬|충주|상주|밀양|\((?:세|글|에|미|다|상|밀|천)\)", re.I)


def pane_of(univ: str) -> str | None:
    n = norm_univ(univ)
    if BRANCH.search(univ or "") and any(n.startswith(k) for k in ("고려", "연세", "한양", "한국외", "중앙", "건국", "홍익", "경북", "부산")):
        return None
    for pane, rx in GROUP.items():
        if rx.search(n):
            return pane
    for pane, names in ALIAS.items():
        if n in names:
            return pane
    return None


# ---------- 학생 카드용 요약 ----------

def _summ(rows, eq):
    """전형유형별: 지원·합격 수, 합격자 내신(중앙·범위), 비슷한 내신 지원·합격."""
    by = {}
    for r in rows:
        by.setdefault(r["track"] or "전형 미기재", []).append(r)
    out = []
    for track, rs in by.items():
        ok = [r for r in rs if r["outcome"] == "합격"]
        ns = sorted(r["naesin"] for r in ok if r["naesin"] is not None)
        near = [r for r in rs if eq is not None and r["naesin"] is not None and abs(r["naesin"] - eq) <= NEAR]
        out.append({"track": track, "n": len(rs), "ok": len(ok), "points": [(r["naesin"], r["outcome"]) for r in rs if r["naesin"] is not None and r["outcome"] in ("합격", "불합격")],
                    "first": sum(r["outcome"] == "1차합격" for r in rs),
                    "ok_med": round(median(ns), 2) if ns else None, "ok_min": ns[0] if ns else None, "ok_max": ns[-1] if ns else None,
                    "near_n": len(near), "near_ok": sum(r["outcome"] == "합격" for r in near),
                    "years": sorted({r["grad_year"] for r in rs if r["grad_year"]})})
    out.sort(key=lambda x: -x["n"])
    return out


def build(con, eq) -> dict:
    """eq: 이 학생의 9등급 환산값(없으면 None). {by_pane:{탭:[전형 요약]}, near_ok:[비슷한 내신 선배 합격 사례], total}"""
    rows = [r for r in load(con) if r["period"] != "정시"]
    if not rows:
        return {"total": 0, "by_pane": {}, "near_ok": []}
    by_pane = {}
    for r in rows:
        p = pane_of(r["univ"])
        if p:
            by_pane.setdefault(p, []).append(r)
    near_ok = []
    if eq is not None:
        seen = {}
        for r in rows:
            if r["outcome"] == "합격" and r["naesin"] is not None and abs(r["naesin"] - eq) <= NEAR:
                k = (r["univ"], r["track"])
                seen.setdefault(k, []).append(r)
        near_ok = sorted(({"univ": u, "track": t, "n": len(rs), "naesin": [r["naesin"] for r in rs],
                           "majors": sorted({r["major"] for r in rs if r["major"]})[:3]} for (u, t), rs in seen.items()),
                         key=lambda x: (-x["n"], x["univ"]))
    return {"total": len(rows), "people": len({r["person"] for r in rows}),
            "years": sorted({r["grad_year"] for r in rows if r["grad_year"]}),
            "by_pane": {p: _summ(rs, eq) for p, rs in by_pane.items()}, "near_ok": near_ok, "eq": eq}
