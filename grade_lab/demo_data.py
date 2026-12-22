"""연습용 가상 누적 자료를 만든다. 실제 학생 정보는 하나도 없다.

가상 상황: 가상고등학교, 2025학년도 고1(3·6·9·10월) → 2026학년도 고2(3·6·9·10월), 두 반 40명.
진급할 때 반을 섞는다(학번이 바뀌어도 같은 학생으로 이어지는지 보기 위해).
통지표 PDF를 읽은 것과 같은 모양의 자료를 store.import_records로 넣는다(PDF 읽기와 같은 저장 경로).

실행:  python grade_lab/demo_data.py        → grade_lab/local_data/demo.db
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests" / "fixtures"))

import make_tongjipyo as mk  # noqa: E402
import store  # noqa: E402

DEMO_DB = HERE / "local_data" / "demo.db"
SEED = 20261127
N_CLASS, PER = 2, 20
MONTHS = [3, 6, 9, 10]
SUBJ = ["국어", "수학", "영어", "한국사", "사회탐구", "과학탐구"]


def add_surveys(con):
    """연습용 학생 조사와 관심 전형(2-1반 몇 명). 성적을 만드는 난수 순서는 건드리지 않는다."""
    import goals
    import survey
    rng = random.Random(SEED + 1)
    wish = [("간호", "간호학과", "부산대"), ("컴퓨터", "컴퓨터공학과", "경북대"), ("초등 교육", "초등교육과", "진주교대"), ("", "", "")]
    rows = con.execute("SELECT uid FROM enrollments WHERE school_year=2026 AND grade=2 AND class=1 ORDER BY number").fetchall()
    for i, (uid,) in enumerate(rows):
        if i % 5 == 4:
            continue                                  # 아직 안 낸 학생
        a = {k: rng.choice(o) if kind == "one" else rng.sample(o, 1 if k == "track" else 2)
             for k, _, kind, o in survey.ITEMS if o and k not in ("help", "skill", "merit", "equal", "q_other")}
        a["meet"] = "빨리 하고 싶음" if i % 9 == 0 else "차례대로 해도 됨"
        a["career"], a["dept"], a["univ"] = wish[i % 4]
        if i % 4 != 3:
            a["decided"] = "정했음"
        a["track"] = [x for x in a["track"] if x != "실기·특기"] or ["학생부종합"]
        a["skill"], a["merit"], a["equal"], a["q_other"] = ["없음"], "아니요", "해당함" if i == 5 else "해당 없음", ["없음"]
        if i == 7:
            a.update(career="체육 교사", dept="체육교육과", univ="", track=["실기·특기"], skill=["체육"])
        if i == 2:
            a["merit"] = "예"
        if i % 9 == 0:
            a["worry"] = "공부한 만큼 성적이 오르지 않아 걱정입니다."
        a["good"] = [s for s in a["good"] if s not in a["hard"]]
        survey.save(con, uid, 2026, survey.clean(a))
        if i % 4 == 0:
            goals.add(con, uid, "부산대|교과우수전형|자연과학·공과·간호 등", "간호학과")
            goals.add(con, uid, "부산대|서류전형(신설)|자연(약학부 제외)", "간호학과")


# 연습용 권장과목 몇 줄(구글 시트 '학생부 분석기 지식베이스'의 줄 모양 그대로). 실제로는 시트를 엑셀로 받아 올린다
REC_SAMPLE = [
    ("부산대", "간호학과", "간호대학", "화학, 생명과학", "", "제시 과목 관련 일반선택 과목 및 진로선택 과목 중 3과목 이상 이수"),
    ("부산대", "수학교육과", "사범대학", "확률과 통계, 기하, 미적분Ⅱ", "", "제시 과목 중 2과목 이상 이수"),
    ("부산대", "건축공학과", "공과대학", "기하, 미적분Ⅱ, 물리학, 화학", "",
     "기하, 미적분Ⅱ 중 1과목 이상 이수, \n물리학, 화학 관련 일반선택 과목 및 진로선택 과목 중 3과목 이상 이수"),
    ("경북대", "간호학과", "간호대학", "생명과학, 화학", "세포와 물질대사, 생물의 유전, 화학 반응의 세계", "3과목 이상(위계에 맞게) 이수 권장"),
    ("경북대", "IT대학 · 전 모집단위", "IT대학", "대수, 미적분Ⅰ, 확률과 통계, 물리학, 화학", "미적분Ⅱ, 기하, 역학과 에너지, 전자기와 양자",
     "3과목 이상(위계에 맞게) 이수 권장"),
    ("경북대", "사학과", "인문대학", "세계사, 사회와 문화", "동아시아 역사기행", "2과목 이상(위계에 맞게) 이수 권장"),
    ("서울대", "사회복지학과", "사회과학대학", "제2외국어/한문", "", "해당 교과(군)의 일반선택, 진로선택, 융합선택 과목 중 1과목 이상"),
    ("서울대", "항공우주공학과", "공과대학", "물리학", "기하, 미적분Ⅱ, 과학", "과학 교과의 진로선택 과목 중 3과목 이상"),
    ("고려대", "수학과", "이과대학", "", "미적분Ⅱ, 기하", ""),
    ("가톨릭대", "국어국문학과", "국어국문학과", "인문사회계열 진로 및 적성을 고려하여 교과목 선택 이수", "", ""),
]


def add_courses(con):
    import courses
    cols = ("univ", "unit", "college", "core", "rec", "note")
    courses.save(con, {"rows": [dict(zip(cols, r)) for r in REC_SAMPLE]})


def add_applied(con):
    """연습용 지원·결과(2-1반 몇 명). 실제로는 3학년 담임이 적는다."""
    import applied
    import overview
    import records
    records.ensure(con)
    rng = random.Random(SEED + 2)
    pool = [("수시", "부산대", "간호학과", "학생부교과", "교과우수"), ("수시", "경북대", "컴퓨터학부", "학생부종합", "일반학생"),
            ("수시", "부산대", "기계공학부", "학생부종합", "학생부종합"), ("수시", "전남대", "경영학부", "학생부교과", "일반"),
            ("수시", "경상국립대", "간호학과", "학생부교과", "지역인재"), ("수시", "부산대", "국어국문학과", "논술", "논술"),
            ("정시 가군", "부산대", "경영학과", "수능", ""), ("정시 나군", "경북대", "전자공학부", "수능", "")]
    rows = con.execute("SELECT uid FROM enrollments WHERE school_year=2026 AND grade=2 AND class=1 ORDER BY number").fetchall()
    for i, (uid,) in enumerate(rows):
        if i % 3 == 2:
            continue
        ov = overview.build(con, uid)
        for period, univ, dept, track, name in rng.sample(pool, 3 + i % 3):
            n = ov["overall"] or 3.0
            res = rng.choices(applied.RESULTS[:5], weights=(2, 1, 4 if n < 2.6 else 2, 1, 2 if n < 2.6 else 5))[0]
            k = applied.add(con, uid, {"period": period, "univ": univ, "dept": dept, "track": track, "name": name, "result": res},
                            2028, ov["overall"], ov["scale"], (ov["last_mock"] or {}).get("avg"))
            if res == "불합격" and track != "수능" and rng.random() < 0.4:
                applied.update(con, uid, k, {"result": res, "min_fail": "1"})
            if res in applied.PASS and rng.random() < 0.4:
                applied.update(con, uid, k, {"result": res, "registered": "1"})


def add_counsels(con, today=None):
    """연습용 상담 기록(2-1반). 몇 명은 아직 못 만났고, 몇 명은 확인일이 지났다."""
    import records
    from datetime import date, timedelta
    records.ensure(con)
    d = today or date.today()
    rng = random.Random(SEED + 3)
    y = 2026
    lo, hi = date(y, 3, 10), min(d, date(y + 1, 2, 20))
    if hi <= lo:
        return
    topics = ("1학기 첫 상담", "모의고사 뒤 상담", "진로와 선택 과목", "기말고사 계획", "학부모 상담", "생활 습관")
    rows = con.execute("SELECT uid FROM enrollments WHERE school_year=? AND grade=2 AND class=1 ORDER BY number", (y,)).fetchall()
    for i, (uid,) in enumerate(rows):
        if i % 6 == 4:
            continue                                   # 아직 못 만난 학생
        days = sorted(lo + timedelta(days=rng.randrange((hi - lo).days + 1)) for _ in range(1 + (i * 7) % 4))
        if i % 5 == 0:
            days = [min(x, hi - timedelta(days=50)) for x in days]   # 오래 못 만난 학생
        for k, day in enumerate(days):
            parent = (i * 3 + k) % 5 == 0
            nxt = ""
            if k == len(days) - 1 and i % 3 == 0:
                nxt = max(day, d + timedelta(days=(-6 if i % 2 else 4))).isoformat()
            records.save_counsel(con, uid, {"day": day.isoformat(), "target": "학생과 학부모" if parent else "학생",
                                            "method": "전화" if parent else "대면", "topic": topics[(i + k) % len(topics)],
                                            "content": "연습용으로 넣은 상담 기록입니다.", "agreed": "", "next_day": nxt})


def build(db_path=DEMO_DB) -> Path:
    db_path = Path(db_path)
    for p in (db_path, Path(str(db_path) + "-wal"), Path(str(db_path) + "-shm")):
        if p.exists():
            p.unlink()
    con = store.connect(db_path)
    rng = random.Random(SEED)
    people = []
    for i in range(N_CLASS * PER):
        people.append({"name": f"가상학생{i + 1:03d}", "ability": rng.gauss(0, 1),
                       "growth": rng.gauss(0, 0.12),                      # 시험마다 조금씩 오르거나 내림
                       "skill": {s: rng.gauss(0, 0.45) for s in SUBJ},
                       # 습관(가상): 몇 명은 쉬운 문항에서 자주 놓치고, 몇 명은 어려운 문항에서 막힌다
                       "slip": 0.22 if i % 7 == 0 else 0.0,
                       "hard_drop": 0.6 if i % 7 == 3 else 0.0})
    # 1학년 반 배정
    order = list(range(len(people)))
    seats = {}
    for idx, p in enumerate(order):
        seats[(2025, p)] = (1, idx // PER + 1, idx % PER + 1)
    rng.shuffle(order)
    for idx, p in enumerate(order):
        seats[(2026, p)] = (2, idx // PER + 1, idx % PER + 1)
    for year in (2025, 2026):
        rows = []
        for p, person in enumerate(people):
            g, c, n = seats[(year, p)]
            rows.append({"hakbun": f"{g}{c}{n:02d}", "name": person["name"], "prev_hakbun": ""})
        rows.sort(key=lambda r: r["hakbun"])
        rep = store.import_roster(con, year, rows)
        assert not rep["pending"], rep["pending"]

    t = 0
    absent = {(2025, 6, 7), (2026, 9, 23)}            # 결시: 그 회차 통지표 없음
    for year in (2025, 2026):
        for month in MONTHS:
            exam = mk.make_exam(rng)
            pages = []
            for p, person in enumerate(people):
                if (year, month, p) in absent:
                    continue
                g, c, n = seats[(year, p)]
                st = mk.make_student(rng, exam, n, PER, PER, N_CLASS * PER,
                                     ability=person["ability"] + person["growth"] * t, skill=person["skill"],
                                     student={"grade": g, "class": c, "number": n, "name": person["name"]},
                                     slip=person["slip"], hard_drop=person["hard_drop"])
                st.update({"exam": {"year": year, "month": month, "grade": g, "school": "가상고등학교",
                                    "date": f"{year}-{month:02d}-15"}, "problems": []})
                for rows in st["subareas"].values():
                    for r in rows:
                        r.pop("_label", None)
                st["page"]["pdf_page"] = len(pages) + 1
                pages.append(st)
            rep = store.import_records(con, {"pages": pages, "problems": []}, f"demo-{year}-{month}.pdf",
                                       f"demo-{year}-{month}")
            assert not rep["held"], rep["held"]
            t += 1
    add_naesin(con, people, seats, rng)
    add_surveys(con)
    add_courses(con)
    add_applied(con)
    add_counsels(con)
    con.close()
    return db_path


# 가상 내신 과목: (과목, 학점, 영역)
NAESIN_SUBJECTS = {
    (2025, 1): [("공통국어1", 4, "국어"), ("공통수학1", 4, "수학"), ("공통영어1", 4, "영어"), ("한국사1", 3, "한국사"),
                ("통합사회1", 4, "사회탐구"), ("통합과학1", 4, "과학탐구"), ("체육1", 2, None)],
    (2025, 2): [("공통국어2", 4, "국어"), ("공통수학2", 4, "수학"), ("공통영어2", 4, "영어"), ("한국사2", 3, "한국사"),
                ("통합사회2", 4, "사회탐구"), ("통합과학2", 4, "과학탐구"), ("체육2", 2, None)],
    (2026, 1): [("문학", 4, "국어"), ("대수", 4, "수학"), ("영어Ⅰ", 4, "영어"), ("세계사", 3, "사회탐구"),
                ("사회와 문화", 3, "사회탐구"), ("물리학", 3, "과학탐구"), ("화학", 3, "과학탐구"), ("운동과 건강", 2, None)],
    (2026, 2): [("독서와 작문", 4, "국어"), ("미적분Ⅰ", 4, "수학"), ("영어Ⅱ", 4, "영어"), ("세계시민과 지리", 3, "사회탐구"),
                ("생명과학", 3, "과학탐구"), ("지구과학", 3, "과학탐구")],
}


def add_naesin(con, people, seats, rng):
    """가상 내신: 학기마다 지필 1·2회와 학기말(합계). 2026학년도 2학기는 지필 1회(중간)까지만."""
    t = 0
    for (year, sem), subjects in NAESIN_SUBJECTS.items():
        rounds = [1] if (year, sem) == (2026, 2) else [1, 2]
        scores = {}
        for p, person in enumerate(people):
            lv = person["ability"] + person["growth"] * t
            sci = rng.random() < 0.5            # 과학 선택 과목은 둘 중 하나만 듣는다
            for name, cr, area in subjects:
                if name in ("화학", "지구과학") and sci or name in ("물리학", "생명과학") and not sci:
                    continue
                skill = person["skill"].get(area, 0) if area else 0
                rs = [max(0, min(100, round(72 + 13 * (lv + skill) + rng.gauss(0, 7)))) for _ in rounds]
                perf = max(0.4, min(1.0, 0.86 + 0.05 * lv + rng.gauss(0, 0.05)))
                scores[(p, name)] = (rs, round(0.3 * rs[0] + 0.3 * rs[-1] + 40 * perf, 2))
        kinds = [("지필", r) for r in rounds] + ([("학기말", None)] if len(rounds) == 2 else [])
        for kind, rnd in kinds:
            studs = []
            for p, person in enumerate(people):
                g, c, n = seats[(year, p)]
                sc = {}
                for name, cr, area in subjects:
                    if (p, name) in scores:
                        rs, fin = scores[(p, name)]
                        sc[name] = float(rs[rnd - 1]) if kind == "지필" else fin
                studs.append({"class": c, "number": n, "name": person["name"], "row": len(studs) + 6, "scores": sc})
            res = {"meta": {"school_year": year, "semester": sem, "grade": seats[(year, 0)][0], "kind": kind, "round": rnd},
                   "subjects": [{"name": nm, "credits": cr} for nm, cr, _ in subjects], "students": studs, "problems": []}
            rep = store.import_ilram(con, res, f"demo-naesin-{year}-{sem}-{kind}{rnd or ''}.xlsx",
                                     f"demo-naesin-{year}-{sem}-{kind}{rnd}")
            assert not rep["held"], rep["held"][:3]
        t += 2


if __name__ == "__main__":
    print(f"연습용 가상 자료를 만들었습니다: {build()}")
