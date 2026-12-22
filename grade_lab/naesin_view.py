"""저장된 내신 일람표로 학생의 학기별 성적을 만든다. AI는 쓰지 않는다.

학생부(나이스) PDF의 교과학습발달상황을 넣은 학기는 그 값(원점수·과목평균·성취도·석차등급·수강자수)을 그대로 쓴다.
일람표 '학기말'에는 과목별 환산 합계(소수 둘째 자리)만 있다. 그래서 이 프로그램이
  원점수(합계를 정수로 반올림) · 성취도(A~E) · 석차등급(5등급, 그 학년 수강자 안에서)
을 naesin.py의 규칙(교육청 지침 기준, 확인 상태는 rules에 기록)으로 계산한다.
나이스 성적표 값과 다르면 나이스가 맞다. 화면에 '이 프로그램이 계산한 값'이라고 밝힌다.

체육·예술 과목은 석차등급을 내지 않고 성취도를 3단계(A 80 이상, B 60 이상, C)로 매긴다(가정, 학교 규정 확인 필요).
"""
from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict

import naesin
import subjects
from naesin import D, round_half_up

PE_ARTS = ("체육", "운동", "스포츠", "음악", "미술", "연극", "예술")
AREA_ORDER = [*subjects.ORDER]
CUM9 = [4, 11, 23, 40, 60, 77, 89, 96, 100]      # 9등급제 누적 비율(2024년까지 입학)
LAST9 = 2024                                      # 이 해까지 고1이 된 학년은 9등급제, 다음 해부터 5등급제


def scale_of(year, grade) -> int:
    """그 학년도·학년 성적의 등급제. 입학 연도로 정한다(좋은 성적만 있으면 숫자로는 알 수 없다)."""
    return 9 if year - (grade - 1) <= LAST9 else 5


def is_pe_arts(subject: str) -> bool:
    return any(k in subject for k in PE_ARTS)


def area_of(subject: str, kyogwa: str | None = None) -> str | None:
    return subjects.area_of(subject, kyogwa)


class NaesinCache:
    def __init__(self, con, rules=None):
        self.con, self.rules, self._rank = con, rules or naesin.DEFAULT_RULES, {}
        self._stat = {}

    def ranks(self, nid, subject):
        """그 시험·과목 수강자 전체의 석차등급. 학기말은 환산 점수 합계(소수 둘째 자리)로 석차를 매긴다. 일람표에 있던 점수 전체(naesin_dist)로 줄 세운다.
        명부에 없어 저장하지 못한 학생도 석차에는 들어가야 등급이 맞다."""
        k = (nid, subject)
        if k not in self._rank:
            places = naesin.basis_places(self.rules)
            tot = {u: round_half_up(D(sc), places) for u, sc in self.con.execute(
                "SELECT uid, score FROM naesin_scores WHERE nexam_id=? AND subject=?", (nid, subject))}
            row = self.con.execute("SELECT scores FROM naesin_dist WHERE nexam_id=? AND subject=?", (nid, subject)).fetchone()
            if row:
                rest = Counter(round_half_up(D(x), places) for x in json.loads(row[0]))
                rest.subtract(tot.values())
                if min(rest.values(), default=0) >= 0:      # 저장된 점수가 모두 그 안에 있을 때만
                    tot.update({("명부 밖", i): v for i, v in enumerate(rest.elements())})
            y, g = self.con.execute("SELECT school_year, grade FROM naesin_exams WHERE nexam_id=?", (nid,)).fetchone()
            rules = self.rules
            if scale_of(y, g) == 9:
                rules = {**rules, "grade_ratio": {**rules["grade_ratio"], "cumulative": CUM9}}
            self._rank[k] = (naesin.rank_grades(tot, rules), len(tot))
            self._stat[k] = (statistics.fmean(map(float, tot.values())), statistics.pstdev(map(float, tot.values()))) if tot else (None, 0)
        return self._rank[k]

    def where(self, nid, subject, uid, score) -> dict:
        """그 시험·과목에서의 위치: 과목평균과 Z점수((내 점수 − 평균) ÷ 표준편차). 수강자 전체 점수로 직접 계산한다."""
        rk, n = self.ranks(nid, subject)
        mean, sd = self._stat[(nid, subject)]
        return {"grade": rk[uid]["grade"], "rank": rk[uid]["rank"], "ties": rk[uid]["ties"], "n": n, "mean": mean,
                "z": (float(score) - mean) / sd if sd else None}


def student_naesin(con, uid, cache: NaesinCache | None = None, rounds=True) -> list[dict]:
    """학기별: 과목마다 지필 회차 점수, 학기 합계, 원점수, 성취도, 석차등급, 수강자수.
    rounds=False: 학기말만(학년 전체를 줄 세울 때 빠르게)."""
    cache = cache or NaesinCache(con)
    rules = cache.rules
    rows = con.execute(
        "SELECT e.nexam_id, e.school_year, e.semester, e.grade, e.kind, e.round, s.subject, s.credits, s.score "
        "FROM naesin_scores s JOIN naesin_exams e USING (nexam_id) WHERE s.uid=? " + ("" if rounds else "AND e.kind='학기말' ") +
        "ORDER BY e.school_year, e.semester", (uid,)).fetchall()
    sems = {}
    expect = {(n, s): g for n, s, g in con.execute("SELECT nexam_id, subject, grade FROM naesin_expect WHERE uid=?", (uid,))}
    for nid, y, sem, g, kind, rnd, name, cr, score in rows:
        subj = subjects.canon(name)
        S = sems.setdefault((y, sem), {"year": y, "semester": sem, "grade": g, "label": f"고{g} {sem}학기",
                                       "subjects": {}, "has_final": False, "scale": scale_of(y, g)})
        r = S["subjects"].setdefault(subj, {"subject": subj, "credits": cr, "area": area_of(subj), "rounds": {},
                                            "pe_arts": is_pe_arts(subj)})
        if kind == "지필":
            r["rounds"][rnd] = score
            if not r["pe_arts"] and not subjects.no_rank(subj):
                r.setdefault("round_pos", {})[rnd] = cache.where(nid, name, uid, score)
        else:
            S["has_final"] = True
            total = round_half_up(D(score), int(rules["total_rounding"]["places"]))
            r["sum"], r["total"] = score, total
            if r["pe_arts"]:
                r["achievement"] = "A" if total >= 80 else ("B" if total >= 60 else "C")
            elif subjects.no_rank(subj):
                n = subjects.norm(subj)
                r["liberal"] = n in subjects.LIBERAL
                r["achievement"] = (None if r["liberal"] else ("A" if total >= 80 else ("B" if total >= 60 else "C"))
                                    if n.startswith("과학탐구실험") else naesin.achievement(total, {"A": 90, "B": 80, "C": 70, "D": 60}))
            else:
                r["achievement"] = naesin.achievement(total, {"A": 90, "B": 80, "C": 70, "D": 60})
                p = cache.where(nid, name, uid, score)
                r["grade"], r["rank"], r["ties"], r["takers"], r["avg"], r["z"] = p["grade"], p["rank"], p["ties"], p["n"], p["mean"], p["z"]
                if (nid, name) in expect:      # 소수 점수를 모르는 자료(리로스쿨): 석차를 다시 매길 수 없어 그 자료의 예상등급을 쓴다
                    r.update({"grade": expect[(nid, name)], "rank": None, "ties": None, "expected": True})
                    S["expected"] = True
    # 학생부(나이스) 성적이 있는 학기는 그 값을 쓴다. 일람표로 계산한 값보다 학생부가 맞다.
    for (y, sem, g, subj, kind, area, cr, raw, avg, std, ach, rk, n) in con.execute(
            "SELECT school_year, semester, grade, subject, kind, area, credits, raw, avg, std, achievement, rank_grade, takers "
            "FROM naesin_official WHERE uid=? ORDER BY school_year, semester", (uid,)):
        subj = subjects.canon(subj)
        S = sems.setdefault((y, sem), {"year": y, "semester": sem, "grade": g, "label": f"고{g} {sem}학기",
                                       "subjects": {}, "has_final": False, "scale": scale_of(y, g)})
        if not S.get("official"):
            S["official"] = True
            # 학기말을 일람표로 계산한 과목은 지우고(지필 회차 점수만 남긴다) 학생부 값으로 채운다
            for r in S["subjects"].values():
                for k in ("sum", "total", "achievement", "grade", "rank", "ties", "takers", "avg", "z", "expected"):
                    r.pop(k, None)
        S["has_final"] = True
        r = S["subjects"].setdefault(subj, {"subject": subj, "rounds": {}})
        r.update({"credits": cr, "area": area_of(subj, area), "kyogwa": area, "pe_arts": kind == "체육예술" or is_pe_arts(subj),
                  "liberal": kind == "교양", "official": True, "sum": None, "total": raw, "avg": avg, "std": std,
                  "achievement": ach, "grade": rk, "takers": n})
    out = []
    for key in sorted(sems):
        S = sems[key]
        S["subjects"] = sorted(S["subjects"].values(), key=lambda r: (AREA_ORDER.index(r["area"])
                                                                      if r["area"] else 9, r["subject"]))
        graded = [r for r in S["subjects"] if r.get("grade")]
        cr = sum(r["credits"] or 0 for r in graded)
        S["weighted_grade"] = sum(r["grade"] * (r["credits"] or 0) for r in graded) / cr if cr else None
        out.append(S)
    return out


def side_by_side(naesin_sems: list[dict], mock_exams: list[dict]) -> dict:
    """영역별로 학기마다 내신 석차등급과 같은 학기 모의고사 등급을 나란히(섞지 않고) 놓는다.
    모의고사는 3~7월 시험을 1학기, 8~2월 시험을 2학기로 본다."""
    periods = sorted({(s["year"], s["semester"]) for s in naesin_sems} |
                     {(e["year"], 1 if 3 <= e["month"] <= 7 else 2) for e in mock_exams})
    table = defaultdict(dict)
    for s in naesin_sems:
        for r in s["subjects"]:
            if r["area"] and r.get("grade"):
                table[r["area"]].setdefault((s["year"], s["semester"]), {"naesin": [], "mock": []})["naesin"].append(
                    (r["subject"], r["grade"], r.get("achievement")))
    for e in mock_exams:
        p = (e["year"], 1 if 3 <= e["month"] <= 7 else 2)
        for area, a in e["areas"].items():
            if a.get("grade") is not None:
                table[area].setdefault(p, {"naesin": [], "mock": []})["mock"].append((e["month"], a["grade"]))
    return {"periods": periods, "table": dict(table)}
