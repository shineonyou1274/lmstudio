"""나이스 '학교생활기록부 학년이력' PDF(반별 명렬)를 읽는다. AI는 쓰지 않는다.

모양: 맨 위에 출력일·'2학년 1반', 표에 번호 | 성명 | 학년이력(학년, 반, 번호, 담임성명). 한 학생이 여러 줄이고, 지난 학년의 반·번호가 함께 있다.
그래서 이름으로 짐작하지 않고 지난해 자리로 정확히 잇는다(동명이인도 헷갈리지 않는다).
담임 이름, 사용자 이름, 접속 주소는 읽어도 버린다(돌려주지도 저장하지도 않는다).
"""
from __future__ import annotations

import re

HEAD = ["번호", "성명", "학년이력"]


def _t(s) -> str:
    return re.sub(r"\s+", "", s or "")


def _open(path):
    import pdfplumber
    return pdfplumber.open(path)


def is_history(path) -> bool:
    try:
        with _open(path) as pdf:
            t = _t(pdf.pages[0].dedupe_chars().extract_text()) if pdf.pages else ""
    except Exception:       # 깨진 파일은 다음 읽기 단계에서 이유를 알린다
        return False
    return "학년이력" in t and "담임성명" in t and "번호" in t and "교과학습발달상황" not in t


def school_year(text: str) -> int | None:
    """출력일 2026.12.22 → 2026학년도. 1·2월에 뽑았으면 지난해 학년도."""
    m = re.search(r"(20\d\d)\.(\d\d)\.(\d\d)", text or "")
    return int(m.group(1)) - (int(m.group(2)) <= 2) if m else None


def read_pdf(path) -> dict:
    """{year, students:[{name, grade, class, number, history:[(학년, 반, 번호), …]}], problems:[(누구, 이유)]}"""
    got, problems, year, head = [], [], None, None
    with _open(path) as pdf:
        for pg in pdf.pages:
            pg = pg.dedupe_chars()          # 굵은 글자는 같은 자리에 두 번 찍혀 있다
            year = year or school_year(pg.extract_text())
            for tb in pg.find_tables():
                rows = [[_t(c) for c in r] for r in tb.extract()]
                if not rows or len(rows[0]) != 6 or rows[0][:3] != HEAD:
                    continue
                m = re.search(r"([1-3])학년(\d{1,2})반", _t(pg.crop((0, 0, pg.width, max(tb.bbox[1], 1))).extract_text()))
                head = (int(m.group(1)), int(m.group(2))) if m else head      # 이어지는 쪽에는 반이 다시 적히지 않는다
                first = True
                for num, name, g, c, n, _teacher in rows[1:]:
                    if not (g.isdigit() and c.isdigit() and n.isdigit()):
                        continue
                    if num:
                        last = got[-1] if got else None
                        # 쪽이 넘어가면 같은 학생의 번호·이름이 한 번 더 적힌다
                        if not (first and last and (last["num"], last["name"], last["head"]) == (num, name, head)):
                            got.append({"num": num, "name": name, "head": head, "history": []})
                    first = False
                    if got:
                        got[-1]["history"].append((int(g), int(c), int(n)))
    out, seen = [], {}
    for s in got:
        g, c, n = s["history"][-1] if s["history"] else (0, 0, 0)
        who = f"{s['num']}번 {s['name']}"
        if not s["name"] or not s["num"].isdigit() or int(s["num"]) != n or (s["head"] and s["head"] != (g, c)):
            problems.append((who, "학년이력 마지막 줄이 이 반·번호와 다름 → 나이스에서 학년이력을 확인"))
            continue
        if g != max(h[0] for h in s["history"]):
            problems.append((who, "학년이력의 학년 순서가 이상함"))
            continue
        if (g, c, n) in seen:
            problems.append((who, f"{g}학년 {c}반 {n}번이 파일에 두 번 나옴"))
            continue
        seen[(g, c, n)] = True
        out.append({"name": s["name"], "grade": g, "class": c, "number": n, "history": s["history"]})
    return {"year": year, "students": out, "problems": problems}
