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


def build(db_path=DEMO_DB) -> Path:
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()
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
    con.close()
    return db_path


if __name__ == "__main__":
    print(f"연습용 가상 자료를 만들었습니다: {build()}")
