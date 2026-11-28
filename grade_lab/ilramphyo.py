"""나이스 '전과목 성적 일람표' 엑셀(.xlsx)을 읽는다. AI는 쓰지 않는다.

두 종류를 자동으로 구분한다.
  - 지필 회차: 제목에 'N회 정기시험'  → 과목별 지필 원점수
  - 학기말   : 제목에 '학기말'        → 과목별 학기 환산 합계(소수 둘째 자리)
열: 반, 번호, 성명, 과목명(학점) …, 총점, 평균. 맨 아래에 '총점', '평균' 줄.
빈칸은 그 과목을 듣지 않는 학생(선택 과목)이다.

검산: 학생마다 과목 점수의 합이 '총점'과 같은지, 맨 아래 '총점'·'평균' 줄이 학생 점수와 맞는지.

실행:  python grade_lab\\ilramphyo.py 일람표.xlsx --check   (이름·점수 없이 검산 결과만)
필요:  pip install openpyxl
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SUBJ_HEAD = re.compile(r"^\s*(.+?)\s*\(\s*(\d+)\s*\)\s*$")


def _num(v):
    if v is None or (isinstance(v, str) and v.strip() in ("", "-")):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def read_xlsx(path) -> dict:
    import openpyxl
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.worksheets[0]
    res = {"meta": {}, "subjects": [], "students": [], "footer": {}, "problems": []}
    top = [str(ws.cell(r, c).value) for r in range(1, 6) for c in range(1, ws.max_column + 1) if ws.cell(r, c).value]
    text = " ".join(top)
    m = re.search(r"(\d{4})\s*학년도\s*제?\s*(\d)\s*학기", text)
    g = re.search(r"\(\s*(\d)\s*학년", text)
    if not (m and g and "일람표" in text):
        res["problems"].append("제목(학년도·학기·학년, '일람표')을 찾지 못함")
        return res
    kind, rnd = None, None
    if "학기말" in text:
        kind = "학기말"
    else:
        r = re.search(r"(\d)\s*회\s*정기시험", text)
        if r:
            kind, rnd = "지필", int(r.group(1))
    if not kind:
        res["problems"].append("지필 회차(N회 정기시험)인지 학기말인지 알 수 없음")
        return res
    res["meta"] = {"school_year": int(m.group(1)), "semester": int(m.group(2)), "grade": int(g.group(1)),
                   "kind": kind, "round": rnd}

    head_row = None
    for r in range(1, 15):
        if any(str(ws.cell(r, c).value or "").strip() == "성명" for c in range(1, ws.max_column + 1)):
            head_row = r
            break
    if not head_row:
        res["problems"].append("머리줄(성명)을 찾지 못함")
        return res
    cols = {}
    for c in range(1, ws.max_column + 1):
        v = str(ws.cell(head_row, c).value or "").strip()
        if v in ("반", "번호", "성명", "총점", "평균"):
            cols[v] = c
        elif SUBJ_HEAD.match(v):
            name, credits = SUBJ_HEAD.match(v).groups()
            res["subjects"].append({"name": name, "credits": int(credits), "col": c})
    if not all(k in cols for k in ("반", "번호", "성명")) or not res["subjects"]:
        res["problems"].append("반·번호·성명 또는 과목 열을 찾지 못함")
        return res

    for r in range(head_row + 1, ws.max_row + 1):
        label = str(ws.cell(r, cols["반"]).value or "").strip()
        if label in ("총점", "평균"):
            res["footer"][label] = {s["name"]: _num(ws.cell(r, s["col"]).value) for s in res["subjects"]}
            continue
        cls, no = _num(ws.cell(r, cols["반"]).value), _num(ws.cell(r, cols["번호"]).value)
        name = str(ws.cell(r, cols["성명"]).value or "").strip()
        if cls is None or no is None or not name:
            continue
        scores = {s["name"]: _num(ws.cell(r, s["col"]).value) for s in res["subjects"]}
        res["students"].append({"class": int(cls), "number": int(no), "name": name, "row": r, "scores": scores,
                                "total": _num(ws.cell(r, cols["총점"]).value) if "총점" in cols else None,
                                "mean": _num(ws.cell(r, cols["평균"]).value) if "평균" in cols else None})
    res["problems"] += check(res)
    return res


def check(res) -> list[str]:
    out = []
    seen = set()
    for st in res["students"]:
        key = (st["class"], st["number"])
        if key in seen:
            out.append(f"{st['row']}행: 같은 반·번호가 두 번 있음")
        seen.add(key)
        vals = [v for v in st["scores"].values() if v is not None]
        if st["total"] is not None and abs(sum(vals) - st["total"]) > 0.011:
            out.append(f"{st['row']}행: 과목 점수 합이 총점과 다름")
    for subj in res["subjects"]:
        vals = [st["scores"][subj["name"]] for st in res["students"] if st["scores"][subj["name"]] is not None]
        tot = res["footer"].get("총점", {}).get(subj["name"])
        avg = res["footer"].get("평균", {}).get(subj["name"])
        if vals and tot is not None and abs(sum(vals) - tot) > 0.011 * len(vals):
            out.append(f"{subj['name']}: 학생 점수 합이 맨 아래 총점과 다름")
        if vals and avg is not None and abs(sum(vals) / len(vals) - avg) > 0.051:
            out.append(f"{subj['name']}: 학생 점수 평균이 맨 아래 평균과 다름")
    if not res["footer"]:
        out.append("맨 아래 총점·평균 줄이 없어 합계 검산을 못 함")
    return out


def summary(res) -> str:
    m = res["meta"]
    lines = [f"{m.get('school_year')}학년도 {m.get('semester')}학기 {m.get('grade')}학년 · "
             f"{m.get('kind')}{'' if not m.get('round') else ' ' + str(m['round']) + '회'}",
             f"학생 {len(res['students'])}명 · 반 {len({s['class'] for s in res['students']})}개 · 과목 {len(res['subjects'])}개 · 확인 필요 {len(res['problems'])}건"]
    for p in res["problems"][:20]:
        lines.append(f"  - {p}")
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    print(summary(read_xlsx(sys.argv[1])))
