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
CUTS_FILE = HERE / "admissions" / "cuts.json"

KU = "고려대 2028 입학전형시행계획(2026.04)"
PNU = "부산대 2028 대학입학전형 기본계획(2026.04)"
SNU = "서울대 2028 대학입학전형 시행계획"
YS = "연세대(서울) 2028 입학전형 시행계획"
SKKU = "성균관대 2028 입학전형 시행계획"
HY = "한양대 2028 대학입학전형 시행계획"
KNU = "경북대 2028 대학입학전형 시행계획"
JNU = "전남대 2028 대학입학전형 시행계획"

STD = ("국어", "수학", "영어", "탐구")          # 탐구 = 사회·과학 중 상위 1과목(또는 평균)
SEP = ("국어", "수학", "영어", "사회", "과학")   # 사회·과학을 따로 센다
SEP_NO_ENG = ("국어", "수학", "사회", "과학")


def R(n, k, must=(), any_of=(), tam="best1", pool=STD, each=None, caps=None, note=""):
    """pool 영역 중 n개 등급 합 k 이내(each가 있으면 n개 영역 각 each등급 이내).
    must: 꼭 포함, any_of: 이 중 하나 이상 포함, caps: {'영어': 3, '한국사': 4} 따로 지켜야 할 등급."""
    return {"n": n, "k": k, "must": list(must), "any_of": list(any_of), "tam": tam, "pool": list(pool),
            "each": each, "caps": dict(caps or {}), "note": note}


def G(univ, track, name, rules, src, cut_from=None, note=""):
    """rules: [(적용 모집단위, 규칙 또는 None)]"""
    return {"univ": univ, "track": track, "name": name, "rules": rules, "src": src, "cut_from": cut_from, "note": note}


KH4 = {"한국사": 4}
UNIVS = ["서울대", "연세대", "고려대", "성균관대", "한양대", "부산대", "경북대", "전남대"]
# 원문으로 확인한 수능 최저(일반 모집단위 위주, 의약 계열은 일부만)
RULES = [
    G("서울대", "학생부종합", "지역균형전형", [("전 모집단위", None)], f"{SNU} 6쪽", "지역균형"),
    G("서울대", "학생부종합", "일반전형", [("전 모집단위", None)], f"{SNU} 7쪽", "일반전형"),
    G("연세대", "학생부교과", "추천형", [
        ("인문", R(2, 4, any_of=("국어", "수학"), pool=SEP_NO_ENG, caps={"영어": 3, "한국사": 4})),
        ("자연(일반)", R(2, 5, must=("수학",), pool=SEP_NO_ENG, caps={"영어": 3, "한국사": 4}))], f"{YS} 12쪽"),
    G("연세대", "학생부종합", "종합인재형", [
        ("인문", R(2, 4, any_of=("국어", "수학"), pool=SEP_NO_ENG, caps={"영어": 3, "한국사": 4})),
        ("자연(일반)", R(2, 5, must=("수학",), pool=SEP_NO_ENG, caps={"영어": 3, "한국사": 4}))], f"{YS} 13쪽", "활동우수형",
      "2027 활동우수형·국제형(국내고)을 합친 전형. 언더우드학부는 최저 없음. 합격선은 2027 활동우수형 자료"),
    G("연세대", "학생부종합", "탐구인재형", [("전 모집단위", None)], f"{YS} 14쪽"),
    G("고려대", "학생부교과", "학교추천전형", [("인문·자연(의학과 제외)", None)], f"{KU} 11쪽"),
    G("고려대", "학생부종합", "학업우수전형", [("인문·자연(의학과 제외)", R(4, 9, caps=KH4))], f"{KU} 12쪽", "학업우수"),
    G("고려대", "학생부종합", "계열적합전형", [("전 모집단위", None)], f"{KU} 13쪽", "계열적합"),
    G("고려대", "논술", "논술전형", [("인문·자연", R(4, 8, caps=KH4))], f"{KU} 19쪽"),
    G("성균관대", "학생부교과", "추천인재", [
        ("인문·사회·경영·사범·자연과학·공학 등", R(3, 7, pool=SEP)),
        ("자유전공·글로벌·전자전기·컴퓨터·반도체 등", R(3, 6, pool=SEP))], f"{SKKU} 14쪽"),
    G("성균관대", "학생부종합", "융합인재", [("전 모집단위", R(3, 6, pool=SEP))], f"{SKKU} 14쪽", "융합인재"),
    G("성균관대", "학생부종합", "탐구인재·성균인재·과학인재", [("전 모집단위", None)], f"{SKKU} 12쪽", "성균인재",
      "합격선은 성균인재 자료"),
    G("한양대", "학생부교과", "추천형", [
        ("자연·상경", R(3, 3, must=("수학",), each=3)), ("인문", R(3, 3, each=3))], f"{HY} 10쪽"),
    G("한양대", "학생부종합", "학업형", [
        ("자연·상경", R(3, 7, must=("수학",), pool=SEP)), ("인문", R(3, 7, pool=SEP))], f"{HY} 6쪽", "서류형",
      "2027 서류형·추천형을 합친 전형. 합격선은 2027 서류형 자료(등록평균만 있음)"),
    G("한양대", "학생부종합", "면접형", [("전 모집단위", None)], f"{HY} 9쪽", "면접형"),
    G("부산대", "학생부교과", "교과우수전형", [
        ("경영학과", R(3, 7)), ("인문·사회·사범·경제통상 등", R(2, 5)),
        ("자연과학·공과·간호 등", R(2, 5, must=("수학",))), ("의예과", R(3, 4, must=("수학",), tam="avg2")),
        ("치의예·한의", R(3, 4, must=("수학",)))],
      f"{PNU} 9쪽"),
    G("부산대", "학생부종합", "서류전형(신설)", [("인문·사회", R(2, 6)), ("자연(약학부 제외)", R(2, 6, must=("수학",)))], f"{PNU} 15쪽"),
    G("부산대", "학생부종합", "면접전형", [("치의예과 제외 전체", None)], f"{PNU} 16쪽", "학생부종합"),
    G("부산대", "학생부종합", "면접지역전형", [("간호·약학·의예·치의예·한의 제외", None)], f"{PNU} 17쪽", "지역인재",
      "부산·울산·경남 고교 이수자만 지원"),
    G("경북대", "학생부교과", "교과우수자·지역인재", [
        ("IT대학", R(2, 5, must=("수학",))), ("경상·사범·간호·행정·자율전공", R(2, 5)),
        ("공과·첨단기술융합·공학첨단자율", R(2, 6, must=("수학",))), ("인문·사회과학·자연과학·농생·생활과학", R(2, 6))],
      f"{KNU} 49쪽", note="지역인재는 대구·경북 고교 이수자. 생태환경·과학기술대학은 최저 없음"),
    G("경북대", "학생부종합", "일반학생", [
        ("IT대학", R(2, 6, must=("수학",))), ("경상·사범·간호·행정·자율전공", R(2, 6)),
        ("공과·첨단기술융합·공학첨단자율", R(2, 7, must=("수학",))), ("인문·사회과학·자연과학·농생·생활과학", R(2, 7))],
      f"{KNU} 49쪽", "일반학생", "교과 기준에서 등급 합 1등급 완화"),
    G("전남대", "학생부교과", "일반", [
        ("공과·농생·사범·사회과학·생활과학·인문·자연과학·AI융합·자율전공", R(2, 7)),
        ("간호·경영", R(3, 9))], f"{JNU} 20쪽"),
    G("전남대", "학생부교과", "지역인재", [
        ("공과·농생·사범·사회과학·생활과학·인문·자연과학·AI융합·자율전공", R(2, 8)),
        ("간호·경영", R(3, 10))], f"{JNU} 20쪽", note="호남 고교 이수자"),
    G("전남대", "학생부종합", "고교생활우수자Ⅰ", [("의약 계열 제외", None)], f"{JNU} 20쪽"),
]
# 이름이 바뀐 전형: 부산대 학생부종합 → 면접전형, 지역인재(종합) → 면접지역전형 / 연세대 활동우수형 → 종합인재형 /
# 한양대 서류형·추천형(종합) → 학업형


# ---------- 수능 최저 ----------

def _pool(areas, rule):
    out = {}
    for a in rule["pool"]:
        if a == "탐구":
            g = [areas[x] for x in ("사회", "과학") if areas.get(x)]
            if rule["tam"] == "best1" and g:
                out[a] = min(g)
            elif rule["tam"] == "avg2" and len(g) == 2:     # 2과목 평균은 두 과목이 다 있어야 한다
                out[a] = sum(g) / 2
        elif areas.get(a):
            out[a] = areas[a]
    return out


def check_min(rule, areas: dict):
    """areas: {'국어': 등급, ..., '사회', '과학', '한국사'}. (충족 여부, 설명)"""
    if rule is None:
        return True, "최저 없음"
    for a, cap in rule["caps"].items():
        if not areas.get(a) or areas[a] > cap:
            return False, f"{a} {areas.get(a) or '없음'}등급(기준 {cap}등급 이내)"
    pool = _pool(areas, rule)
    if any(m not in pool for m in rule["must"]):
        return False, "필수 영역 성적 없음"
    picked = [(m, pool[m]) for m in rule["must"]]
    rest = sorted(((a, g) for a, g in pool.items() if a not in rule["must"]), key=lambda x: x[1])
    if rule["any_of"] and not any(a in rule["any_of"] for a, _ in picked):
        best = min(((a, g) for a, g in rest if a in rule["any_of"]), key=lambda x: x[1], default=None)
        if best is None:
            return False, "필수 영역 성적 없음"
        picked.append(best)
        rest = [x for x in rest if x[0] != best[0]]
    picked += rest[:rule["n"] - len(picked)]
    if len(picked) < rule["n"]:
        return False, "영역 수 부족"
    names = "+".join(a for a, _ in picked)
    if rule["each"]:
        ok = all(g <= rule["each"] for _, g in picked)
        return ok, f"{names}: " + ", ".join(f"{g:g}" for _, g in picked)
    s = sum(g for _, g in picked)
    return s <= rule["k"] + 1e-9, f"{names} = {s:g}"


def rule_text(rule):
    if rule is None:
        return "수능 최저 없음"
    pool = "국·수·영·사·과" if rule["pool"] == list(SEP) else ("국·수·사·과" if rule["pool"] == list(SEP_NO_ENG) else "국·수·영·탐")
    head = ("수학 포함 " if rule["must"] else "") + ("국·수 중 1개 포함 " if rule["any_of"] else "")
    t = (f"{pool} 중 {head}{rule['n']}개 각 {rule['each']}등급 이내" if rule["each"]
         else f"{pool} 중 {head}{rule['n']}개 합 {rule['k']} 이내")
    if rule["tam"] == "avg2" and "탐구" in rule["pool"]:
        t += "(탐구 2과목 평균)"
    caps = " · ".join(f"{a} {c}등급 이내" for a, c in rule["caps"].items())
    return t + (f" · {caps}" if caps else "") + (f" · {rule['note']}" if rule["note"] else "")


def min_history(rule, mocks):
    """최근 모의(최대 6회)마다 충족 여부."""
    out = []
    for m in mocks[-6:]:
        A = {a: (m["areas"].get(a) or {}).get("grade") for a in ("국어", "수학", "영어", "사회", "과학", "한국사")}
        if not any(A.values()):
            continue
        ok, how = check_min(rule, A)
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


import re as _re
# 실기·실적이 들어가는 모집단위: 내신만으로 견줄 수 없어 참고 범위를 매기지 않는다
PRACTICAL = _re.compile(r"음악|피아노|관현악|성악|작곡|국악|기악|미술|조소|회화|공예|디자인|체육|스포츠|무용|연극|영화|연기|실기")


def plain_9(eq):
    """9등급 환산값을 쉬운 말로: 3.2 → '3등급 초반'."""
    g = int(eq)
    f = eq - g
    return f"{g}등급 " + ("초반" if f < 0.34 else ("중반" if f < 0.67 else "후반"))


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
        lines = []
        for label, rule in r["rules"]:
            hist = min_history(rule, o["mocks"]) if rule else []
            lines.append({"label": label, "rule": rule, "text": rule_text(rule), "hist": hist,
                          "met": sum(h["ok"] for h in hist), "n": len(hist)})
        g = {"r": r, "lines": lines, "units": []}
        if r["cut_from"] and eq is not None:
            for row in cuts:
                if row["대학"] == r["univ"] and row["전형_2027"] == r["cut_from"]:
                    c = latest_cut(row)
                    if not c:
                        continue
                    v = "실기" if PRACTICAL.search(row["모집단위"]) else verdict(eq, c["c1"], c["c2"])
                    g["units"].append({"name": row["모집단위"], "계열": row["계열"], "year": c["year"], "c1": c["c1"], "c2": c["c2"],
                                       "rate": c["rate"], "v": v, "k1": row["기준1"], "k2": row["기준2"]})
            g["units"].sort(key=lambda u: (u["c2"] if u["c2"] is not None else u["c1"]))
        groups.append(g)
    return {"eq": eq, "top": pos["top"] if pos else None, "estimated": bool(pos and pos.get("estimated")), "groups": groups}
