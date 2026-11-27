"""학생 한 명의 누적 성적을 모으고, '눈에 띄는 점'을 찾는다. AI는 쓰지 않는다.

'눈에 띄는 점'에는 자료로 확인되는 사실만 적는다. 원인(노력 부족, 시간 부족 등)은 추측하지 않는다.
"""
from __future__ import annotations

import statistics
from collections import defaultdict

AREAS = ["국어", "수학", "영어", "한국사", "사회", "과학"]
ITEM_SUBJ = {"국어": "국어", "수학": "수학", "영어": "영어", "한국사": "한국사", "사회": "사회탐구", "과학": "과학탐구"}
ABS_CUTS = {"영어": [90, 80, 70, 60, 50, 40, 30, 20], "한국사": [40, 35, 30, 25, 20, 15, 10, 5]}
NEAR = 4          # 다음 등급까지 이 점수 이내면 알린다
EASY_WRONG = 3        # 전국 정답률 80% 이상(A) 문항을 이만큼 이상,
EASY_WRONG_SHARE = 0.3  # 그리고 그 시험 A 문항의 이 비율 이상 틀리면 알린다
SUB_GAP = 20      # 세부영역이 전국 평균과 배점의 20% 이상 차이 날 때만(가장 큰 하나씩)
SUB_MIN = 8       # 세부영역 비교는 배점이 이 이상인 영역만(배점이 작으면 한 문항으로 크게 흔들림)


def exams(con) -> list[dict]:
    rows = con.execute("SELECT exam_id, school_year, month, grade, date FROM exams ORDER BY school_year, month").fetchall()
    return [{"exam_id": e, "year": y, "month": m, "grade": g, "date": d, "label": f"고{g} {m}월"} for e, y, m, g, d in rows]


def profile(con, uid) -> dict | None:
    r = con.execute("SELECT uid, name, entry_year FROM students WHERE uid=?", (uid,)).fetchone()
    if not r:
        return None
    enr = con.execute("SELECT school_year, grade, class, number, hakbun FROM enrollments WHERE uid=? ORDER BY school_year",
                      (uid,)).fetchall()
    return {"uid": r[0], "name": r[1], "entry_year": r[2],
            "enrollments": [{"year": y, "grade": g, "class": c, "number": n, "hakbun": h} for y, g, c, n, h in enr]}


def student_exams(con, uid) -> list[dict]:
    """이 학생이 본 시험을 시간 순서로. 시험마다 영역 점수·세부영역·문항 요약."""
    out = []
    for ex in exams(con):
        if not con.execute("SELECT 1 FROM mock_sheets WHERE exam_id=? AND uid=?", (ex["exam_id"], uid)).fetchone():
            continue
        e = dict(ex)
        e["areas"] = {}
        for area, mx, raw, std, pct, grade, sname, crank in con.execute(
                "SELECT area, max, raw, std, percentile, grade, subject_name, class_rank FROM mock_scores WHERE exam_id=? AND uid=?",
                (ex["exam_id"], uid)):
            e["areas"][area] = {"max": mx, "raw": raw, "std": std, "percentile": pct, "grade": grade,
                                "subject_name": sname, "class_rank": crank}
        e["subareas"] = defaultdict(list)
        for area, name, mx, got, nat in con.execute(
                "SELECT area, name, max, got, national FROM mock_subareas WHERE exam_id=? AND uid=? ORDER BY area, seq",
                (ex["exam_id"], uid)):
            e["subareas"][area].append({"name": name, "max": mx, "got": got, "national": nat})
        e["items"] = defaultdict(lambda: {"wrong": [], "blank": 0, "double": 0, "n": 0, "n_A": 0})
        for subj, no, ans, ok, band in con.execute(
                "SELECT subject, item_no, answer, ok, band FROM mock_items WHERE exam_id=? AND uid=? ORDER BY subject, item_no",
                (ex["exam_id"], uid)):
            it = e["items"][subj]
            it["n"] += 1
            if band == "A":
                it["n_A"] += 1
            if ans in ("7", "BBB") or (ans and set(ans) == {"B"}):
                it["blank"] += 1
            if ans == "8" or (ans and "D" in ans):
                it["double"] += 1
            if not ok:
                it["wrong"].append({"no": no, "band": band})
        e["subareas"], e["items"] = dict(e["subareas"]), dict(e["items"])
        out.append(e)
    return out


def peer_medians(con) -> dict:
    """시험·영역별로 저장된 학생 전체의 등급 중앙값(비교용 점선)."""
    acc = defaultdict(list)
    for eid, area, g in con.execute("SELECT exam_id, area, grade FROM mock_scores WHERE grade IS NOT NULL"):
        acc[(eid, area)].append(g)
    return {k: statistics.median(v) for k, v in acc.items()}


# ---------- 눈에 띄는 점 ----------

def _trend(seq):
    """seq: [(label, grade)] (시간 순서, 결시 제외). 마지막 흐름을 문장으로."""
    if len(seq) < 2:
        return None
    gs = [g for _, g in seq]
    d = gs[-1] - gs[-2]
    if d == 0:
        k = 1
        while k < len(gs) and gs[-1 - k] == gs[-1]:
            k += 1
        return ("유지", k, gs[-k:]) if k >= 3 else None
    sign = 1 if d > 0 else -1
    k = 1
    while k < len(gs) - 1 and (gs[-k - 1] - gs[-k - 2]) * sign > 0:
        k += 1
    return ("하락" if sign > 0 else "상승", k, gs[-k - 1:])


def facts(exams_: list[dict]) -> list[dict]:
    """사실만 담은 '눈에 띄는 점' 목록. tone: up(좋아짐) / down(살펴볼 것) / info."""
    out = []
    if not exams_:
        return out
    last = exams_[-1]
    for area in AREAS:
        seq = [(e["label"], e["areas"][area]["grade"]) for e in exams_
               if area in e["areas"] and e["areas"][area]["grade"] is not None]
        t = _trend(seq)
        if t:
            kind, k, gs = t
            path = "→".join(str(g) for g in gs)
            if kind == "유지":
                out.append({"area": area, "tone": "info", "text": f"{area} {k}회 연속 {gs[-1]}등급 유지"})
            elif k >= 2:
                out.append({"area": area, "tone": "up" if kind == "상승" else "down",
                            "text": f"{area} {k}회 연속 {kind} ({path}등급)"})
            else:
                step = abs(gs[-1] - gs[-2])
                tone = "up" if kind == "상승" else ("down" if step >= 2 else "info")   # 한 번 1등급 하락은 참고로
                out.append({"area": area, "tone": tone,
                            "text": f"{area} 지난 시험보다 {step}등급 {kind} ({path}등급)"})
    for area, cuts in ABS_CUTS.items():
        a = last["areas"].get(area)
        if not a or a["raw"] is None or a["grade"] is None:
            continue
        g, raw = a["grade"], a["raw"]
        if g > 1:
            need = cuts[g - 2] - raw
            if 0 < need <= NEAR:
                out.append({"area": area, "tone": "info",
                            "text": f"{area} {raw:g}점: {g - 1}등급({cuts[g - 2]}점)까지 {need:g}점"})
        if g <= len(cuts):
            above = raw - cuts[g - 1]
            if above == 0:
                out.append({"area": area, "tone": "down", "text": f"{area} {raw:g}점: {g}등급 최저점({cuts[g - 1]}점)과 같음"})
            elif 0 < above < 2:
                out.append({"area": area, "tone": "down",
                            "text": f"{area} {raw:g}점: {g}등급 기준({cuts[g - 1]}점)보다 {above:g}점 높음"})
    blanks, doubles = [], []
    for area in AREAS:
        it = last["items"].get(ITEM_SUBJ[area])
        if not it:
            continue
        easy = [w for w in it["wrong"] if w["band"] == "A"]
        n_a = it.get("n_A", 0)
        if len(easy) >= EASY_WRONG and n_a and len(easy) / n_a >= EASY_WRONG_SHARE:
            nos = ", ".join(str(w["no"]) for w in easy[:6]) + (" …" if len(easy) > 6 else "")
            out.append({"area": area, "tone": "down",
                        "text": f"{area} 전국 정답률 80% 이상(A) 문항 {n_a}개 중 {len(easy)}개 틀림 ({nos}번)"})
        if it["blank"]:
            blanks.append(f"{area} {it['blank']}")
        if it["double"]:
            doubles.append(f"{area} {it['double']}")
    if blanks:
        out.append({"area": "", "tone": "info", "text": "답을 표시하지 않은 문항: " + ", ".join(blanks) + "개"})
    if doubles:
        out.append({"area": "", "tone": "info", "text": "두 개 이상 표시한 문항: " + ", ".join(doubles) + "개"})
    cands = []
    for area, rows in last["subareas"].items():
        for r in rows:
            if r["max"] and r["max"] >= SUB_MIN and r["national"] is not None and r["got"] is not None:
                cands.append((area, r, (r["got"] - r["national"]) / r["max"] * 100))
    if cands:
        area, low, gap = min(cands, key=lambda c: c[2])
        if gap <= -SUB_GAP:
            out.append({"area": area, "tone": "down",
                        "text": f"{area} {low['name']} {low['got']:g}/{low['max']:g}점 (전국 평균 {low['national']:g}점보다 낮음)"})
        area, high, gap = max(cands, key=lambda c: c[2])
        if gap >= SUB_GAP:
            out.append({"area": area, "tone": "up",
                        "text": f"{area} {high['name']} {high['got']:g}/{high['max']:g}점 (전국 평균 {high['national']:g}점보다 높음)"})
    order = {"down": 0, "up": 1, "info": 2}
    return sorted(out, key=lambda f: (order[f["tone"]], AREAS.index(f["area"]) if f["area"] in AREAS else 9))


# ---------- 반 화면 ----------

def class_members(con, year, grade, cls) -> list[dict]:
    rows = con.execute("SELECT e.uid, e.number, e.hakbun, e.name FROM enrollments e WHERE school_year=? AND grade=? AND class=? "
                       "ORDER BY number", (year, grade, cls)).fetchall()
    return [{"uid": u, "number": n, "hakbun": h, "name": nm} for u, n, h, nm in rows]


def classes(con) -> list[tuple]:
    return con.execute("SELECT school_year, grade, class, COUNT(*) FROM enrollments GROUP BY 1, 2, 3 "
                       "ORDER BY 1 DESC, 2, 3").fetchall()
