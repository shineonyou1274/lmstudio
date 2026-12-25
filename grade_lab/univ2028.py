"""2028학년도 수시 학생부교과(학교장추천 등) 교과 점수 계산 — 2022 개정(5등급제) 졸업예정자. AI는 쓰지 않는다.

원문: 각 대학 「2028학년도 대학입학전형 시행계획」(2026.3~4 공표). 쪽은 인쇄 쪽.
부산대는 pnu.py에 따로 있다(탐구전형까지 계산).

세 가지로 나눈다.
  score : 원문에 등급별 점수표와 산출식이 있어 점수를 계산한다(고려대·연세대 A·서강대·성균관대 정량·이화여대·국민대·경북대).
  avg   : 반영 교과·과목은 원문에 있지만 등급별 점수표가 '모집요강에 공지'라 점수를 못 낸다.
          대신 그 대학이 반영하는 과목만 모아 이수학점 가중 평균 등급을 보여 준다(한양대·중앙대·경희대·한국외대·서울시립대).
  info  : 수시가 모두 학생부종합(정성)이라 계산할 교과 점수가 없다(서울대·과기원·POSTECH·교대 대부분) → admissions 쪽 안내만.

공통 규칙(원문이 모두 같다): 졸업예정자는 3학년 1학기까지, 학년별 비율 없음. 석차등급이 9등급이면 계산하지 않는다
(이 전형들은 2028년 졸업예정자만 지원할 수 있다).

판단이 들어간 곳은 결과의 notes에 밝힌다. 과목 구분(공통·일반·진로·융합)은 2022 개정 교육과정 과목명으로 정한다.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

import subjects

AREAS = ("국어", "수학", "영어", "사회", "과학")

# ---------- 과목 구분 (2022 개정 교육과정 보통교과) ----------
kind_of = subjects.kind_of


def area_of(r) -> str | None:
    """국어·수학·영어·사회·과학 중 하나. 학생부 교과 칸이 있으면 그것('사회(역사/도덕포함)' → 사회), 없으면 과목 이름으로."""
    k = (r.get("kyogwa") or "").replace(" ", "")
    if k:
        return next((a for a in AREAS if k.startswith(a)), None)
    a = r.get("area") or subjects.area_of(r["subject"])
    return "사회" if a == "한국사" else (a if a in AREAS else None)


NOTE9 = "9등급 성적이 있어 계산하지 않습니다. 아래 전형은 2028년 졸업예정자(5등급제)만 지원할 수 있습니다."


def rows(sems) -> tuple[list[dict], list[str]]:
    """반영 범위(3학년 1학기까지) 안의 과목. 9등급 성적이 있으면 ([], 알림)."""
    out, notes = [], []
    for S in sems:
        if not S.get("has_final"):
            continue
        if S.get("scale") == 9:
            return [], [NOTE9]
        if S["grade"] == 3 and S["semester"] == 2:
            notes.append("고3 2학기는 졸업예정자 반영범위(3학년 1학기까지) 밖이라 넣지 않았습니다.")
            continue
        for r in S["subjects"]:
            g = r.get("grade")
            if g and g > 5:
                return [], [NOTE9]
            if not r.get("credits") or r.get("liberal"):
                continue
            ach = r.get("achievement") if r.get("achievement") in ("A", "B", "C", "D", "E") else None
            out.append({"label": S["label"], "subject": r["subject"], "credits": r["credits"], "grade": g or None,
                        "ach": ach, "pe": bool(r.get("pe_arts")), "area": area_of(r),
                        "history": "한국사" in r["subject"], "kind": kind_of(r["subject"])})
    return out, notes


# ---------- 계산 도구 ----------

def rnd(x, places: int) -> Decimal:
    """반올림(사사오입)."""
    f = Fraction(x)
    q = Decimal(1).scaleb(-places)
    # 정확히: 분수를 한 자리 더 길게 잘라 반올림하면 경계값이 틀릴 수 있어, 정수 연산으로 반올림한다
    scaled = f * 10 ** places
    n = (scaled.numerator * 2 + scaled.denominator) // (2 * scaled.denominator) if scaled >= 0 else \
        -((-scaled.numerator * 2 + scaled.denominator) // (2 * scaled.denominator))
    return (Decimal(n) * q).quantize(q, rounding=ROUND_HALF_UP)


def wavg(items, val) -> Fraction | None:
    w = sum(s["credits"] for s in items)
    return Fraction(sum(Fraction(val(s)) * s["credits"] for s in items), w) if w else None


def _res(univ, name, status, src, score=None, mx=None, parts=(), notes=(), used=()):
    return {"univ": univ, "name": name, "status": status, "src": src, "score": score, "max": mx,
            "parts": list(parts), "notes": list(notes), "n": len(used), "credits": sum(s["credits"] for s in used)}


def _avg_grade(items):
    a = wavg(items, lambda s: s["grade"])
    return None if a is None else rnd(a, 2)


# ---------- 점수를 계산하는 대학 ----------

KU_CONV = {1: 100, 2: 95, 3: 83, 4: 67, 5: 55}
KU_ACH = {"A": 100, "B": 95, "C": 83, "D": 67, "E": 55}


def korea(R):
    """고려대 학교추천: 전 교과, 석차등급 과목은 등급, 석차등급 없이 성취도(5단계)만 있는 과목은 성취도. 평균 × 0.8."""
    src = "고려대 2028 입학전형 시행계획 10~11쪽"
    use = [s for s in R if not s["pe"] and (s["grade"] or s["ach"])]
    if not use:
        return None
    avg = wavg(use, lambda s: KU_CONV[s["grade"]] if s["grade"] else KU_ACH[s["ach"]])
    only_ach = [s for s in use if not s["grade"]]
    return _res("고려대", "학교추천(교과 80% + 서류 20%)", "score", src, rnd(avg * Fraction(8, 10), 2), 80,
                [("교과 평균(100점)", f"{rnd(avg, 2)}"), ("반영 과목", f"{len(use)}과목 {sum(s['credits'] for s in use)}학점"
                  + (f" (성취도로 넣은 과목 {len(only_ach)}개)" if only_ach else ""))],
                ["체육·예술(A·B·C 3단계)은 원점수·평균이 없어 뺐습니다.", "반올림 규칙은 원문에 없어 소수 둘째 자리까지 보입니다.",
                 "서류 20%(정성)는 계산하지 않습니다."], use)


YS_G = {1: 70, 2: 63, 3: 45, 4: 25, 5: 0}
YS_A = {"A": 30, "B": 27, "C": 20, "D": 10, "E": 0}


def yonsei(R):
    """연세대 추천형 반영과목 A(공통·일반선택·진로선택): 등급점수 70 + 성취도 30, 이수학점 가중 평균(100점)."""
    src = "연세대 2028 입학전형 시행계획 11쪽"
    a = [s for s in R if s["kind"] in ("공통", "일반", "진로") and s["grade"] and s["ach"]]
    if not a:
        return None
    avg = wavg(a, lambda s: YS_G[s["grade"]] + YS_A[s["ach"]])
    b_low = [s for s in R if (s["kind"] == "융합" or s["pe"]) and ((s["pe"] and s["ach"] == "C") or (not s["pe"] and s["ach"] == "E"))]
    unknown = sorted({s["subject"] for s in R if s["kind"] is None and not s["pe"] and s["grade"]})
    notes = ["반영과목 B(융합선택·체육·예술)는 성취도 E(3단계는 C)에 최대 10점까지 감점하는데, 감점식은 모집요강에서 공지합니다."
             + (f" 이 학생은 해당 과목 {len(b_low)}개가 있습니다." if b_low else " 이 학생은 해당 과목이 없습니다."),
             "1단계는 교과 100%(5배수), 2단계는 교과 80 + 서류 20(정성)입니다."]
    if unknown:
        notes.append("과목 구분을 못 해 뺀 과목: " + ", ".join(unknown))
    return _res("연세대", "추천형 · 반영과목 A", "score", src, rnd(avg, 2), 100,
                [("반영 과목", f"{len(a)}과목 {sum(s['credits'] for s in a)}학점"),
                 ("성취도 평균", f"{rnd(wavg(a, lambda s: YS_A[s['ach']]), 2)}/30"),
                 ("등급 평균", f"{rnd(wavg(a, lambda s: YS_G[s['grade']]), 2)}/70")], notes, a)


SG_ACH = {"A": 100, "B": 90, "C": 70, "D": 40, "E": 0}


def sogang(R):
    """서강대 지역균형: 석차등급 점수 (5 − 등급평균) × 200 (800점) + 성취도 점수 (100점) [+ 출결 100점]."""
    src = "서강대 2028 입학전형 시행계획 10·28쪽(예시 계산 포함)"
    use = [s for s in R if not s["pe"]]
    g = [s for s in use if s["grade"]]
    a = [s for s in use if s["ach"]]
    if not g:
        return None
    gavg = rnd(wavg(g, lambda s: s["grade"]), 4)
    gs = rnd((5 - Fraction(gavg)) * 200, 2)
    asc = rnd(wavg(a, lambda s: SG_ACH[s["ach"]]), 2) if a else Decimal(0)
    return _res("서강대", "지역균형(교과 90% + 출결 10%)", "score", src, gs + asc, 900,
                [("등급평균", f"{gavg}"), ("석차등급 점수", f"{gs}/800"), ("성취도 점수", f"{asc}/100")],
                ["출결 100점은 빼고 900점 만점으로 보입니다(결석·지각 등이 3일 이하면 100점).",
                 "체육·예술 과목은 빼고, 석차등급이 없는 융합선택은 성취도 점수에만 넣었습니다(원문 예시와 같음).",
                 "반영 학기 범위는 원문에 따로 없어 3학년 1학기까지로 계산했습니다."], use)


SK_COMMON = {1: 1000, 2: 950, 3: 880, 4: 750, 5: 600}
SK_SEL = {1: 1000, 2: 970, 3: 900, 4: 800, 5: 650}


def skku(R):
    """성균관대 추천인재 정량 70%: 공통과목 평균 × 0.35 + 선택과목(석차등급 있는 과목) 평균 × 0.35 = 700점."""
    src = "성균관대 2028 입학전형 시행계획 21~22쪽"
    c = [s for s in R if s["grade"] and not s["pe"] and s["kind"] == "공통"]
    sel = [s for s in R if s["grade"] and not s["pe"] and s["kind"] != "공통"]
    if not c and not sel:
        return None
    ca = wavg(c, lambda s: SK_COMMON[s["grade"]]) if c else None
    sa = wavg(sel, lambda s: SK_SEL[s["grade"]]) if sel else None
    cs = ca * Fraction(35, 100) if ca is not None else Fraction(0)
    ss = sa * Fraction(35, 100) if sa is not None else Fraction(0)
    half = not c or not sel      # 아직 한쪽 과목이 없으면 700점 만점 합계를 내지 않는다(반 토막 점수로 보인다)
    return _res("성균관대", "추천인재 정량(70%)", "part" if half else "score", src, None if half else rnd(cs + ss, 2), 700,
                [("공통과목", f"{rnd(cs, 2)}/350 ({len(c)}과목)" if c else "아직 없음"),
                 ("선택과목", f"{rnd(ss, 2)}/350 ({len(sel)}과목)" if sel else "아직 없음(2학년부터)")],
                ["정성평가 30%(교과 학업수월성·충실성, 출결)는 계산하지 않습니다.",
                 "한국사는 공통과목으로 넣었습니다(원문 '전교과', 한국사 별도 언급 없음).",
                 "반올림 규칙은 원문에 없습니다."], c + sel)


EW = {1: Fraction(10), 2: Fraction(92, 10), 3: Fraction(78, 10), 4: Fraction(55, 10), 5: Fraction(0)}


def ewha(R):
    """이화여대 고교추천 교과 80%(800점): 국·수·영·사(역사/도덕 포함)·과 석차등급 점수(10점)에 이수학점 반영."""
    src = "이화여대 2028 입학전형 시행계획 10쪽"
    use = [s for s in R if s["grade"] and s["area"]]
    if not use:
        return None
    avg = wavg(use, lambda s: EW[s["grade"]])
    return _res("이화여대", "고교추천(교과 80% + 출결 5% + 서류 15%)", "score", src, rnd(avg * 80, 2), 800,
                [("석차등급 점수 평균", f"{rnd(avg, 4)}/10"), ("반영 과목", f"{len(use)}과목 {sum(s['credits'] for s in use)}학점")],
                ["800점 환산(평균 × 80)은 원문에 식이 없어 비율대로 계산한 값입니다.",
                 "한국사는 '사회(역사/도덕 포함)' 교과로 넣었습니다.", "출결 50점·서류 150점(정성)은 계산하지 않습니다."], use)


KM = {1: 100, 2: 97, 3: 90, 4: 70, 5: 0}
KM_LINES = {"인문(국·영·수·사)": ("국어", "영어", "수학", "사회"), "자연(국·영·수·과)": ("국어", "영어", "수학", "과학")}


def kookmin(R):
    """국민대 교과우수자Ⅰ(1,000점): 공통·일반선택 평균 × 10 × 0.85 + 진로선택 평균 × 10 × 0.15. 진로선택이 없으면 공통·일반만."""
    src = "국민대 2028 입학전형 시행계획 13·49~50쪽"
    lines, used, fused = [], [], set()
    for line, areas in KM_LINES.items():
        ge = [s for s in R if s["grade"] and s["area"] in areas and s["kind"] in ("공통", "일반")]
        ca = [s for s in R if s["grade"] and s["area"] in areas and s["kind"] == "진로"]
        fused |= {s["subject"] for s in R if s["grade"] and s["area"] in areas and s["kind"] in ("융합", None)}
        if not ge:
            continue
        a = wavg(ge, lambda s: KM[s["grade"]]) * 10
        sc = a * Fraction(85, 100) + wavg(ca, lambda s: KM[s["grade"]]) * 10 * Fraction(15, 100) if ca else a
        lines.append((line, f"{rnd(sc, 2)}/1000 (공통·일반 {len(ge)}과목, 진로 {len(ca)}과목)"))
        used = used or ge + ca
    if not lines:
        return None
    notes = ["한국사는 학교 교과 편제대로 사회에 넣었습니다(원문에 따로 없음).", "반올림 규칙은 원문에 없습니다."]
    if fused:
        notes.append("융합선택·구분 못 한 과목은 원문에 언급이 없어 뺐습니다: " + ", ".join(sorted(fused)))
    return _res("국민대", "교과우수자(학교장추천)Ⅰ(교과 100%)", "score", src, None, 1000, lines, notes, used)


KNU = {1: 400, 2: 380, 3: 360, 4: 300, 5: 0}


def knu(R):
    """경북대 교과우수자·지역인재(교과): 국·수·영·사·과·한국사 전 과목, 등급점수 × 단위수 평균(400점), 셋째 자리 반올림."""
    src = "경북대 2028 대학입학전형 시행계획 46쪽"
    use = [s for s in R if s["grade"] and s["area"]]
    if not use:
        return None
    sc = rnd(wavg(use, lambda s: KNU[s["grade"]]), 2)
    return _res("경북대", "교과우수자·지역인재(교과 80% + 교과이수 충실도 20%)", "score", src, sc, 400,
                [("반영 과목", f"{len(use)}과목 {sum(s['credits'] for s in use)}학점")],
                ["교과이수 충실도 100점(서류, 정성)은 계산하지 않습니다.",
                 "생태환경·과학기술대학·자율미래인재학부는 상위 10개 과목만 반영해 값이 다릅니다."], use)


AJ_G = {1: 100, 2: 96, 3: 90, 4: 80, 5: 0}
AJ_A = {"A": 100, "B": 96, "C": 90, "D": 80, "E": 0}


def ajou(R):
    """아주대 고교추천: 과목마다 등급점수 80% + 성취도점수 20%, 사회·과학 융합선택은 성취도만(상위 5과목). 이수학점 가중, 100점."""
    src = "아주대 2028 입학전형 시행계획(안) 4쪽"
    fus = [s for s in R if s["area"] in ("사회", "과학") and s["kind"] == "융합"]
    main = [s for s in R if s["area"] and s["grade"] and s["ach"] and s not in fus]
    lost = [s["subject"] for s in R if s["area"] and s["grade"] and not s["ach"] and s not in fus]
    if not main:
        return None
    fus = sorted((s for s in fus if s["ach"]), key=lambda s: (-AJ_A[s["ach"]], -s["credits"]))[:5]
    use = main + fus
    sc = rnd(wavg(use, lambda s: AJ_A[s["ach"]] if s in fus else Fraction(AJ_G[s["grade"]] * 8 + AJ_A[s["ach"]] * 2, 10)), 2)
    notes = ["교과 90 + 출결 10으로 뽑습니다. 여기 점수는 교과만 100점으로 본 값입니다. 출결은 미인정 결석 3일까지 만점입니다.",
             "한국사는 사회 교과로 넣었습니다(원문에 따로 없음).", "반올림 규칙은 원문에 없어 소수 둘째 자리까지 보였습니다."]
    if lost:
        notes.append("성취도가 없어 뺀 과목: " + ", ".join(lost))
    return _res("아주대", "고교추천(교과 90% + 출결 10%)", "score", src, sc, 100,
                [("반영 과목", f"{len(use)}과목 {sum(s['credits'] for s in use)}학점"), ("사회·과학 융합선택", f"{len(fus)}과목(성취도만)")],
                notes, use)


# 인천대 5등급제 환산점수표: (교과별 평균 등급의 위 끝, 점수)
INU = [("1.17", 350), ("1.33", 349), ("1.49", 347), ("1.67", 345), ("1.83", 343), ("1.99", 341), ("2.17", 338), ("2.33", 335),
       ("2.49", 332), ("2.67", 329), ("2.83", 325), ("2.99", 321), ("3.17", 317), ("3.33", 313), ("3.49", 307), ("3.67", 300),
       ("3.83", 280), ("3.99", 250), ("5.00", 200)]
INU_LINES = {"인문": (("국어", 30), ("수학", 20), ("영어", 30), ("사회", 20)), "자연": (("국어", 20), ("수학", 30), ("영어", 30), ("과학", 20))}


def incheon(R):
    """인천대 교과성적우수자: 교과별 평균 등급(둘째 자리) → 환산점수 × 교과 비율 + 가산점(이수학점 합 × 0.05). 만점 350(가산점으로 넘을 수 있음)."""
    src = "인천대 2028 대학입학전형 시행계획 33~34쪽"
    lines, used, miss = [], [], set()
    for line, ratio in INU_LINES.items():
        tot, cr, bits = Fraction(0), 0, []
        for a, w in ratio:
            xs = [s for s in R if s["area"] == a and s["grade"]]
            g = rnd(wavg(xs, lambda s: s["grade"]), 2) if xs else Decimal("5.00")
            if not xs:
                miss.add(a)
            tot += Fraction(next(p for top, p in INU if g <= Decimal(top)) * w, 100)
            cr += sum(s["credits"] for s in xs)
            bits.append(f"{a} {g}")
            used += [s for s in xs if s not in used]
        lines.append((line, f"{rnd(tot + Fraction(cr) / 20, 2)}/350 ({' · '.join(bits)} · 가산점 {rnd(Fraction(cr) / 20, 2)})"))
    if not used:
        return None
    notes = ["가산점은 석차등급이 있는 반영 과목의 이수학점 합 × 0.05입니다. 가산점 때문에 350점을 넘을 수 있습니다. 자유전공학부는 × 0.2입니다."]
    if miss:
        notes.append("아직 성적이 없는 교과는 원문대로 최저 등급(5등급)으로 넣었습니다: " + ", ".join(sorted(miss)))
    return _res("인천대", "교과성적우수자(교과 100%)", "score", src, None, 350, lines, notes, used)


GN = {1: 200, 2: 160, 3: 120, 4: 80, 5: 0}
GN_A = {"A": 200, "B": 160, "C": 120, "D": 80, "E": 0}


def _mix(R):
    """(등급과 성취도가 모두 있는 과목, 성취도만 있는 과목, 등급만 있어 뺀 과목 이름). 국·수·영·사·과만."""
    xs = [s for s in R if s["area"]]
    return ([s for s in xs if s["grade"] and s["ach"]], [s for s in xs if s["ach"] and not s["grade"]],
            [s["subject"] for s in xs if s["grade"] and not s["ach"]])


def _lost(notes, lost):
    if lost:
        notes.append("성취도가 없어 뺀 과목: " + ", ".join(sorted(set(lost))))
    return notes


def gnu(R):
    """경상국립대 학생부교과: 800 + (등급 80% + 성취도 20%) 이수학점 가중 평균(200). 사회·과학 융합선택은 성취도만."""
    src = "경상국립대 2028 대학입학전형 기본계획 4·9쪽"
    fus = [s for s in R if s["area"] in ("사회", "과학") and s["kind"] == "융합" and s["ach"]]
    main, _, lost = _mix([s for s in R if s not in fus])
    if not main:
        return None
    use = main + fus
    a = wavg(use, lambda s: GN_A[s["ach"]] if s in fus else Fraction(GN[s["grade"]] * 8 + GN_A[s["ach"]] * 2, 10))
    return _res("경상국립대", "일반·지역인재(교과 100%)", "score", src, rnd(800 + a, 2), 1000,
                [("환산점수 평균", f"{rnd(a, 2)}/200(기본 800점에 더함)"), ("반영 과목", f"{len(use)}과목 {sum(s['credits'] for s in use)}학점")],
                _lost(["과목마다 등급점수 80% + 성취도점수 20%로 합친다고 보고 계산했습니다(원문에는 비율만 있음).",
                       "석차등급이 없는 과학탐구실험은 뺐습니다. 최소 이수 학점과 반올림 규칙은 원문에 숫자가 없습니다.",
                       "수의예·의예·약학은 교과 80% + 정성 20%, 예체능 계열은 수학을 빼고 반영해 값이 다릅니다."], lost), use)


CN = {1: 50, 2: 40, 3: 30, 4: 10, 5: 0}
CN_A = {"A": 50, "B": 45, "C": 35, "D": 15, "E": 0}
DIST_NOTE = "석차등급이 없는 과목은 성취도 A만 만점으로 넣었습니다. B~E는 성취도 분포로 등급점수를 정하는데 여기에는 그 자료가 없어 뺐습니다"


def _rank_or_a(xs, G_, A_):
    """등급 + 성취도 점수. 석차등급이 없으면 A만 만점(원문), B~E는 분포가 필요해 뺀다. → (쓴 과목, 평균, 뺀 과목 이름)."""
    use = [s for s in xs if s["ach"] and (s["grade"] or s["ach"] == "A")]
    out = sorted({s["subject"] for s in xs if s["ach"] and not s["grade"] and s["ach"] != "A"})
    return use, wavg(use, lambda s: A_[s["ach"]] + G_[s["grade"] or 1]), out


def cnu(R):
    """충남대 학생부교과: (석차등급 50 + 성취도 50) 이수단위 가중 평균(100점). 기술·가정/정보, 제2외국어/한문도 넣는다."""
    src = "충남대 2028 대학입학전형 시행계획 23~24쪽"
    xs = [s for s in R if not s["pe"] and not s["subject"].startswith("과학탐구실험")]
    use, a, out = _rank_or_a(xs, CN, CN_A)
    if not any(s["grade"] for s in use):
        return None
    return _res("충남대", "일반·지역인재(교과 100%)", "score", src, rnd(a, 2), 100,
                [("반영 과목", f"{len(use)}과목 {sum(s['credits'] for s in use)}학점")],
                _lost([DIST_NOTE + (": " + ", ".join(out) if out else ".") ,
                       "국·수·영·사·과에 기술·가정/정보, 제2외국어/한문까지 반영합니다. 전문교과는 반영하지 않으니 들었다면 값이 달라집니다.",
                       "반올림 규칙은 원문에 없습니다. 국어·영어·기술교육은 면접 20%, 의·약·수의는 정성 20%가 함께 들어갑니다."],
                      [s["subject"] for s in xs if s["grade"] and not s["ach"]]), use)


CB = {1: Fraction(5), 2: Fraction(4), 3: Fraction(3), 4: Fraction(1), 5: Fraction(0)}
CB_A = {"A": Fraction(5), "B": Fraction(9, 2), "C": Fraction(7, 2), "D": Fraction(3, 2), "E": Fraction(0)}


def cbnu(R):
    """충북대 학생부교과: (성취도 5 + 석차등급 5) 이수학점 가중 평균 × 4 + 40 (80점), 셋째 자리 반올림."""
    src = "충북대 2028 대학입학전형 시행계획 22~26쪽"
    xs = [s for s in R if s["area"]]
    use, a, out = _rank_or_a(xs, CB, CB_A)
    if not any(s["grade"] for s in use):
        return None
    return _res("충북대", "학생부교과·지역인재(교과 100%)", "score", src, rnd(a * 4 + 40, 2), 80,
                [("과목점수 평균", f"{rnd(a, 2)}/10"), ("반영 과목", f"{len(use)}과목 {sum(s['credits'] for s in use)}학점")],
                _lost([DIST_NOTE + (": " + ", ".join(out) if out else "."), "기본점수 40점이 들어 있습니다.",
                       "반영 과목 이름은 모집요강에서 다시 안내합니다. 한국사와 과학탐구실험도 사회·과학 교과로 넣었습니다."],
                      [s["subject"] for s in xs if s["grade"] and not s["ach"]]), use)


JB = {1: 100, 2: 80, 3: 60, 4: 40, 5: 20}
JB_A = {"A": 100, "B": 90, "C": 80, "D": 70, "E": 60}
JB_A3 = {"A": 100, "B": 80, "C": 60}         # 3단계(과학탐구실험)
JB_LINES = {"인문·사회·상경·어문교육": (30, 20, 20, 20, 10), "공학·농생명·자연2·의·치·약": (20, 30, 20, 5, 25), "간호·수의·자연1·환경": (20, 30, 20, 10, 20),
            "생활과학": (25, 25, 20, 15, 15), "수학과학교육": (15, 30, 20, 5, 30), "융합자율전공": (30, 20, 20, 15, 15)}


def jbnu(R):
    """전북대 학생부교과: 교과군별 (등급 80% + 성취도 20%) 이수학점 가중 평균 × 교과 가중치 × 5 (500점). 성취도만 있으면 성취도 100%."""
    src = "전북대 2028 대학입학전형 시행계획(2026.08 수정) 47~49쪽"
    both, only, lost = _mix(R)
    if not both:
        return None

    def val(s):
        if s["grade"]:
            return Fraction(JB[s["grade"]] * 8 + JB_A[s["ach"]] * 2, 10)
        return (JB_A3 if s["subject"].startswith("과학탐구실험") else JB_A).get(s["ach"], 60)
    use = both + only
    by = {a: wavg([s for s in use if s["area"] == a], val) for a in ("국어", "수학", "영어", "사회", "과학")}
    lines = [(n, f"{rnd(sum((by[a] or 0) * w for a, w in zip(by, ws)) / 20, 2)}/500") for n, ws in JB_LINES.items()]
    lines.append(("교과별 점수", " · ".join(f"{a} {rnd(v, 1)}" if v is not None else f"{a} 없음" for a, v in by.items())))
    notes = ["여기에 기본점수 500점을 더해 1,000점 만점으로 뽑습니다.", "한국사는 사회(역사/도덕 포함) 교과로 넣었습니다. 반올림 규칙은 원문에 없습니다."]
    miss = [a for a, v in by.items() if v is None]
    if miss:
        notes.append("아직 성적이 없는 교과는 원문대로 0점입니다: " + ", ".join(miss))
    return _res("전북대", "일반학생·지역인재(교과 100%)", "score", src, None, 500, lines, _lost(notes, lost), use)


JN = {1: 100, 2: 90, 3: 80, 4: 70, 5: 0}
JN_A = {"A": 5, "B": 4, "C": 3, "D": 2, "E": 1}


def jnu(R):
    """전남대 학생부교과: 660 + 등급점수 이수학점 가중 평균 × 2.25 (885점) + 진로·융합선택 성취도 상위 3과목 (15점) + 출결 (100점)."""
    src = "전남대 2028 대학입학전형 시행계획(안) '학생부 반영 방법'"
    g = [s for s in R if s["area"] and s["grade"]]
    if not g:
        return None
    top = sorted((JN_A[s["ach"]] for s in R if s["area"] and s["kind"] in ("진로", "융합") and s["ach"]), reverse=True)[:3]
    gs = rnd(660 + wavg(g, lambda s: JN[s["grade"]]) * Fraction(225, 100), 2)
    full = len(top) == 3
    return _res("전남대", "일반·지역인재(교과 90% + 출결 10%)", "score" if full else "part", src, gs + sum(top) if full else None, 900,
                [("석차등급 과목", f"{gs}/885 ({len(g)}과목 {sum(s['credits'] for s in g)}학점, 기본 660점 포함)"),
                 ("진로·융합선택 성취도", f"{sum(top)}/15 (상위 3과목)" if full else f"아직 {len(top)}과목(3과목이 있어야 계산)")],
                ["출결 100점은 빼고 900점 만점으로 보입니다(미인정 결석이 없으면 100점).",
                 "석차등급이 있는 진로선택은 등급점수와 성취도 점수에 모두 넣었습니다(원문에 둘을 나누라는 말이 없음).",
                 "진로·융합선택이 3과목보다 적은 채로 지원하면 대학이 비교내신으로 바꿔 계산합니다.",
                 "인문대학은 제2외국어/한문도 반영해 값이 다릅니다. 반올림 규칙은 원문에 없습니다."], g)


# ---------- 점수표가 아직 없는 대학: 반영 과목 평균 등급만 ----------

def _avg_only(univ, name, src, use, how, extra=()):
    if not use:
        return None
    return _res(univ, name, "avg", src, _avg_grade(use), None,
                [("반영 과목 평균 등급", f"{_avg_grade(use)}등급"), ("반영 과목", f"{len(use)}과목 {sum(s['credits'] for s in use)}학점 · {how}")],
                ["등급별 환산점수표가 시행계획에 없어(모집요강에서 확인) 아직 점수를 낼 수 없습니다. 반영 과목만 모아 이수학점 가중 평균 등급을 보였습니다.",
                 *extra], use)


def hanyang(R):
    return _avg_only("한양대", "추천형(교과 60% + 종합평가 40%)", "한양대 2028 대학입학전형 시행계획 10·31~32쪽",
                     [s for s in R if s["grade"] and s["area"]], "국·영·사·과·수·한국사, 석차등급 과목",
                     ["학생부종합평가 40%(정성)가 함께 들어갑니다."])


def chungang(R):
    return _avg_only("중앙대", "지역균형(교과 90% + 출결 10%)", "중앙대 2028 입학전형 시행계획 15·48쪽",
                     [s for s in R if s["grade"] and not s["pe"]], "전체 교과, 석차등급 과목",
                     ["고교별 추천 20명 이내."])


def kyunghee(R):
    """경희대 지역균형: 진로선택(사회·과학)은 석차등급과 성취도 치환등급(A=1…E=5) 중 좋은 쪽."""
    tr = {"A": 1, "B": 2, "C": 3, "D": 4, "E": 5}
    out = []
    for line, areas in (("인문", ("국어", "수학", "영어", "사회")), ("자연", ("국어", "수학", "영어", "과학"))):
        use = []
        for s in R:
            if not s["grade"] or not (s["area"] in areas or (line == "자연" and s["history"])):
                continue
            g = s["grade"]
            if s["kind"] == "진로" and s["area"] in ("사회", "과학") and s["ach"]:
                g = min(g, tr[s["ach"]])
            use.append(dict(s, grade=g))
        if use:
            out.append((line, use))
    if not out:
        return None
    r = _avg_only("경희대", "지역균형(교과 56% + 비교과 14% + 교과종합평가 30%)", "경희대 2028 입학전형 시행계획 20~21·55~56쪽",
                  out[0][1], "", ["진로선택(사회·과학)은 석차등급과 성취도(A=1등급…) 중 좋은 쪽을 넣었습니다.",
                                  "교과종합평가 30%(정성)와 출결·봉사가 함께 들어갑니다."])
    r["parts"] = [(f"{line} 반영 과목 평균", f"{_avg_grade(u)}등급 ({len(u)}과목)") for line, u in out]
    r["score"] = None
    return r


def hufs(R):
    return _avg_only("한국외대", "학교장추천(교과 70% + 교과종합평가 30%)", "한국외대 2028 입학전형 시행계획 6·19쪽",
                     [s for s in R if s["grade"] and s["area"]], "국·수·영·사(역사/도덕 포함)·과 전 과목",
                     ["교과종합평가 30%(정성)가 함께 들어갑니다."])


def uos(R):
    return _avg_only("서울시립대", "지역균형선발(교과 60% + 서류 40%)", "서울시립대 2028 입학전형 시행계획 8·19쪽",
                     [s for s in R if s["grade"] and not s["pe"]], "전 교과, 석차등급 과목",
                     ["이수학점 가중 여부도 원문에 없습니다.", "서류평가 40%(정성)가 함께 들어갑니다."])


def konkuk(R):
    """상위 20과목(공통·일반·진로). 석차등급이 좋은 순, 같으면 학점이 큰 순으로 고른다."""
    xs = [s for s in R if s["grade"] and s["area"] and s["kind"] != "융합"]
    use = sorted(xs, key=lambda s: (s["grade"], -s["credits"]))[:20]
    return _avg_only("건국대", "KU지역균형(교과 정량 70% + 교과 정성 30%)", "건국대 2028 입학전형 시행계획 16·45쪽", use,
                     "국·수·영·사·과·한국사의 공통·일반·진로선택 중 상위 20과목",
                     ["상위 20과목을 고르는 순서는 원문에 자세히 없어, 등급이 좋은 순(같으면 학점이 큰 순)으로 골랐습니다.",
                      "교과 정성 30%(이수 내역·세특)가 함께 들어갑니다."])


def _two_lines(r, R, pick):
    """인문·자연 반영 교과가 다른 대학: 평균 등급을 두 줄로."""
    out = [(n, [s for s in pick if s["area"] in ("국어", "수학", "영어", a)]) for n, a in (("인문", "사회"), ("자연", "과학"))]
    r["parts"] = [(f"{n} 반영 과목 평균", f"{_avg_grade(u)}등급 ({len(u)}과목)") for n, u in out if u]
    r["score"] = None
    return r


def hongik(R):
    pick = [s for s in R if s["grade"] and s["ach"] and s["area"] and not (s["kind"] == "융합" and s["area"] in ("사회", "과학"))]
    r = _avg_only("홍익대", "학교장추천자(교과 95% + 출결 5%)", "홍익대 2028 입학전형 시행계획(2026.07 수정) 8쪽", pick, "",
                  ["석차등급과 성취도가 모두 있는 과목만 반영합니다. 성취도 점수(A 10·B 9·C 7·D 4·E 0)는 나왔지만 석차등급과 어떻게 합치는지는 원문에 없습니다."])
    return _two_lines(r, R, pick) if r else None


def inha(R):
    use = [s for s in R if s["grade"] and s["area"] and s["kind"] in ("공통", "일반")]
    return _avg_only("인하대", "지역균형(교과 90% + 출결 5% + 봉사 5%)", "인하대 2028 대학입학전형 시행계획 16·34~36쪽", use,
                     "국·수·영·사·과의 공통·일반선택",
                     ["진로·융합선택은 성취도로 바꿔 상위 3과목을 더 넣습니다(환산표 공지 전이라 평균에서 뺐습니다).",
                      "석차등급이 있는 반영 과목이 10과목 이하이면 교과 점수가 0점입니다."])


LANG2 = ("일본", "중국", "독일", "프랑스", "스페인", "러시아", "아랍", "베트남", "한문", "한자")


def handong(R):
    """한동대: G-Impact 전 교과 상위 10과목, G-Challenge 영어·제2외국어/한문 상위 5과목. 이수단위를 곱하지 않는다."""
    def top(xs, n):
        return sorted((s for s in xs if s["grade"]), key=lambda s: s["grade"])[:n]

    def plain(xs):
        return rnd(Fraction(sum(s["grade"] for s in xs), len(xs)), 2)
    ten = top([s for s in R if not s["pe"]], 10)
    five = top([s for s in R if s["area"] == "영어" or any(w in s["subject"] for w in LANG2)], 5)
    if not ten:
        return None
    r = _avg_only("한동대", "G-Impact · G-Challenge(교과 100%)", "한동대 2028 대학입학전형 시행계획 10·14~15쪽", ten, "",
                  ["과목마다 원점수·석차등급·성취도 중 높은 점수를 쓰는데 점수표가 없어, 석차등급만으로 상위 과목을 골랐습니다.",
                   "이수단위를 곱하지 않은 평균입니다(원문: 이수단위 미반영)."])
    r["notes"][0] = "등급별 환산점수표가 시행계획에 없어(모집요강에서 확인) 아직 점수를 낼 수 없습니다. 반영 과목의 평균 등급만 보였습니다."
    r["score"] = None
    r["parts"] = [("G-Impact: 전 교과 상위 10과목", f"{plain(ten)}등급 ({len(ten)}과목)")]
    if five:
        r["parts"].append(("G-Challenge: 영어·제2외국어/한문 상위 5과목", f"{plain(five)}등급 ({len(five)}과목)"))
    return r


CALCS = {"연세대": yonsei, "고려대": korea, "서강대": sogang, "성균관대": skku, "한양대": hanyang, "이화여대": ewha,
         "중앙대": chungang, "경희대": kyunghee, "한국외대": hufs, "서울시립대": uos, "국민대": kookmin, "경북대": knu,
         "건국대": konkuk, "홍익대": hongik, "아주대": ajou, "인하대": inha, "인천대": incheon,
         "한동대": handong, "경상국립대": gnu, "충남대": cnu, "충북대": cbnu, "전북대": jbnu, "전남대": jnu}


def build(sems) -> dict:
    """{대학: 결과}. 결과가 없으면 그 대학은 빠진다."""
    R, notes = rows(sems)
    if not R:
        return {"ok": False, "notes": notes or ["반영할 학기말 성적이 아직 없습니다."], "by": {}}
    by = {}
    for u, f in CALCS.items():
        r = f(R)
        if r:
            by[u] = r
    return {"ok": True, "notes": notes, "by": by}
