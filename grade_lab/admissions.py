"""진학 참고: 수능 최저 충족(정확한 계산)과 지난 합격선과 견준 참고 범위(추정).

1) 수능 최저: 대학 2028학년도 입학전형시행계획 원문으로 확인한 기준만 넣는다(아래 RULES, 쪽수 표기).
   모의고사 등급(9등급, 수능과 같은 잣대)으로 회차마다 충족 여부를 계산한다.
   2028 수능 탐구는 통합사회·통합과학 두 과목. '상위 1과목'은 둘 중 좋은 등급, '2과목 평균'은 두 등급의 평균.
2) 합격선 참고 범위(추정): 지난 합격자 내신(9등급, 2024~2026)과 견주려고, 이 학생의 학년 안 위치(상위 %)를
   9등급 누적 비율(4·11·23·40·60·77·89·96·100%)로 바꾼 '9등급 환산값'을 쓴다.
   5등급 내신 첫해라 실제 대학의 환산 방식과 다르다. 종합전형은 서류 평가가 중심이라 내신만으로 정해지지 않는다.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
CUTS_FILE = HERE / "admissions" / "cuts_ku_pnu.json"

KU = "고려대 2028학년도 입학전형시행계획(2026.04)"
PNU = "부산대 2028학년도 대학입학전형 기본계획(2026.04)"


def R(n, k, must=(), tam="best1", note=""):
    """국어·수학·영어·탐구 중 n개 영역 등급 합 k 이내. must: 꼭 포함할 영역."""
    return {"n": n, "k": k, "must": list(must), "tam": tam, "note": note}


# 원문으로 확인한 수능 최저(일반 모집단위 위주). units: 이 기준이 적용되는 모집단위 설명, match: 전형결과의 모집단위 고르기
RULES = [
    {"univ": "고려대", "track": "학생부교과", "name": "학교추천전형", "units": "인문·자연(의학과 제외)", "rule": None,
     "src": f"{KU} 11쪽", "cut_from": None},
    {"univ": "고려대", "track": "학생부종합", "name": "학업우수전형", "units": "인문·자연(의학과 제외)",
     "rule": R(4, 9, note="한국사 4등급 이내"), "hist": 4, "src": f"{KU} 12쪽", "cut_from": "학업우수"},
    {"univ": "고려대", "track": "학생부종합", "name": "계열적합전형", "units": "전체", "rule": None,
     "src": f"{KU} 13쪽", "cut_from": "계열적합"},
    {"univ": "고려대", "track": "논술", "name": "논술전형", "units": "인문·자연",
     "rule": R(4, 8, note="한국사 4등급 이내"), "hist": 4, "src": f"{KU} 19쪽", "cut_from": None},
    {"univ": "부산대", "track": "학생부교과", "name": "교과우수전형", "units": "경영학과",
     "rule": R(3, 7), "src": f"{PNU} 9쪽", "cut_from": None},
    {"univ": "부산대", "track": "학생부교과", "name": "교과우수전형", "units": "인문·사회대, 사범대, 경제통상대 등 인문",
     "rule": R(2, 5), "src": f"{PNU} 9쪽", "cut_from": None},
    {"univ": "부산대", "track": "학생부교과", "name": "교과우수전형", "units": "자연과학대·공과대·간호대 등 자연",
     "rule": R(2, 5, must=("수학",)), "src": f"{PNU} 9쪽", "cut_from": None},
    {"univ": "부산대", "track": "학생부교과", "name": "교과우수전형", "units": "의예·치의예·한의학전문대학원",
     "rule": R(3, 4, must=("수학",), note="의예과는 탐구 2과목 평균"), "src": f"{PNU} 9쪽", "cut_from": None},
    {"univ": "부산대", "track": "학생부종합", "name": "서류전형(신설)", "units": "인문·사회",
     "rule": R(2, 6), "src": f"{PNU} 15쪽", "cut_from": None},
    {"univ": "부산대", "track": "학생부종합", "name": "서류전형(신설)", "units": "자연(약학부 제외)",
     "rule": R(2, 6, must=("수학",)), "src": f"{PNU} 15쪽", "cut_from": None},
    {"univ": "부산대", "track": "학생부종합", "name": "면접전형", "units": "치의예과 제외 전체", "rule": None,
     "src": f"{PNU} 16쪽", "cut_from": "학생부종합"},
    {"univ": "부산대", "track": "학생부종합", "name": "면접지역전형", "units": "간호·약학·의예·치의예·한의 제외", "rule": None,
     "src": f"{PNU} 17쪽", "cut_from": "지역인재", "note": "부산·울산·경남 고교 이수자만 지원"},
]
# 2027 → 2028 전형 이름(부산대 기본계획 2쪽 '전형명칭 변경'): 학생부종합 → 면접전형, 지역인재(종합) → 면접지역전형


# ---------- 수능 최저 ----------

def _tam(areas, how):
    g = [areas[a] for a in ("사회", "과학") if areas.get(a)]
    if not g:
        return None
    return min(g) if how == "best1" else (sum(g) / len(g) if len(g) == 2 else None)


def check_min(rule, areas: dict, hist=None, history_grade=None):
    """areas: {'국어': 등급, ...}. (충족 여부, 쓴 영역과 합)"""
    if rule is None:
        return True, "최저 없음"
    pool = {a: areas.get(a) for a in ("국어", "수학", "영어")}
    pool["탐구"] = _tam(areas, rule["tam"])
    if any(pool.get(m) is None for m in rule["must"]):
        return False, "필수 영역 성적 없음"
    picked = [(m, pool[m]) for m in rule["must"]]
    rest = sorted(((a, g) for a, g in pool.items() if a not in rule["must"] and g is not None), key=lambda x: x[1])
    picked += rest[:rule["n"] - len(picked)]
    if len(picked) < rule["n"]:
        return False, "영역 수 부족"
    s = sum(g for _, g in picked)
    ok = s <= rule["k"] + 1e-9
    if hist and (history_grade is None or history_grade > hist):
        ok = False
    return ok, f"{'+'.join(a for a, _ in picked)} = {s:g}"


def rule_text(r):
    if r["rule"] is None:
        return "수능 최저 없음"
    ru = r["rule"]
    t = (f"{'수학 포함 ' if ru['must'] else ''}{ru['n']}개 영역 합 {ru['k']} 이내"
         if ru["n"] < 4 else f"4개 영역 합 {ru['k']} 이내")
    return t + (f" · {ru['note']}" if ru["note"] else "")


def min_history(rule_row, mocks):
    """최근 모의(최대 6회)마다 충족 여부."""
    out = []
    for m in mocks[-6:]:
        A = {a: (m["areas"].get(a) or {}).get("grade") for a in ("국어", "수학", "영어", "사회", "과학", "한국사")}
        if not any(A.values()):
            continue
        ok, how = check_min(rule_row["rule"], A, rule_row.get("hist"), A.get("한국사"))
        out.append({"label": m["label"], "ok": ok, "how": how})
    return out


# ---------- 9등급 환산과 합격선 견주기 ----------

MID = [(2.0, 1), (7.5, 2), (17.0, 3), (31.5, 4), (50.0, 5), (68.5, 6), (83.0, 7), (92.5, 8), (98.0, 9)]   # 등급 구간 가운데(상위 %)


def to_9(top_pct: float) -> float:
    """학년 안 상위 % → 9등급 환산값(구간 가운데끼리 직선으로 잇는다)."""
    if top_pct <= MID[0][0]:
        return 1.0
    for (p0, g0), (p1, g1) in zip(MID, MID[1:]):
        if top_pct <= p1:
            return g0 + (top_pct - p0) / (p1 - p0) * (g1 - g0)
    return 9.0


def verdict(eq, c1, c2):
    """c1: 등록 50%컷(부산대는 등록평균), c2: 등록 70%컷."""
    if c1 is None and c2 is None:
        return None
    c1 = c1 if c1 is not None else c2
    c2 = c2 if c2 is not None else c1
    if eq <= c1 - 0.2:
        return "안정"
    if eq <= c2:
        return "적정"
    if eq <= c2 + 0.5:
        return "소신"
    return "도전"


def load_cuts():
    try:
        return json.loads(CUTS_FILE.read_text(encoding="utf-8"))["rows"]
    except FileNotFoundError:
        return []


def latest_cut(row):
    for c in row["cuts"]:
        if c["c1"] is not None or c["c2"] is not None:
            return c
    return None


def build(o):
    """o: overview.build 결과. 학생 카드 '진학 참고'에 쓸 값."""
    pos = o.get("pos")
    eq = to_9(pos["top"]) if pos else None
    cuts = load_cuts()
    groups = []
    for r in RULES:
        hist = min_history(r, o["mocks"])
        g = {"r": r, "rule_text": rule_text(r), "hist": hist, "met": sum(h["ok"] for h in hist), "n": len(hist), "units": []}
        if r["cut_from"] and eq is not None:
            for row in cuts:
                if row["대학"] == r["univ"] and row["전형_2027"] == r["cut_from"]:
                    c = latest_cut(row)
                    if not c:
                        continue
                    g["units"].append({"name": row["모집단위"], "계열": row["계열"], "year": c["year"], "c1": c["c1"], "c2": c["c2"],
                                       "rate": c["rate"], "v": verdict(eq, c["c1"], c["c2"]), "k1": row["기준1"], "k2": row["기준2"]})
            g["units"].sort(key=lambda u: (u["c2"] if u["c2"] is not None else u["c1"]))
        groups.append(g)
    return {"eq": eq, "top": pos["top"] if pos else None, "groups": groups}
