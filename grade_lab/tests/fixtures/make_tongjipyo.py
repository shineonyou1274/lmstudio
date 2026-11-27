"""시험용 '가상 성적통지표' PDF를 만든다. (개발용. 선생님 PC에서는 쓰지 않는다)

실제 전국연합학력평가 학생용 성적통지표의 칸 배치를 흉내 낸 HTML을 만들고,
브라우저(Playwright, node)로 PDF로 바꾼다. 학교·학생·점수는 모두 가상이다.
PDF와 함께 '정답 값'(truth.json)을 저장해, 읽기 프로그램이 하나도 틀리지 않는지 대조한다.

실행:  python grade_lab/tests/fixtures/make_tongjipyo.py
결과:  grade_lab/tests/fixtures/tongjipyo_sample.pdf, tongjipyo_sample.truth.json
       grade_lab/tests/fixtures/tongjipyo_broken.pdf, tongjipyo_broken.truth.json (일부러 틀린 값을 넣은 것)
"""
from __future__ import annotations

import html
import json
import random
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
N_ITEMS = {"국어": 45, "수학": 30, "영어": 45, "한국사": 20, "사회탐구": 25, "과학탐구": 25}
MAX = {"국어": 100, "수학": 100, "영어": 100, "한국사": 50, "사회": 50, "과학": 50}

# 가상 배점 (합계가 만점이 되도록)
POINTS = {
    "국어": [3 if i in {5, 9, 14, 19, 24, 29, 33, 38, 41, 44} else 2 for i in range(1, 46)],
    "수학": [2] * 4 + [3] * 12 + [4] * 14,
    "영어": [3 if i in {12, 16, 21, 29, 32, 33, 34, 37, 39, 42} else 2 for i in range(1, 46)],
    "한국사": [2] * 10 + [3] * 10,
    "사회탐구": [2] * 25,
    "과학탐구": [2] * 25,
}
# 가상 세부영역: (이름, 문항 번호들). 이름은 실제 통지표 표기를 따른다.
SUBAREAS = {
    "국어": [("어휘·개념", [1]), ("사실적\n이해", list(range(2, 23))), ("추론적\n이해", list(range(23, 33))),
            ("비판적\n이해", [33, 34, 35, 36]), ("적용·창의", list(range(37, 46)))],
    "수학": [("계산", [1, 2]), ("이해", list(range(3, 17))), ("추론", list(range(17, 23))), ("문제해결", list(range(23, 31)))],
    "영어": [("듣기", list(range(1, 18))), ("말하기", []),
            ("읽기", [18, 19, 20, 22, 23, 24, 25, 26, 27, 28, 30, 31, 32, 41, 42, 43, 44, 45]),
            ("쓰기", [21, 29, 33, 34, 35, 36, 37, 38, 39, 40])],
}
EN_CUTS = [90, 80, 70, 60, 50, 40, 30, 20]
HIST_CUTS = [40, 35, 30, 25, 20, 15, 10, 5]


def cut_grade(raw, cuts):
    return next((i + 1 for i, c in enumerate(cuts) if raw >= c), 9)


def band(rate):
    return next((b for c, b in ((80, "A"), (60, "B"), (40, "C"), (20, "D")) if rate >= c), "E")


def make_exam(rng):
    """회차 공통: 정답, 문항 정답률 구간."""
    exam = {}
    for subj, n in N_ITEMS.items():
        keys, bands, rates = [], [], []
        for i in range(n):
            if subj == "수학" and i >= 21:
                keys.append(str(rng.randint(1, 9) if i < 24 else rng.randint(1, 999)))  # 22~24번은 한 자리 답
            else:
                keys.append(str(rng.randint(1, 5)))
            r = max(5, min(95, rng.gauss(55, 22)))
            rates.append(r)
            bands.append(band(r))
        exam[subj] = {"keys": keys, "bands": bands, "rates": rates}
    return exam


def fmt_subjective(v: str) -> str:
    """주관식 답 표기: 세 자리, 비어 있는 자리는 B (예: 20 → B20, 9 → BB9)."""
    return v.rjust(3, "B")


def make_student(rng, exam, idx, total, n_class, n_school, ability=None, skill=None, student=None,
                 slip=0.0, hard_drop=0.0):
    """ability·skill(과목별 보정)·student(학년·반·번호·이름)를 주면 그대로 쓴다(누적 가상 자료용).
    slip: 쉬운 문항(전국 정답률 60% 이상)을 알고도 틀릴 확률, hard_drop: 어려운 문항(40% 미만)에서 더 틀릴 확률."""
    if ability is None:
        ability = rng.gauss(0, 1)
    skill = skill or {}
    items, raw = {}, {}
    for subj, n in N_ITEMS.items():
        rows = []
        for i in range(n):
            rate = exam[subj]["rates"][i] / 100
            p = max(0.03, min(0.98, rate + (ability + skill.get(subj, 0)) * 0.18))
            if rate >= 0.6:
                p *= 1 - slip
            elif rate < 0.4:
                p *= 1 - hard_drop
            key = exam[subj]["keys"][i]
            subjective = subj == "수학" and i >= 21
            if rng.random() < 0.015 and not subjective:
                ans = rng.choice(["7", "8"])           # 무표기·중복표기
            elif rng.random() < p:
                ans = key
            elif subjective:
                ans = str(rng.randint(1, 999)) if rng.random() < 0.85 else ""
            else:
                ans = rng.choice([c for c in "12345" if c != key])
            ok = ans == key
            if subjective:
                key_s, ans_s = fmt_subjective(key), (fmt_subjective(ans) if ans else "BBB")
                if ok and len(key) < 3 and rng.random() < 0.7:
                    ans_s = "B" * (2 - len(key)) + "0" + key   # 실제 통지표처럼 앞자리에 0을 표시한 답(B03 = 3)
            else:
                key_s, ans_s = key, ans
            rows.append({"no": i + 1, "answer": ans_s, "key": key_s, "ok": ok, "band": exam[subj]["bands"][i]})
        items[subj] = rows
        raw[subj] = sum(p for p, r in zip(POINTS[subj], rows) if r["ok"])

    def rel(subj_raw, mx):
        pct = round(min(99.99, max(0.01, 100 * subj_raw / mx * 0.95 + rng.gauss(0, 2))), 2)
        std = round(100 + (pct - 50) * 0.9)
        grade = next(g for g, c in enumerate([96, 89, 77, 60, 40, 23, 11, 4, -1], 1) if pct >= c)
        return pct, std, grade

    areas = {}
    for subj, key in (("국어", "국어"), ("수학", "수학")):
        pct, std, grade = rel(raw[key], 100)
        areas[subj] = {"max": 100, "raw": raw[key], "std_range": "0~200", "std": std,
                       "class_rank": f"{rng.randint(1, n_class)}/{n_class}",
                       "school_rank": f"{rng.randint(1, n_school)}/{n_school}",
                       "percentile": pct, "grade": grade, "takers": 300000 + rng.randint(0, 9999)}
    areas["영어"] = {"max": 100, "raw": raw["영어"], "grade": cut_grade(raw["영어"], EN_CUTS), "takers": 300542}
    areas["한국사"] = {"max": 50, "raw": raw["한국사"], "grade": cut_grade(raw["한국사"], HIST_CUTS), "takers": 299592}
    for subj, key in (("사회", "사회탐구"), ("과학", "과학탐구")):
        pct, std, grade = rel(raw[key], 50)
        areas[subj] = {"max": 50, "raw": float(raw[key]), "std_range": "0~100", "std": round(std / 2),
                       "class_rank": f"{rng.randint(1, n_class)}/{n_class}",
                       "school_rank": f"{rng.randint(1, n_school)}/{n_school}",
                       "percentile": pct, "grade": grade, "takers": 297895}

    subareas = {}
    for subj, parts in SUBAREAS.items():
        rows = []
        for name, nos in parts:
            if not nos:
                rows.append({"name": name.replace("\n", ""), "max": None, "got": None, "national": None})
                continue
            mx = sum(POINTS[subj][n - 1] for n in nos)
            got = sum(POINTS[subj][n - 1] for n in nos if items[subj][n - 1]["ok"])
            rows.append({"name": name.replace("\n", ""), "max": mx, "got": got,
                         "national": round(mx * rng.uniform(0.4, 0.8), 2), "_label": name})
        subareas[subj] = rows

    supplement = {}
    for subj in ("국어", "수학", "영어", "한국사", "사회탐구", "과학탐구"):
        wrong = [r for r in items[subj] if not r["ok"]]
        wrong.sort(key=lambda r: ("ABCDE".index(r["band"]), r["no"]))
        supplement[subj] = [r["no"] for r in wrong[:5]]

    return {
        "student": student or {"grade": 2, "class": 1, "number": idx, "name": f"가상학생{idx:02d}"},
        "areas": areas, "subareas": subareas, "supplement": supplement, "items": items,
        "inquiry_names": {"사회탐구": "통합사회", "과학탐구": "통합과학"},
        "page": {"index": idx, "total": total},
    }


# ---------- HTML ----------

CSS = """
@page{size:A4 landscape;margin:6mm}
body{font-family:'WenQuanYi Zen Hei',sans-serif;font-size:7.2px;margin:0;color:#000}
table{border-collapse:collapse;width:100%}
td,th{border:0.6px solid #555;text-align:center;padding:1px 1px;font-weight:normal;line-height:1.15}
.t{font-size:12px;font-weight:bold}
.g{background:#eee}
.small{font-size:6px}
.lab{font-size:6.3px}
"""


def esc(v):
    return html.escape("" if v is None else str(v))


def num(v, d=None):
    if v is None:
        return "-"
    if d is not None:
        return f"{v:.{d}f}"
    return str(v)


def spaced(s):
    return " ".join(s)


def page_html(ex, st):
    s = st["student"]
    a = st["areas"]
    out = []
    out.append(f"""<table><tr><td rowspan=2 class=t style="width:30%">{ex['year']}학년도 {ex['month']}월 &nbsp;고{ex['grade']} 전국연합학력평가<br>{spaced('성적통지표')} ( {spaced('학생용')} )</td>
<td class=g style="width:26%">{spaced('학교명')}</td><td class=g>{spaced('학년')}</td><td class=g>{spaced('반')}</td><td class=g>{spaced('번호')}</td><td class=g>{spaced('성명')}</td><td class=g>{spaced('실시일')}</td></tr>
<tr><td>{esc(ex['school'])}</td><td>{s['grade']}</td><td>{s['class']}</td><td>{s['number']}</td><td>{esc(s['name'])}</td><td>{ex['date_text']}</td></tr></table>""")
    dist = "".join(f"<td class=small>{12000 + 1000 * g}<br>({4.1 + g:.2f})</td>" for g in range(9))
    out.append(f"""<table style="margin-top:2px"><tr><td rowspan=2 colspan=2 class=g>{spaced('영역')}</td><td colspan=2 class=g>원점수</td><td colspan=2 class=g>표준점수</td>
<td colspan=4 class=g>표준점수에 의한 석차/백분위/등급</td><td rowspan=2 class=g>응시자수</td><td colspan=9 class=g>해당등급 전국 인원수[해당등급 전국 인원 비율(%)]</td></tr>
<tr><td class=g>배점</td><td class=g>득점</td><td class=g>범위</td><td class=g>득점</td><td class=g>학급석차</td><td class=g>학교석차</td><td class=g>전국백분위</td><td class=g>등급</td>
{''.join(f'<td class=g>{g}등급</td>' for g in range(1, 10))}</tr>""")

    def rel_row(label, key, first_col):
        r = a[key]
        return (f"<tr>{first_col}<td>{r['max']}</td><td>{num(r['raw'], 1 if isinstance(r['raw'], float) else None)}</td><td>{r['std_range']}</td><td>{r['std']}</td>"
                f"<td>{r['class_rank']}</td><td>{r['school_rank']}</td><td>{r['percentile']:.2f}</td><td>{r['grade']}</td><td>{r['takers']}</td>{dist}</tr>")

    def abs_row(label, key):
        r = a[key]
        return (f"<tr><td colspan=2>{spaced(label)}</td><td>{r['max']}</td><td>{r['raw']}</td>"
                f"<td colspan=6 style='text-align:right'>원점수에 의한 등급 ( {r['grade']} )</td><td>{r['takers']}</td>{dist}</tr>")

    out.append(rel_row("국어", "국어", f"<td colspan=2>{spaced('국어')}</td>"))
    out.append(rel_row("수학", "수학", f"<td colspan=2>{spaced('수학')}</td>"))
    out.append(abs_row("영어", "영어"))
    out.append(abs_row("한국사", "한국사"))
    out.append(rel_row("사회", "사회", f"<td rowspan=2>{spaced('탐구')}</td><td>사회</td>"))
    out.append(rel_row("과학", "과학", "<td>과학</td>"))
    out.append(f"<tr><td colspan=2 class=small>제2외국어<br>/한문</td><td>-</td><td>50</td><td>-</td>"
               f"<td colspan=6 style='text-align:right'>원점수에 의한 등급 ( - )</td><td>-</td>{''.join('<td>-<br>(-)</td>' for _ in range(9))}</tr></table>")

    # 세부영역 + 보충학습 + 기타 참고 자료
    sa = st["subareas"]
    sup = st["supplement"]
    sup_rows = [("국 어", "국어"), ("수 학", "수학"), ("영 어", "영어"), ("한국사", "한국사"), ("사회탐구", "사회탐구"), ("과학탐구", "과학탐구")]
    rows = []
    for i in range(6):
        cells = []
        for subj in ("국어", "수학", "영어"):
            if i < len(sa[subj]):
                r = sa[subj][i]
                lab = r.get("_label", r["name"]).replace("\n", "<br>")
                cells.append(f"<td class=lab>{lab}</td><td>{num(r['max'])}</td><td>{num(r['got'])}</td><td>{num(r['national'], 2) if r['national'] is not None else '-'}</td>")
            else:
                cells.append("<td></td><td></td><td></td><td></td>")
        lab, key = sup_rows[i]
        cells.append(f"<td>{lab}</td><td>{','.join(map(str, sup[key])) or '-'}</td><td>-</td>")
        ref = ["<td colspan=2>국어+수학</td><td>84.40</td><td>303325</td>", "<td colspan=2>국어+사회·과학탐구</td><td>88.09</td><td>296082</td>",
               "<td colspan=2>수학+사회·과학탐구</td><td>86.04</td><td>296431</td>", "<td colspan=2>국어+수학+사회·과학탐구</td><td>86.70</td><td>295857</td>",
               "<td rowspan=2>사회·과학탐구</td><td>우수 탐구</td><td>81.87</td><td>297895</td>", "<td>합산</td><td>88.64</td><td>297895</td>"][i]
        cells.append(ref)
        rows.append("<tr>" + "".join(cells) + "</tr>")
    out.append(f"""<table style="margin-top:2px"><tr><td colspan=4 class=g>{spaced('국어영역')}</td><td colspan=4 class=g>{spaced('수학영역')}</td><td colspan=4 class=g>{spaced('영어영역')}</td>
<td colspan=2 class=g>보충학습이 필요한 문항 번호</td><td class=g>오류코드</td><td colspan=4 class=g>{spaced('기타참고자료')}</td></tr>
<tr>{'<td class=g>세 부 영 역</td><td class=g>배 점</td><td class=g>득 점</td><td class=g>전국평균</td>' * 3}<td class=g colspan=3></td><td class=g colspan=2>산출자료</td><td class=g>백분위</td><td class=g>인원수</td></tr>
{''.join(rows)}</table>""")

    # 문항 표 (국어·수학·영어·한국사)
    it = st["items"]
    head = "".join(f"<td class=g>{n}</td>" for n in range(1, 46))
    g = [f"<table style='margin-top:2px'><tr><td colspan=2 class=g>영역＼문항</td>{head}</tr>"]
    for subj, label in (("국어", "국어"), ("수학", "수학"), ("영어", "영어"), ("한국사", "한국사")):
        rows = it[subj]
        for k, (rl, field) in enumerate((("답안", "answer"), ("정답", "key"), ("채점결과", "ok"), ("정답률", "band"))):
            def cell(r):
                v = r[field]
                if field == "ok":
                    v = "O" if v else "X"
                return f"<td>{esc(v)}</td>"
            first = f"<td rowspan=4>{spaced(label) if len(label) == 2 else label}</td>" if k == 0 else ""
            if subj == "수학":
                obj = "".join(cell(r) for r in rows[:21])
                subj_cells = ""
                for r in rows[21:]:
                    if k == 0:
                        subj_cells += f"<td rowspan=4>{r['no']}</td>"
                    subj_cells += f"<td colspan=2>{cell(r)[4:-5]}</td>"
                tr = f"<tr>{first}<td class=small>{rl}</td>{obj}{subj_cells}</tr>"
            else:
                body = "".join(cell(r) for r in rows) + "<td></td>" * (45 - len(rows))
                tr = f"<tr>{first}<td class=small>{rl}</td>{body}</tr>"
            g.append(tr)
    g.append("</table>")
    out.append("".join(g))

    # 탐구
    head = "".join(f"<td class=g>{n}</td>" for n in range(1, 26)) * 2
    t = [f"<table style='margin-top:2px'><tr><td colspan=2 class=g>영역＼문항</td>{head}</tr>",
         f"<tr><td rowspan=5>{spaced('탐구')}</td><td class=small>과목명</td><td colspan=25>{st['inquiry_names']['사회탐구']}</td><td colspan=25>{st['inquiry_names']['과학탐구']}</td></tr>"]
    for rl, field in (("답안", "answer"), ("정답", "key"), ("채점결과", "ok"), ("정답률", "band")):
        cells = ""
        for subj in ("사회탐구", "과학탐구"):
            for r in it[subj]:
                v = ("O" if r["ok"] else "X") if field == "ok" else r[field]
                cells += f"<td>{esc(v)}</td>"
        t.append(f"<tr><td class=small>{rl}</td>{cells}</tr>")
    t.append("<tr><td rowspan=4 class=small>제2외국어<br>/한문<br>(-)</td><td class=small>답안</td>" + "<td></td>" * 50 + "</tr>")
    for rl in ("정답", "채점결과", "정답률"):
        t.append(f"<tr><td class=small>{rl}</td>" + "<td></td>" * 50 + "</tr>")
    t.append("</table>")
    out.append("".join(t))
    out.append(f"""<div class=small style="margin-top:2px">※ 영어,한국사,제2외국어/한문 영역은 원점수와 원점수에 의한 등급만 제공함 &nbsp; ※ 답안(7/B:무표기, 8/D:중복표기), 채점결과(O:정답, X:오답), 정답률(A:80%이상, B:60%이상 80%미만, C:40%이상 60%미만, D:20%이상 40%미만, E:20%미만)</div>
<div class=small style="display:flex;justify-content:space-between"><span>2026-11-05 11:18:22</span><span>총 {st['page']['total']}명 중 {st['page']['index']}번째</span></div>""")
    return "<div style='page-break-after:always'>" + "".join(out) + "</div>"


def strip_private(st):
    """정답 값 파일에는 화면용 보조 키(_label)를 빼고 저장한다."""
    st = json.loads(json.dumps(st))
    for rows in st["subareas"].values():
        for r in rows:
            r.pop("_label", None)
    return st


def build(name: str, seed: int, n: int, corrupt: bool = False):
    rng = random.Random(seed)
    ex = {"year": 2026, "month": 10, "grade": 2, "school": "가상고등학교", "date": "2026-10-20", "date_text": "2026. 10. 20."}
    exam = make_exam(rng)
    students = [make_student(rng, exam, i, n, n, n * 4) for i in range(1, n + 1)]
    if corrupt:
        # 2번 학생: 영어 원점수를 4점 높게 적는다 → 세부영역 합·등급과 안 맞아야 함
        students[1]["areas"]["영어"]["raw"] += 4
        # 3번 학생: 국어 7번 채점결과를 뒤집는다 → 답안·정답과 안 맞아야 함
        r = students[2]["items"]["국어"][6]
        r["ok"] = not r["ok"]
    body = "".join(page_html(ex, st) for st in students)
    page = f"<!doctype html><html lang=ko><head><meta charset=utf-8><style>{CSS}</style></head><body>{body}</body></html>"
    html_path = HERE / f"{name}.html"
    html_path.write_text(page, encoding="utf-8")
    pdf_path = HERE / f"{name}.pdf"
    subprocess.run(["node", str(HERE / "html2pdf.js"), str(html_path), str(pdf_path)], check=True)
    html_path.unlink()
    truth = {"exam": {k: ex[k] for k in ("year", "month", "grade", "school", "date")},
             "students": [strip_private(s) for s in students]}
    (HERE / f"{name}.truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    return pdf_path


if __name__ == "__main__":
    print(build("tongjipyo_sample", 20261020, 6))
    print(build("tongjipyo_broken", 7, 4, corrupt=True))
