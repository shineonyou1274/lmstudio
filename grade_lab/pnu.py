"""부산대학교 2028학년도 학생부교과 교과 성적 계산(2022 개정 교육과정 = 5등급제 이수자). AI는 쓰지 않는다.

원문: 부산대학교 「2028학년도 대학입학전형 기본계획」(35쪽, PDF 생성 2026-04-29)
  - 인쇄 p.25 「학생부 교과 성적 반영방법」: 교과우수·교과지역·농어촌학생·지역저소득층학생 전형
      반영교과 = 국어/수학/영어/사회/과학 교과 전과목 중 석차등급이 기재된 과목, 석차등급·이수학점
      반영범위 = 졸업예정자 3학년 1학기까지, 학년별 반영비율 없음
      변환점수 1~5등급 = 100·98·95·90·0
      반영교과 평균 = Σ(변환점수×이수학점) ÷ Σ이수학점,  교과 성적 = 평균 × 교과배점(80) ÷ 100
      중간 계산과정·최종 성적 모두 소수점 아래 다섯째 자리에서 버림(넷째 자리까지 남김)
  - 인쇄 p.13~14 학생부교과(탐구전형): 계열별 반영비율(아래 TAMGU), 변환점수 99.5·97.5·94.5·90·0,
      교과별 평균 = Σ(변환점수×이수학점) ÷ Σ이수학점,  A = Σ(교과별 평균 × 반영비율),
      우수과목 B = 지정교과(인문·사회: 국어/영어/사회, 자연: 수학/과학) 선택과목 중 1등급 과목 수 × 0.05 (최대 0.5),
      1단계 = A + B (100점),  2단계 = 1단계 60점 환산 + 교과역량면접 40점
  - 2015 개정(9등급제) 이수자의 산출방법은 '추후 수시모집요강 공지'라서 계산하지 않는다.
  - 선생님이 보낸 '2028_내신_5등급_9등급_환산_및_대학점수_프로그램.xlsx' 3번 시트와 같은 규칙(시험으로 대조).

판단이 필요한 곳(화면에 밝힌다)
  - 한국사: 2022 개정 학생부에서 한국사1·2는 교과가 '사회(역사/도덕포함)'로 적힌다. 원문 '사회교과 전과목'을 글자대로 읽으면
    들어가지만, 위 엑셀은 빼고 계산했다. 직전 해 「2027학년도 수시모집요강」 인쇄 p.60~61은 교과전형 반영교과를
    '국어, 수학, 영어, 사회, 과학, 한국사'로 적고 예시 계산에도 한국사1·2를 넣었다. 그래서 넣은 값을 기본으로 하고,
    뺀 값은 참고로 함께 보여 준다. 2028 수시모집요강이 나오면 다시 확인한다.
  - 선택과목(우수과목 B): 공통과목(공통국어·공통수학·공통영어·기본수학·기본영어·한국사·통합사회·통합과학·과학탐구실험)이 아닌 과목.
"""
from __future__ import annotations

from fractions import Fraction

SOURCE = "부산대학교 「2028학년도 대학입학전형 기본계획」(2026-04) 인쇄 p.13~14·25"
AREAS = ("국어", "수학", "영어", "사회", "과학")
CONV = {1: 100, 2: 98, 3: 95, 4: 90, 5: 0}
CONV_TAMGU = {1: Fraction(995, 10), 2: Fraction(975, 10), 3: Fraction(945, 10), 4: 90, 5: 0}
SCORE_MAX = 80
TAMGU = {   # 계열: ({교과: 반영비율 %}, 우수과목 지정교과, 모집단위)
    "인문·사회": ({"국어": 30, "수학": 10, "영어": 30, "사회": 30}, ("국어", "영어", "사회"), "인문대학, 사회과학대학"),
    "경제통상·경영": ({"국어": 10, "수학": 40, "영어": 40, "사회": 10}, ("국어", "영어", "사회"), "무역학부, 경제학부, 경영학과"),
    "자연": ({"국어": 10, "수학": 40, "영어": 10, "과학": 40}, ("수학", "과학"), "자연과학·공과·간호·정보의생명공학대학, 학부대학"),
}
COMMON = ("공통국어", "공통수학", "공통영어", "기본수학", "기본영어", "한국사", "통합사회", "통합과학", "과학탐구실험")


def trunc4(x) -> Fraction:
    """소수점 아래 다섯째 자리에서 버림."""
    x = Fraction(x)
    return Fraction(int(x * 10000), 10000) if x >= 0 else -Fraction(int(-x * 10000), 10000)


def kyogwa_of(r) -> str | None:
    """부산대 반영교과. 학생부 값이면 적힌 교과로, 일람표로 계산한 값이면 과목 이름으로 정한다."""
    k = (r.get("kyogwa") or "").replace(" ", "")
    if k:
        for a in AREAS:
            if k.startswith(a):
                return a
        return None
    a = r.get("area")
    return "사회" if a == "한국사" else (a if a in AREAS else None)


def is_history(r) -> bool:
    return "한국사" in r["subject"]


def is_elective(r) -> bool:
    return not any(c in r["subject"].replace(" ", "") for c in COMMON)


def subjects(sems) -> tuple[list[dict], list[str]]:
    """반영 과목 [{label, subject, kyogwa, credits, grade, history, elective}]과 알림."""
    out, notes = [], []
    for S in sems:
        if not S.get("has_final"):
            continue
        if S.get("scale") == 9:
            return [], ["9등급 성적이 있어 계산하지 않습니다(2015 개정 이수자 산출방법은 모집요강에서 공지 예정)."]
        if S["grade"] == 3 and S["semester"] == 2:
            notes.append("고3 2학기는 졸업예정자 반영범위(3학년 1학기까지) 밖이라 넣지 않았습니다.")
            continue
        for r in S["subjects"]:
            g, cr, k = r.get("grade"), r.get("credits"), kyogwa_of(r)
            if not g or not k:
                continue
            if g not in CONV:
                return [], ["9등급 성적이 있어 계산하지 않습니다(2015 개정 이수자 산출방법은 모집요강에서 공지 예정)."]
            if not cr:
                notes.append(f"{S['label']} {r['subject']}: 이수학점이 없어 뺐습니다.")
                continue
            out.append({"label": S["label"], "subject": r["subject"], "kyogwa": k, "credits": cr, "grade": g,
                        "history": is_history(r), "elective": is_elective(r)})
    return out, notes


def gyogwa_score(subs) -> dict | None:
    """교과우수·교과지역·농어촌·지역저소득 전형 교과 성적(80점)."""
    w = sum(s["credits"] for s in subs)
    if not w:
        return None
    avg = trunc4(Fraction(sum(CONV[s["grade"]] * s["credits"] for s in subs), w))
    return {"avg100": avg, "score": trunc4(avg * SCORE_MAX / 100), "n": len(subs), "credits": w}


def tamgu_score(subs, line: str) -> dict | None:
    ratio, picks, _ = TAMGU[line]
    a = Fraction(0)
    per = {}
    for k, pct in ratio.items():
        ss = [s for s in subs if s["kyogwa"] == k]
        w = sum(s["credits"] for s in ss)
        if not w:
            return None          # 반영교과 성적이 하나라도 없으면 계산하지 않는다
        per[k] = trunc4(Fraction(sum(CONV_TAMGU[s["grade"]] * s["credits"] for s in ss), w))
        a += per[k] * pct / 100
    a = trunc4(a)
    ones = [s for s in subs if s["kyogwa"] in picks and s["elective"] and s["grade"] == 1]
    b = min(Fraction(len(ones) * 5, 100), Fraction(1, 2))
    stage1 = trunc4(a + b)
    return {"per": per, "A": a, "B": b, "ones": [s["subject"] for s in ones], "stage1": stage1,
            "as60": trunc4(stage1 * 60 / 100)}


def build(sems) -> dict:
    subs, notes = subjects(sems)
    if not subs:
        return {"ok": False, "notes": notes or ["반영할 국·수·영·사·과 석차등급이 아직 없습니다."]}
    with_h = gyogwa_score(subs)
    without = gyogwa_score([s for s in subs if not s["history"]])
    tamgu = {line: tamgu_score(subs, line) for line in TAMGU}
    tamgu_noh = {line: tamgu_score([s for s in subs if not s["history"]], line) for line in TAMGU}
    has_h = any(s["history"] for s in subs)
    return {"ok": True, "subjects": subs, "notes": notes, "gyogwa": with_h, "gyogwa_no_history": without if has_h else None,
            "tamgu": tamgu, "tamgu_no_history": tamgu_noh if has_h else None,
            "terms": sorted({s["label"] for s in subs}, key=lambda t: (t[1], t[3]))}
