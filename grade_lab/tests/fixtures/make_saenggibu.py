"""시험용 '가상 학교생활기록부' PDF를 만든다. (개발용. 선생님 PC에서는 쓰지 않는다)

나이스 학생부의 칸 배치(쪽마다 아래쪽 반·번호·성명 표, 1쪽 학년·반·번호 표, 교과학습발달상황의 [N학년] 표,
다음 쪽으로 이어지는 표, 체육·예술 / 교양 표, 그 사이의 세부능력 및 특기사항)를 흉내 낸 HTML을 만들고
브라우저(Playwright, node)로 PDF로 바꾼다. 학교·학생·점수·글은 모두 가상이다.
PDF와 함께 '정답 값'(saenggibu_sample.truth.json)을 저장한다.

실행:  python grade_lab/tests/fixtures/make_saenggibu.py
"""
from __future__ import annotations

import html
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
E = html.escape
SCHOOL = "가상고등학교"
PRINTED = "2026년 12월 10일"

CSS = """@page{size:A4;margin:0}body{margin:0;font-family:'Noto Sans CJK KR','Malgun Gothic',sans-serif}
.page{width:210mm;height:297mm;position:relative;box-sizing:border-box;padding:12mm 12mm 30mm;page-break-after:always;overflow:hidden}
h1{font-size:15pt;text-align:center}h2{font-size:11pt;margin:10px 0 4px}h3{font-size:10pt;margin:6px 0 4px}
table{border-collapse:collapse;width:100%;margin:4px 0 8px}td,th{border:1px solid #000;font-size:8pt;padding:2px 3px;text-align:center}
.foot{position:absolute;left:12mm;right:12mm;bottom:10mm;width:auto}.l{text-align:left}"""


def table(rows, head=None, title=None, ncol=None):
    out = "<table>"
    if title:
        out += f"<tr><td class='l' colspan='{ncol}'>{E(title)}</td></tr>"
    if head:
        out += "<tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>"
    for r in rows:
        out += "<tr>" + "".join(f"<td>{E(str(c)) if c is not None else ''}</td>" for c in r) + "</tr>"
    return out + "</table>"


MAIN_HEAD = ["학기", "교과", "과목", "학점", "원점수/<br>과목평균", "성취도", "성취도별 분포비율", "석차<br>등급", "수강<br>자수", "비고"]
PE_HEAD = ["학기", "교과", "과목", "학점", "성취도", "비고"]
LIB_HEAD = ["학기", "교과", "과목", "학점", "이수여부", "비고"]


def main_row(sem, area, subj, cr, raw, avg, ach, rank, n, show_sem=True):
    return [sem if show_sem else "", area, subj, cr, f"{raw}/{avg}", ach, "A(30.1) B(25.0) C(20.2)<br>D(14.7) E(10.0)",
            rank, n, ""]


def footer(page, total, c, n, name):
    return ("<table class='foot'><tr>" + "".join(f"<td>{E(str(x))}</td>" for x in
            [SCHOOL, PRINTED, page, "/", total, "반", c, "번호", n, "성명", name]) + "</tr></table>")


def main_table_html(rows):
    """rows: truth 행 목록 → 표 칸. 학기는 바뀔 때만 적는다(나이스처럼)."""
    out, last = [], None
    for r in rows:
        cells = [r["semester"] if r["semester"] != last else "", r["area"], r["subject"], r["credits"],
                 f"{r['raw']:g}/{r['avg']:g}", r["achievement"], "A(30.1) B(25.0) C(20.2) D(14.7) E(10.0)",
                 r["rank_grade"], r["takers"], ""]
        out.append(cells)
        last = r["semester"]
    return out


def R(g, sem, area, subj, cr, raw, avg, ach, rank, n):
    return {"grade": g, "semester": sem, "kind": "일반", "area": area, "subject": subj, "credits": cr, "raw": raw,
            "avg": avg, "std": None, "achievement": ach, "rank_grade": rank, "takers": n}


def P(g, sem, area, subj, cr, ach, kind="체육예술"):
    return {"grade": g, "semester": sem, "kind": kind, "area": area, "subject": subj, "credits": cr, "raw": None,
            "avg": None, "std": None, "achievement": ach, "rank_grade": None, "takers": None}


def student_a():
    """2학년 3반 7번. 1학년 1·2학기, 2학년 1학기. 표가 쪽을 넘어간다."""
    g1s1 = [R(1, 1, "국어", "공통국어1", 4, 91, 70.2, "A", 1, 252), R(1, 1, "수학", "공통수학1", 4, 84, 61.5, "B", 2, 252),
            R(1, 1, "영어", "공통영어1", 4, 95, 68.0, "A", 1, 252), R(1, 1, "사회(역사/도덕포함)", "한국사1", 3, 88, 72.3, "B", 2, 252),
            R(1, 1, "사회(역사/도덕포함)", "통합사회1", 4, 79, 66.1, "C", 3, 252), R(1, 1, "과학", "통합과학1", 4, 93, 64.9, "A", 1, 252)]
    g1s2 = [R(1, 2, "국어", "공통국어2", 4, 89, 69.0, "B", 2, 250), R(1, 2, "수학", "공통수학2", 4, 76, 58.2, "C", 3, 250),
            R(1, 2, "영어", "공통영어2", 4, 97, 70.4, "A", 1, 250), R(1, 2, "기술·가정/정보", "인공지능 기초", 2, 100, 81.0, "A", 1, 250)]
    g1pe = [P(1, 1, "과학", "과학탐구실험1", 1, "A"), P(1, 1, "체육", "체육1", 2, "A"), P(1, 2, "예술", "미술", 2, "B")]
    g1lib = [P(1, 2, "교양", "진로와 직업", 2, "P", "교양")]
    g2s1 = [R(2, 1, "국어", "문학", 4, 87, 66.4, "B", 2, 248), R(2, 1, "수학", "대수", 4, 81, 55.0, "B", 2, 248),
            R(2, 1, "영어", "영어Ⅰ", 4, 92, 67.3, "A", 1, 248), R(2, 1, "과학", "물리학", 3, 74, 59.9, "C", 3, 120),
            R(2, 1, "과학", "화학", 3, 90, 62.0, "A", 1, 131)]
    g2pe = [P(2, 1, "체육", "운동과 건강", 2, "A")]
    who = (2, 3, 7, "김가상")
    pages = []
    p1 = ("<h1>학 교 생 활 기 록 부</h1><h2>1. 인적·학적사항</h2>"
          + table([["성명 : 김가상", "성별 : 남"]])
          + table([["2025년 03월 04일 가상고등학교 제1학년 입학"]], head=["학적사항"])
          + "<table><tr><td colspan='5'>졸업대장번호</td></tr><tr><th>구분<br>학년</th><th>학과</th><th>반</th><th>번호</th><th>담임성명</th></tr>"
          + "<tr><td>1</td><td></td><td>5</td><td>11</td><td>박담임</td></tr><tr><td>2</td><td></td><td>3</td><td>7</td><td>이담임</td></tr></table>"
          + "<h2>2. 출결상황</h2>" + table([[1, 190, 0, 0]], head=["학년", "수업일수", "결석", "지각"]))
    p2 = ("<h2>6. 창의적 체험활동상황</h2>"
          + table([[1, "자율·자치활동", 30, "가상 활동 기록 문장입니다. 이 글은 읽지 않아야 합니다."]], head=["학년", "영역", "시간", "특기사항"])
          + "<h2>7. 교과학습발달상황</h2><h3>[1학년]</h3>"
          + table(main_table_html(g1s1), head=MAIN_HEAD))
    p3 = (table(main_table_html(g1s2) + [["이수학점 합계", "", "", 37, "", "", "", "", "", ""]], head=MAIN_HEAD)
          + table([["(공통국어1) 가상 세부능력 및 특기사항 문장. 읽지 않아야 함."]], head=["과 목 세부능력 및 특기사항"])
          + table([[r["semester"], r["area"], r["subject"], r["credits"], r["achievement"], ""] for r in g1pe]
                  + [["이수학점 합계", "", "", 5, "", ""]], head=PE_HEAD, title="<체육·예술 / 과학탐구실험>", ncol=6)
          + table([[2, "교양", "진로와 직업", 2, "P", ""], ["이수학점 합계", "", "", 2, "", ""]], head=LIB_HEAD,
                  title="<교양교과>", ncol=6))
    p4 = ("<h3>[2학년]</h3>" + table(main_table_html(g2s1[:3]), head=MAIN_HEAD))
    cont = main_table_html(g2s1[3:])
    cont[0][0] = ""                      # 다음 쪽으로 이어진 표: 머리줄 없이, 학기 칸도 비어 있다
    p5 = (table(cont + [["이수학점 합계", "", "", 18, "", "", "", "", "", ""]])
          + table([[1, "체육", "운동과 건강", 2, "A", ""], ["이수학점 합계", "", "", 2, "", ""]], head=PE_HEAD,
                  title="<체육·예술 / 과학탐구실험>", ncol=6)
          + "<h2>8. 독서활동상황</h2>" + table([[1, "공통", "가상 도서 (가상 저자)"]], head=["학년", "과목", "독서 활동"]))
    pages = [p1, p2, p3, p4, p5]
    truth = {"name": who[3], "class": who[1], "number": who[2], "school_year": 2026, "cur_grade": 2,
             "history": [{"grade": 1, "class": 5, "number": 11}, {"grade": 2, "class": 3, "number": 7}],
             "rows": g1s1 + g1s2 + g1pe + g1lib + g2s1 + g2pe}
    return pages, who, truth


def student_b(broken=False):
    """2학년 3반 8번. 1학년 1학기만. broken이면 이수학점 합계를 일부러 틀리게 적는다."""
    rows = [R(1, 1, "국어", "공통국어1", 4, 70, 70.2, "C", 3, 252), R(1, 1, "수학", "공통수학1", 4, 66, 61.5, "D", 4, 252)]
    p1 = ("<h1>학 교 생 활 기 록 부</h1><h2>1. 인적·학적사항</h2>"
          + "<table><tr><td colspan='5'>졸업대장번호</td></tr><tr><th>구분<br>학년</th><th>학과</th><th>반</th><th>번호</th><th>담임성명</th></tr>"
          + "<tr><td>1</td><td></td><td>2</td><td>4</td><td>최담임</td></tr><tr><td>2</td><td></td><td>3</td><td>8</td><td>이담임</td></tr></table>")
    p2 = ("<h2>7. 교과학습발달상황</h2><h3>[1학년]</h3>"
          + table(main_table_html(rows) + [["이수학점 합계", "", "", 9 if broken else 8, "", "", "", "", "", ""]], head=MAIN_HEAD))
    truth = {"name": "이가상", "class": 3, "number": 8, "school_year": 2026, "cur_grade": 2,
             "history": [{"grade": 1, "class": 2, "number": 4}, {"grade": 2, "class": 3, "number": 8}], "rows": rows}
    return [p1, p2], (2, 3, 8, "이가상"), truth


def build(name, students):
    body = ""
    for pages, (g, c, n, nm), _ in students:
        for i, p in enumerate(pages, start=1):
            body += f"<div class='page'>{p}{footer(i, len(pages), c, n, nm)}</div>"
    src = HERE / f"{name}.html"
    src.write_text(f"<!doctype html><meta charset='utf-8'><style>{CSS}</style>{body}", encoding="utf-8")
    pdf = HERE / f"{name}.pdf"
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage();"
          f"await p.goto('file://{src.resolve()}');await p.pdf({{path:'{pdf.resolve()}',format:'A4',printBackground:true,preferCSSPageSize:true}});await b.close();}})()")
    subprocess.run(["node", "-e", js], check=True)
    src.unlink()
    (HERE / f"{name}.truth.json").write_text(json.dumps({"students": [t for _, _, t in students]}, ensure_ascii=False, indent=1),
                                             encoding="utf-8")


if __name__ == "__main__":
    build("saenggibu_sample", [student_a(), student_b()])
    build("saenggibu_broken", [student_b(broken=True)])
    print("만듦:", HERE / "saenggibu_sample.pdf", HERE / "saenggibu_broken.pdf")
