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

AREAS = ("국어", "수학", "영어", "사회", "과학")

# ---------- 과목 구분 (2022 개정 교육과정 보통교과) ----------
_N = lambda s: (s or "").replace(" ", "").replace("Ⅰ", "1").replace("Ⅱ", "2").replace("·", "")  # noqa: E731
COMMON_PREFIX = ("공통국어", "공통수학", "공통영어", "기본수학", "기본영어", "한국사", "통합사회", "통합과학", "과학탐구실험")
GENERAL = {_N(s) for s in (
    "화법과 언어", "독서와 작문", "문학", "대수", "미적분Ⅰ", "확률과 통계", "영어Ⅰ", "영어Ⅱ", "영어 독해와 작문",
    "세계시민과 지리", "세계사", "사회와 문화", "현대사회와 윤리", "물리학", "화학", "생명과학", "지구과학")}
CAREER = {_N(s) for s in (
    "주제 탐구 독서", "문학과 영상", "직무 의사소통", "기하", "미적분Ⅱ", "경제 수학", "인공지능 수학", "직무 수학",
    "영미 문학 읽기", "영어 발표와 토론", "심화 영어", "심화 영어 독해와 작문", "직무 영어",
    "한국지리 탐구", "도시의 미래 탐구", "동아시아 역사 기행", "정치", "법과 사회", "경제", "윤리와 사상", "인문학과 윤리",
    "국제 관계의 이해", "역학과 에너지", "전자기와 양자", "물질과 에너지", "화학 반응의 세계", "세포와 물질대사",
    "생물의 유전", "지구시스템과학", "행성우주과학")}
FUSION = {_N(s) for s in (
    "독서 토론과 글쓰기", "매체 의사소통", "언어생활 탐구", "수학과 문화", "실용 통계", "수학과제 탐구",
    "실생활 영어 회화", "미디어 영어", "세계 문화와 영어", "여행지리", "역사로 탐구하는 현대 세계", "사회문제 탐구",
    "금융과 경제생활", "윤리문제 탐구", "기후변화와 지속가능한 세계", "과학의 역사와 문화", "기후변화와 환경생태", "융합과학 탐구")}


def kind_of(subject: str) -> str | None:
    """'공통' · '일반' · '진로' · '융합' · None(목록에 없는 과목)."""
    n = _N(subject)
    if any(n.startswith(p) for p in COMMON_PREFIX):
        return "공통"
    for name, k in ((GENERAL, "일반"), (CAREER, "진로"), (FUSION, "융합")):
        if n in name:
            return k
    return None


def area_of(r) -> str | None:
    """국어·수학·영어·사회·과학 중 하나. 학생부 교과 칸이 있으면 그것('사회(역사/도덕포함)' → 사회), 없으면 과목 이름으로."""
    k = (r.get("kyogwa") or "").replace(" ", "")
    if k:
        return next((a for a in AREAS if k.startswith(a)), None)
    a = r.get("area")
    return "사회" if a == "한국사" else (a if a in AREAS else None)


def rows(sems) -> tuple[list[dict], list[str]]:
    """반영 범위(3학년 1학기까지) 안의 과목. 9등급 성적이 있으면 ([], 알림)."""
    out, notes = [], []
    for S in sems:
        if not S.get("has_final"):
            continue
        if S["grade"] == 3 and S["semester"] == 2:
            notes.append("고3 2학기는 졸업예정자 반영범위(3학년 1학기까지) 밖이라 넣지 않았습니다.")
            continue
        for r in S["subjects"]:
            g = r.get("grade")
            if g and g > 5:
                return [], ["9등급 성적이 있어 계산하지 않습니다. 아래 전형은 2028년 졸업예정자(5등급제)만 지원할 수 있습니다."]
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
    return _res("성균관대", "추천인재 정량(70%)", "score", src, rnd(cs + ss, 2), 700,
                [("공통과목", f"{rnd(cs, 2)}/350 ({len(c)}과목)"), ("선택과목", f"{rnd(ss, 2)}/350 ({len(sel)}과목)")],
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


# ---------- 점수표가 아직 없는 대학: 반영 과목 평균 등급만 ----------

def _avg_only(univ, name, src, use, how, extra=()):
    if not use:
        return None
    return _res(univ, name, "avg", src, _avg_grade(use), None,
                [("반영 과목 평균 등급", f"{_avg_grade(use)}등급"), ("반영 과목", f"{len(use)}과목 {sum(s['credits'] for s in use)}학점 · {how}")],
                ["등급별 환산점수표는 '모집요강에 공지'라 아직 점수를 낼 수 없습니다. 반영 과목만 모아 이수학점 가중 평균 등급을 보였습니다.",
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


CALCS = {"연세대": yonsei, "고려대": korea, "서강대": sogang, "성균관대": skku, "한양대": hanyang, "이화여대": ewha,
         "중앙대": chungang, "경희대": kyunghee, "한국외대": hufs, "서울시립대": uos, "국민대": kookmin, "경북대": knu}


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
