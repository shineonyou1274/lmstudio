"""학생 한눈에: 진학 자료를 다뤄 본 적 없는 선생님도 바로 읽을 수 있게 숫자를 모은다.

- 내신: 학기마다 교과(국어·수학·영어·한국사·사회·과학)별 석차등급(학점 가중 평균), 학기 평균, 학년 평균, 전체 평균.
- 모의: 회차마다 과목 등급·원점수·백분위, 평균 등급(국·수·영·탐구, 탐구는 사회·과학 평균), 국·수·탐 백분위 평균.
- 학년 안의 위치: 같은 학년 학생들의 내신 전체 평균으로 줄 세운 참고 위치(학교 공식 석차 아님).
- 강점·보완점: 이 학생 자신의 평균보다 확실히 좋은/낮은 교과(내신과 모의를 함께 본다).
"""
from __future__ import annotations

import statistics

import grade_conv
import insights
import naesin_view

AREAS = insights.AREAS                       # 국어 수학 영어 한국사 사회 과학
NAESIN_AREA = {"국어": "국어", "수학": "수학", "영어": "영어", "한국사": "한국사", "사회": "사회", "과학": "과학",
               "사회탐구": "사회", "과학탐구": "과학"}
MOCK_AVG_AREAS = ("국어", "수학", "영어")       # + 탐구(사회·과학 평균)
BANDS = [(10, "최상위권"), (34, "상위권"), (66, "중위권"), (90, "중하위권"), (100, "하위권")]   # 5등급 누적 비율


def band_of(top_pct):
    for cut, name in BANDS:
        if top_pct <= cut:
            return name
    return BANDS[-1][1]


def _wavg(pairs):
    pairs = [(g, c) for g, c in pairs if g is not None and c]
    w = sum(c for _, c in pairs)
    return sum(g * c for g, c in pairs) / w if w else None


def naesin_table(sems):
    """[{label, year, grade, semester, has_final, avg, areas:{교과: 등급}, credits}] 학기말이 있는 학기만 등급이 있다."""
    out = []
    for S in sems:
        by = {}
        for r in S["subjects"]:
            a = NAESIN_AREA.get(r["area"]) if r["area"] else None
            if a and r.get("grade"):
                by.setdefault(a, []).append((r["grade"], r["credits"] or 0))
        out.append({"label": S["label"], "year": S["year"], "school_grade": S["grade"], "semester": S["semester"],
                    "has_final": S["has_final"], "avg": S["weighted_grade"], "scale": S.get("scale", 5),
                    "source": ("확정(학생부)" if S.get("official") else "예상" if S.get("expected") else "일람표 계산" if S["has_final"] else "아직 없음"),
                    "areas": {a: _wavg(v) for a, v in by.items()}, "area_credits": {a: sum(c for _, c in v) for a, v in by.items()},
                    "pairs": [(r["grade"], r["credits"] or 0) for r in S["subjects"] if r.get("grade")]})
    return out


def scale_of(table) -> int:
    """9등급제 성적이 하나라도 있으면 9."""
    return max((t.get("scale", 5) for t in table if t["avg"] is not None), default=5)


def naesin_overall(table):
    return _wavg([p for t in table for p in t["pairs"]])


def naesin_by_year(table):
    out = {}
    for t in table:
        out.setdefault(t["school_grade"], []).extend(t["pairs"])
    return {g: _wavg(v) for g, v in out.items()}


def mock_row(e):
    """한 회차: 평균 등급(국·수·영·탐구), 국·수·탐 백분위 평균."""
    A = e["areas"]
    g = [A[a]["grade"] for a in MOCK_AVG_AREAS if A.get(a, {}).get("grade")]
    tam = [A[a]["grade"] for a in ("사회", "과학") if A.get(a, {}).get("grade")]
    if tam:
        g.append(sum(tam) / len(tam))
    p = [A[a]["percentile"] for a in ("국어", "수학") if A.get(a, {}).get("percentile") is not None]
    tp = [A[a]["percentile"] for a in ("사회", "과학") if A.get(a, {}).get("percentile") is not None]
    if tp:
        p.append(sum(tp) / len(tp))
    return {"label": e["label"], "exam_id": e["exam_id"], "school_grade": e["grade"], "month": e["month"],
            # 평균은 국·수·영·탐구 넷이 다 있을 때만(한 과목 결시면 세 과목 평균이 되어 좋아 보이는 일을 막는다)
            "avg": sum(g) / 4 if len(g) == 4 else None, "pct": sum(p) / len(p) if len(p) == 3 else None,
            "areas": {a: A.get(a) for a in AREAS}}


def position(con, uid, cache=None):
    """같은 학년(가장 최근 명부) 학생들 안에서 내신 전체 평균의 위치."""
    cur = con.execute("SELECT school_year, grade FROM enrollments WHERE uid=? ORDER BY school_year DESC LIMIT 1", (uid,)).fetchone()
    if not cur:
        return None
    cache = cache or naesin_view.NaesinCache(con)
    vals = {}
    for (u,) in con.execute("SELECT uid FROM enrollments WHERE school_year=? AND grade=?", cur):
        v = naesin_overall(naesin_table(naesin_view.student_naesin(con, u, cache, rounds=False)))
        if v is not None:
            vals[u] = v
    if uid not in vals:
        return None
    me = vals[uid]
    better = sum(1 for v in vals.values() if v < me - 1e-9)
    ties = sum(1 for v in vals.values() if abs(v - me) <= 1e-9)
    rank = better + 1
    top = 100 * (better + (ties + 1) / 2) / len(vals)
    return {"rank": rank, "n": len(vals), "top": top, "band": band_of(top), "values": sorted(vals.values()), "me": me}


MIN_COHORT = 30                              # 같은 학년에서 내신이 저장된 학생이 이보다 적으면 줄 세우지 않는다
def grade_position(table):
    """학년 학생이 다 저장되지 않았을 때: 내신 학점가중 평균(5등급)을 부산교육청 실측 대응표에 대어 본 추정 위치."""
    avg = naesin_overall(table)
    if avg is None:
        return None
    top = (grade_conv.top_from_avg9 if scale_of(table) == 9 else grade_conv.top_from_avg5)(avg)
    return {"rank": None, "n": None, "top": top, "band": band_of(top), "estimated": True, "avg5": avg}


def mock_position(con, uid, exam_id):
    """같은 회차를 본 저장된 학생들 안에서 평균 등급의 위치."""
    rows = con.execute("SELECT uid, area, grade FROM mock_scores WHERE exam_id=? AND grade IS NOT NULL", (exam_id,)).fetchall()
    per = {}
    for u, a, g in rows:
        per.setdefault(u, {})[a] = g
    avgs = {}
    for u, d in per.items():
        g = [d[a] for a in MOCK_AVG_AREAS if a in d]
        t = [d[a] for a in ("사회", "과학") if a in d]
        if t:
            g.append(sum(t) / len(t))
        if len(g) == 4:
            avgs[u] = sum(g) / 4
    if uid not in avgs:
        return None
    me = avgs[uid]
    better = sum(1 for v in avgs.values() if v < me - 1e-9)
    ties = sum(1 for v in avgs.values() if abs(v - me) <= 1e-9)
    top = 100 * (better + (ties + 1) / 2) / len(avgs)
    return {"rank": better + 1, "n": len(avgs), "top": top}


def strengths(table, mocks):
    """교과마다 내신 평균·모의 평균(최근 4회). 자기 평균보다 0.5등급(내신)·1등급(모의) 이상 좋으면 강점, 나쁘면 보완."""
    rows = []
    recent = [m for m in mocks if m["avg"] is not None][-4:]
    n_all = naesin_overall(table)
    m_all = statistics.mean(m["avg"] for m in recent) if recent else None
    for a in AREAS:
        ng = _wavg([(t["areas"][a], 1) for t in table if t["areas"].get(a) is not None])
        mg = [m["areas"][a]["grade"] for m in recent if m["areas"].get(a) and m["areas"][a].get("grade")]
        mg = sum(mg) / len(mg) if mg else None
        score = 0
        if ng is not None and n_all is not None:
            score += (n_all - ng) / (0.9 if scale_of(table) == 9 else 0.5)
        if mg is not None and m_all is not None and a != "한국사":
            score += (m_all - mg) / 1.0
        rows.append({"area": a, "naesin": ng, "mock": mg, "score": score})
    good = [r for r in sorted(rows, key=lambda r: -r["score"]) if r["score"] >= 1][:2]
    weak = [r for r in sorted(rows, key=lambda r: r["score"]) if r["score"] <= -1][:2]
    return rows, good, weak


def trend_words(vals, lower_is_better=True, step=0.3):
    v = [x for x in vals if x is not None]
    if len(v) < 2:
        return None
    d = v[0] - v[-1] if lower_is_better else v[-1] - v[0]
    if d >= step:
        return "오르는 중"
    if d <= -step:
        return "내려가는 중"
    return "꾸준함"


def naesin_words(vals, step=0.3):
    """내신 흐름. 지난 학기와 견준 변화가 크면 그것을 먼저 말한다(전체로는 비슷해도 지난 학기에 내려갔으면 '꾸준함'이 아니다)."""
    v = [x for x in vals if x is not None]
    if len(v) < 2:
        return None
    d = v[-2] - v[-1]
    if len(v) > 2 and abs(d) >= step:
        return "지난 학기보다 오름" if d > 0 else "지난 학기보다 내려감"
    return trend_words(v, step=step)


def _pos(con, uid, table, cache):
    p = position(con, uid, cache)
    if p and p["n"] >= MIN_COHORT:
        return p
    return grade_position(table)


def build(con, uid, exams_=None, cache=None):
    sems = naesin_view.student_naesin(con, uid, cache)
    table = naesin_table(sems)
    exams_ = exams_ if exams_ is not None else insights.student_exams(con, uid)
    mocks = [mock_row(e) for e in exams_]
    rows, good, weak = strengths(table, mocks)
    last_mock = next((m for m in reversed(mocks) if m["avg"] is not None), None)
    finals = [t for t in table if t["avg"] is not None]
    return {
        "table": table, "scale": scale_of(table), "overall": naesin_overall(table), "by_year": naesin_by_year(table),
        "last_sem": finals[-1] if finals else None, "prev_sem": finals[-2] if len(finals) > 1 else None,
        "mocks": mocks, "last_mock": last_mock,
        "first_mock": next((m for m in mocks if m["avg"] is not None), None),
        "pos": _pos(con, uid, table, cache), "mock_pos": mock_position(con, uid, last_mock["exam_id"]) if last_mock else None,
        "rows": rows, "good": good, "weak": weak,
        "naesin_trend": naesin_words([t["avg"] for t in finals]),
        # 모의는 회차마다 흔들림이 커서 0.5등급 넘게 움직여야 '오르는 중/내려가는 중'으로 본다
        "mock_trend": trend_words([m["avg"] for m in mocks][-4:], step=0.5) if len(mocks) >= 2 else None,
        # 흐름을 말할 때 견주는 회차(최근 4회의 첫 회차). 맨 위 숫자의 ▲▼도 같은 회차와 견주어 말과 숫자가 어긋나지 않게 한다
        "ref_mock": next((m for m in mocks[-4:] if m["avg"] is not None), None),
    }
