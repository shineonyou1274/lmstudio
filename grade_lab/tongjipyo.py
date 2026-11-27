"""전국연합학력평가 '성적통지표(학생용)' PDF를 읽는다. AI는 쓰지 않는다.

PDF 안에 들어 있는 글자와 그 위치를 그대로 꺼내, 칸 이름(영역, 배점, 답안, 정답 …)을 기준으로 값을 찾는다.
읽은 뒤에는 스스로 검산해, 맞지 않는 학생은 '확인 필요'로 표시한다.

실행 (선생님 PC):
  python grade_lab\\tongjipyo.py 통지표.pdf            → 몇 명을 읽었고 확인이 필요한 곳이 어디인지 보여 줌
  python grade_lab\\tongjipyo.py 통지표.pdf --check    → 이름·점수 없이 검산 결과만 보여 줌(다른 사람에게 보여 줘도 되는 요약)

필요: pip install pdfplumber  (처음 한 번)
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

N_ITEMS = {"국어": 45, "수학": 30, "영어": 45, "한국사": 20, "사회탐구": 25, "과학탐구": 25}
GRID1_SUBJECTS = ["국어", "수학", "영어", "한국사"]
AREA_ROWS = ["국어", "수학", "영어", "한국사", "사회", "과학"]
ITEMS_OF_AREA = {"국어": "국어", "수학": "수학", "영어": "영어", "한국사": "한국사", "사회": "사회탐구", "과학": "과학탐구"}
ROW_KINDS = {"답안": "answer", "정답": "key", "채점결과": "ok", "정답률": "band"}
# 절대평가 과목의 원점수 → 등급 기준
ABS_CUTS = {"영어": [90, 80, 70, 60, 50, 40, 30, 20], "한국사": [40, 35, 30, 25, 20, 15, 10, 5]}
MATH_SUBJECTIVE_FROM = 22


# ---------- 글자 모으기 ----------

class W:
    """PDF 글자 한 덩어리(단어)."""
    __slots__ = ("text", "x0", "x1", "top", "bottom")

    def __init__(self, d):
        d = dict(d, text=d["text"].replace("＼", "\\"))  # 전각 역슬래시도 같은 글자로
        self.text, self.x0, self.x1, self.top, self.bottom = d["text"], d["x0"], d["x1"], d["top"], d["bottom"]

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2

    @property
    def cy(self):
        return (self.top + self.bottom) / 2

    def __repr__(self):
        return f"W({self.text!r} {self.cx:.0f},{self.cy:.0f})"


def lines_of(words, tol=2.5):
    """세로 위치가 비슷한 글자끼리 한 줄로 묶는다."""
    out = []
    for w in sorted(words, key=lambda w: (w.cy, w.x0)):
        if out and abs(out[-1][0] - w.cy) <= tol:
            out[-1][1].append(w)
        else:
            out.append([w.cy, [w]])
    return [sorted(ws, key=lambda w: w.x0) for _, ws in out]


def find_phrase(words, phrase, *, ymin=-1e9, ymax=1e9, xmin=-1e9, xmax=1e9, gap=22):
    """띄어 쓴 제목('국 어 영 역')도 찾을 수 있게, 같은 줄에서 이어진 단어들을 붙여 phrase와 비교한다.
    찾은 것들을 [(x0, x1, cy)] 목록으로 돌려준다."""
    target = phrase.replace(" ", "")
    hits = []
    cand = [w for w in words if ymin <= w.cy <= ymax and xmin <= w.cx <= xmax]
    for line in lines_of(cand):
        for i in range(len(line)):
            acc, x1 = "", None
            for j in range(i, len(line)):
                if j > i and line[j].x0 - x1 > gap:
                    break
                acc += line[j].text
                x1 = line[j].x1
                if acc == target:
                    hits.append((line[i].x0, x1, sum(w.cy for w in line[i:j + 1]) / (j - i + 1)))
                    break
                if not target.startswith(acc):
                    break
    return hits


def to_num(s):
    s = (s or "").strip()
    if s in ("", "-"):
        return None
    try:
        return float(s) if "." in s else int(s)
    except ValueError:
        return None


# ---------- 한 쪽 읽기 ----------

def parse_page(page) -> dict:
    words = [W(d) for d in page.extract_words(x_tolerance=1.2, y_tolerance=2, keep_blank_chars=False)]
    text = page.extract_text() or ""
    rec = {"exam": {}, "student": {}, "areas": {}, "subareas": {}, "supplement": {}, "items": {},
           "inquiry_names": {}, "page": {}, "problems": []}

    m = re.search(r"(\d{4})학년도\s*(\d{1,2})월\s*고\s*(\d)\s*전국연합학력평가", text)
    if m:
        rec["exam"] = {"year": int(m.group(1)), "month": int(m.group(2)), "grade": int(m.group(3))}
    else:
        rec["problems"].append("시험 이름(학년도·월·학년)을 찾지 못함")
    m = re.search(r"총\s*(\d+)\s*명\s*중\s*(\d+)\s*번째", text)
    if m:
        rec["page"] = {"index": int(m.group(2)), "total": int(m.group(1))}

    _header(words, rec)
    grid_heads = find_phrase(words, "영역\\문항")
    if len(grid_heads) < 2:
        rec["problems"].append("문항 표 제목(영역\\문항)을 찾지 못함")
        return rec
    sub_top = find_phrase(words, "국어영역")
    y_sub = sub_top[0][2] if sub_top else grid_heads[0][2]
    _areas(words, rec, y_sub)
    if sub_top:
        _subareas(words, rec, y_sub - 4, grid_heads[0][2])
    _grid1(words, rec, grid_heads[0][2], grid_heads[1][2])
    _grid2(words, rec, grid_heads[1][2])
    return rec


def _header(words, rec):
    labels = ["학교명", "학년", "반", "번호", "성명", "실시일"]
    pos = {}
    for lab in labels:
        hits = find_phrase(words, lab, ymax=80)
        if hits:
            pos[lab] = hits[0]
    if "성명" not in pos or "학교명" not in pos:
        rec["problems"].append("학교명·성명 칸을 찾지 못함")
        return
    y_lab = pos["성명"][2]
    below = [w for w in words if y_lab + 3 < w.cy < y_lab + 25 and w.x0 >= pos["학교명"][0] - 30]
    if not below:
        return
    first = min(w.cy for w in below)
    row = [w for w in below if abs(w.cy - first) <= 3]
    got = defaultdict(list)
    for w in row:
        lab = min(pos, key=lambda k: abs((pos[k][0] + pos[k][1]) / 2 - w.cx))
        got[lab].append(w.text)
    st = rec["student"]
    st["grade"] = to_num("".join(got["학년"]))
    st["class"] = to_num("".join(got["반"]))
    st["number"] = to_num("".join(got["번호"]))
    st["name"] = "".join(got["성명"])
    rec["exam"]["school"] = " ".join(got["학교명"])
    d = re.findall(r"\d+", " ".join(got["실시일"]))
    if len(d) == 3:
        rec["exam"]["date"] = f"{int(d[0]):04d}-{int(d[1]):02d}-{int(d[2]):02d}"


def _areas(words, rec, y_bottom):
    top = find_phrase(words, "원점수", ymax=y_bottom)
    if not top:
        rec["problems"].append("영역별 점수 표를 찾지 못함")
        return
    y_top = top[0][2]
    head = find_phrase(words, "배점", ymin=y_top, ymax=y_bottom)
    if not head:
        rec["problems"].append("영역별 점수 표의 '배점' 칸을 찾지 못함")
        return
    y_head = head[0][2]
    hl = [w for w in words if abs(w.cy - y_head) <= 3]
    names = ["배점", "득점", "범위", "득점", "학급석차", "학교석차", "전국백분위", "등급"]
    seq = [w for w in hl if w.text in set(names)]
    cols = []
    for w in seq:
        if len(cols) < len(names) and w.text == names[len(cols)]:
            cols.append((["max", "raw", "std_range", "std", "class_rank", "school_rank", "percentile", "grade"][len(cols)], w.cx))
    tk = find_phrase(words, "응시자수", ymin=y_top - 5, ymax=y_head + 5)
    if tk:
        cols.append(("takers", (tk[0][0] + tk[0][1]) / 2))
    col_x = dict(cols)
    first_val_x = col_x["max"] - 15
    for label in AREA_ROWS:
        hits = find_phrase(words, label, ymin=y_head + 3, ymax=y_bottom - 3, xmax=first_val_x)
        if not hits:
            rec["problems"].append(f"영역 점수: '{label}' 줄을 찾지 못함")
            continue
        cy = hits[0][2]
        row = [w for w in words if abs(w.cy - cy) <= 3 and w.x0 > first_val_x]
        joined = " ".join(w.text for w in row)
        vals = {}
        for w in row:
            key, x = min(cols, key=lambda c: abs(c[1] - w.cx))
            if abs(x - w.cx) < 25 and key not in vals:
                vals[key] = w.text
        r = {"max": to_num(vals.get("max")), "raw": to_num(vals.get("raw")), "takers": to_num(vals.get("takers"))}
        m = re.search(r"원점수에\s*의한\s*등급\s*\(\s*([\d-]+)\s*\)", joined)
        if m:
            r["grade"] = to_num(m.group(1))
        else:
            r.update({"std_range": vals.get("std_range"), "std": to_num(vals.get("std")),
                      "class_rank": vals.get("class_rank"), "school_rank": vals.get("school_rank"),
                      "percentile": to_num(vals.get("percentile")), "grade": to_num(vals.get("grade"))})
        rec["areas"][label] = r


def _subareas(words, rec, y_top, y_bottom):
    region = [w for w in words if y_top + 3 < w.cy < y_bottom - 3]
    heads = sorted(find_phrase(region, "세부영역"), key=lambda h: h[0])
    if len(heads) < 3:
        rec["problems"].append("세부영역 표의 머리줄을 찾지 못함")
        return
    y_hdr = heads[0][2]
    avg = sorted((h for h in find_phrase(region, "전국평균") if abs(h[2] - y_hdr) < 3), key=lambda h: h[0])
    starts = [h[0] - 3 for h in heads[:3]] + [avg[-1][1] + 3 if avg else heads[2][0] + 120]
    for bi, subj in enumerate(("국어", "수학", "영어")):
        x0, x1 = starts[bi], starts[bi + 1]
        blk = [w for w in region if x0 <= w.cx < x1]
        colx = {}
        for name in ("배점", "득점", "전국평균"):
            h = [h for h in find_phrase(blk, name) if abs(h[2] - y_hdr) < 3]
            if h:
                colx[name] = (h[0][0] + h[0][1]) / 2
        if len(colx) < 3:
            rec["problems"].append(f"{subj} 세부영역 머리줄을 찾지 못함")
            continue
        label_edge = colx["배점"] - 12
        body = [w for w in blk if w.cy > y_hdr + 3]
        vals = [w for w in body if w.cx >= label_edge]
        labs = [w for w in body if w.cx < label_edge]
        vlines = [l for l in lines_of(vals) if l]
        ys = [sum(w.cy for w in l) / len(l) for l in vlines]
        rows = []
        for li, l in enumerate(vlines):
            got = {}
            for w in l:
                k = min(("배점", "득점", "전국평균"), key=lambda c: abs(colx[c] - w.cx))
                got[k] = to_num(w.text)
            own = [w for w in labs if min(range(len(ys)), key=lambda i: abs(ys[i] - w.cy)) == li]
            name = "".join(w.text for w in sorted(own, key=lambda w: (round(w.cy), w.x0)))
            rows.append({"name": name, "max": got.get("배점"), "got": got.get("득점"), "national": got.get("전국평균")})
        rec["subareas"][subj] = rows
    # 보충학습: 영어 세부영역 오른쪽부터 '오류코드' 칸까지
    err = find_phrase(words, "오류코드", ymin=y_top - 3, ymax=y_top + 12)
    x0, x1 = starts[3], (err[0][1] + 5 if err else 1e9)
    blk = [w for w in region if x0 <= w.cx < x1]
    for line in lines_of(blk):
        label = "".join(w.text for w in line if not re.fullmatch(r"[\d,\-]+", w.text))
        nums = [w.text for w in line if re.fullmatch(r"[\d,]+|-", w.text)]
        for subj in ("국어", "수학", "영어", "한국사", "사회탐구", "과학탐구"):
            if label == subj and nums:
                rec["supplement"][subj] = [int(x) for x in nums[0].split(",") if x] if nums[0] != "-" else []


TOKEN = {
    "answer": re.compile(r"^[1-578]$"),
    "key": re.compile(r"^[1-5]$"),
    "ok": re.compile(r"^[OX]$"),
    "band": re.compile(r"^[A-E]$"),
}
SUBJECTIVE = re.compile(r"^[0-9BD]{3}$")


def _split_merged(w, kind):
    """칸이 좁아 여러 글자가 한 단어로 붙어 나온 경우(예: 'OOX')를 글자마다 나눈다."""
    t = w.text
    if len(t) > 1 and all(TOKEN[kind].match(c) for c in t):
        step = (w.x1 - w.x0) / len(t)
        out = []
        for i, c in enumerate(t):
            nw = W({"text": c, "x0": w.x0 + i * step, "x1": w.x0 + (i + 1) * step, "top": w.top, "bottom": w.bottom})
            out.append(nw)
        return out
    return [w]


def _row_labels(words, y0, y1, xmax):
    rl = [w for w in words if y0 < w.cy < y1 and w.text in ROW_KINDS and w.cx < xmax]
    return sorted(rl, key=lambda w: w.cy)


def _assign(tokens, cols, rec, subj, kind, problems):
    """토큰을 가장 가까운 문항 칸에 넣는다."""
    width = min(b - a for a, b in zip(sorted(cols.values()), sorted(cols.values())[1:])) if len(cols) > 1 else 20
    out = {}
    for w in tokens:
        no = min(cols, key=lambda n: abs(cols[n] - w.cx))
        if abs(cols[no] - w.cx) > width * 0.6:
            problems.append(f"{subj} {kind}: 어느 문항 칸인지 알 수 없는 값 '{w.text}'")
            continue
        if no in out:
            problems.append(f"{subj} {no}번 {kind}: 값이 두 개")
        out[no] = w.text
    return out


def _grid1(words, rec, y_head, y_next):
    head = [w for w in words if abs(w.cy - y_head) <= 3 and re.fullmatch(r"\d{1,2}", w.text)]
    cols = {int(w.text): w.cx for w in head}
    if len(cols) < 45:
        rec["problems"].append(f"문항 표 머리 번호가 {len(cols)}개뿐")
    first_col = min(cols.values()) if cols else 0
    labels = _row_labels(words, y_head + 3, y_next - 3, first_col)
    subj_pos = []
    for s in GRID1_SUBJECTS:
        for h in find_phrase(words, s, ymin=y_head + 3, ymax=y_next - 3, xmax=first_col - 20):
            subj_pos.append((s, h[2]))
    data = defaultdict(lambda: defaultdict(dict))
    for lab in labels:
        if not subj_pos:
            break
        subj = min(subj_pos, key=lambda p: abs(p[1] - lab.cy))[0]
        kind = ROW_KINDS[lab.text]
        row = [w for w in words if abs(w.cy - lab.cy) <= 3 and w.x0 > lab.x1 + 1]
        if subj == "수학":
            boundary = (cols.get(21, 0) + cols.get(22, 1e9)) / 2
            obj = [t for w in row if w.cx < boundary for t in _split_merged(w, kind) if TOKEN[kind].match(t.text)]
            data[subj][kind].update(_assign(obj, {n: x for n, x in cols.items() if n <= 21}, rec, subj, kind, rec["problems"]))
            pat = SUBJECTIVE if kind in ("answer", "key") else TOKEN[kind]
            rest = sorted((w for w in row if w.cx >= boundary and pat.match(w.text)), key=lambda w: w.x0)
            for i, w in enumerate(rest):
                data[subj][kind][MATH_SUBJECTIVE_FROM + i] = w.text
        else:
            toks = [t for w in row for t in _split_merged(w, kind) if TOKEN[kind].match(t.text)]
            data[subj][kind].update(_assign(toks, cols, rec, subj, kind, rec["problems"]))
    for subj in GRID1_SUBJECTS:
        rec["items"][subj] = _rows_to_items(data[subj], N_ITEMS[subj], subj, rec["problems"])


def _grid2(words, rec, y_head):
    head = sorted((w for w in words if abs(w.cy - y_head) <= 3 and re.fullmatch(r"\d{1,2}", w.text)), key=lambda w: w.cx)
    runs, cur = [], []
    for w in head:
        if cur and int(w.text) <= int(cur[-1].text):
            runs.append(cur)
            cur = []
        cur.append(w)
    if cur:
        runs.append(cur)
    if len(runs) < 2:
        rec["problems"].append("탐구 문항 표 머리 번호를 찾지 못함")
        return
    groups = {"사회탐구": {int(w.text): w.cx for w in runs[0]}, "과학탐구": {int(w.text): w.cx for w in runs[1]}}
    split = (max(groups["사회탐구"].values()) + min(groups["과학탐구"].values())) / 2
    first_col = min(groups["사회탐구"].values())
    lab2 = find_phrase(words, "제2외국어", ymin=y_head + 3, xmax=first_col)
    y_end = lab2[0][2] - 3 if lab2 else y_head + 200
    labels = _row_labels(words, y_head + 3, y_end, first_col)
    data = {k: defaultdict(dict) for k in groups}
    for lab in labels:
        kind = ROW_KINDS[lab.text]
        row = [w for w in words if abs(w.cy - lab.cy) <= 3 and w.x0 > lab.x1 + 1]
        toks = [t for w in row for t in _split_merged(w, kind) if TOKEN[kind].match(t.text)]
        for subj, cols in groups.items():
            mine = [t for t in toks if (t.cx < split) == (subj == "사회탐구")]
            data[subj][kind].update(_assign(mine, cols, rec, subj, kind, rec["problems"]))
    nm = find_phrase(words, "과목명", ymin=y_head + 3, ymax=y_end, xmax=first_col)
    if nm:
        row = [w for w in words if abs(w.cy - nm[0][2]) <= 3 and w.x0 > first_col - 10]
        rec["inquiry_names"] = {"사회탐구": "".join(w.text for w in row if w.cx < split) or None,
                                "과학탐구": "".join(w.text for w in row if w.cx >= split) or None}
    for subj in groups:
        rec["items"][subj] = _rows_to_items(data[subj], N_ITEMS[subj], subj, rec["problems"])


def _rows_to_items(d, n, subj, problems):
    if not any(d.values()):
        return []          # 응시하지 않은 영역
    items = []
    for no in range(1, n + 1):
        r = {"no": no, "answer": d["answer"].get(no), "key": d["key"].get(no),
             "ok": {"O": True, "X": False}.get(d["ok"].get(no)), "band": d["band"].get(no)}
        missing = [k for k, v in r.items() if v is None]
        if missing:
            problems.append(f"{subj} {no}번: {', '.join(missing)} 칸이 비어 있음")
        items.append(r)
    return items


# ---------- 검산 ----------

def subjective_value(s):
    """주관식 세 자리 표기를 수로 바꾼다. B는 빈 자리, D는 중복 표기.
    'BB3'·'B03'·'003'은 모두 3. 빈 자리가 앞쪽이 아닌 곳에 있거나(B0B) 중복이 있으면 None(오답)."""
    if not s or "D" in s:
        return None
    body = s.lstrip("B")
    if not body or "B" in body or not body.isdigit():
        return None
    return int(body)


def check(rec) -> list[str]:
    """읽은 값끼리 서로 맞는지 확인한다. 맞지 않는 곳을 문장으로 돌려준다."""
    out = []
    for subj, rows in rec["items"].items():
        for r in rows:
            if r["answer"] is None or r["key"] is None or r["ok"] is None:
                continue
            ans = r["answer"]
            if subj == "수학" and r["no"] >= MATH_SUBJECTIVE_FROM:
                a, k = subjective_value(ans), subjective_value(r["key"])
                expect = a is not None and a == k
            else:
                expect = ans == r["key"]
            if expect != r["ok"]:
                out.append(f"{subj} {r['no']}번: 답안 {ans}·정답 {r['key']}인데 채점결과가 {'O' if r['ok'] else 'X'}")
    for subj, rows in rec["subareas"].items():
        area = rec["areas"].get(subj) or {}
        if area.get("raw") is None:
            continue
        mx = sum(r["max"] for r in rows if r["max"] is not None)
        got = sum(r["got"] for r in rows if r["got"] is not None)
        if mx != area.get("max"):
            out.append(f"{subj}: 세부영역 배점 합 {mx} ≠ 만점 {area.get('max')}")
        if got != area["raw"]:
            out.append(f"{subj}: 세부영역 득점 합 {got} ≠ 원점수 {area['raw']}")
    for subj, cuts in ABS_CUTS.items():
        a = rec["areas"].get(subj) or {}
        if a.get("raw") is not None and a.get("grade") is not None:
            g = next((i + 1 for i, c in enumerate(cuts) if a["raw"] >= c), 9)
            if g != a["grade"]:
                out.append(f"{subj}: 원점수 {a['raw']}이면 {g}등급인데 {a['grade']}등급으로 적힘")
    for label, subj in ITEMS_OF_AREA.items():
        a = rec["areas"].get(label) or {}
        if a.get("raw") is not None and not rec["items"].get(subj):
            out.append(f"{label}: 원점수는 있는데 문항 표가 비어 있음")
    return out


def read_pdf(path) -> dict:
    import pdfplumber
    pages, problems = [], []
    with pdfplumber.open(path) as pdf:
        n = len(pdf.pages)
        for i, page in enumerate(pdf.pages, 1):
            rec = parse_page(page)
            rec["problems"] += check(rec)
            rec["page"].setdefault("index", None)
            rec["page"]["pdf_page"] = i
            pages.append(rec)
    # 파일 전체 검산: 같은 시험·학교인지, 쪽 번호와 인원이 맞는지, 같은 학생이 두 번 있는지
    exams = {(p["exam"].get("year"), p["exam"].get("month"), p["exam"].get("grade"), p["exam"].get("school")) for p in pages}
    if len(exams) > 1:
        problems.append(f"한 파일에 서로 다른 시험·학교가 섞여 있음: {len(exams)}가지")
    totals = {p["page"].get("total") for p in pages}
    if totals != {n}:
        problems.append(f"통지표에 적힌 인원({', '.join(map(str, sorted(t for t in totals if t)))})과 PDF 쪽 수({n})가 다름")
    seen = defaultdict(list)
    for p in pages:
        s = p["student"]
        seen[(s.get("grade"), s.get("class"), s.get("number"))].append(p["page"]["pdf_page"])
    for k, v in seen.items():
        if len(v) > 1:
            problems.append(f"같은 학년·반·번호가 여러 쪽에 있음: {v}쪽")
    return {"pages": pages, "problems": problems}


def summary(result, show_names=True) -> str:
    pages = result["pages"]
    ex = pages[0]["exam"] if pages else {}
    bad = [p for p in pages if p["problems"]]
    lines = [f"시험: {ex.get('year')}학년도 {ex.get('month')}월 고{ex.get('grade')} 전국연합학력평가",
             f"읽은 학생: {len(pages)}명 · 확인 필요: {len(bad)}명 · 파일 전체 문제: {len(result['problems'])}건"]
    for p in bad:
        who = f"{p['student'].get('class')}반 {p['student'].get('number')}번 {p['student'].get('name')}" if show_names \
            else f"{p['page']['pdf_page']}쪽"
        lines.append(f"  - {who}: {len(p['problems'])}건")
        for msg in p["problems"][:5]:
            if not show_names:
                msg = re.sub(r"답안 .*?인데", "답안·정답과", msg)
                msg = re.sub(r"\d+(\.\d+)?", "#", msg) if "원점수" in msg or "합" in msg else msg
            lines.append(f"      · {msg}")
    for msg in result["problems"]:
        lines.append(f"  - 파일 전체: {msg}")
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    res = read_pdf(sys.argv[1])
    print(summary(res, show_names="--check" not in sys.argv))
