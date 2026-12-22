"""시험용 '가상 학교생활기록부 학년이력(반별 명렬)' PDF를 만든다. (개발용) 학교·학생·교사는 모두 가상이다.
실행:  python grade_lab/tests/fixtures/make_hakjeok.py
"""
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
CSS = """@page{size:A4 landscape;margin:0}body{margin:0;font-family:'Noto Sans CJK KR','Malgun Gothic',sans-serif}
.page{width:297mm;height:209mm;position:relative;box-sizing:border-box;padding:24mm 12mm;page-break-after:always;overflow:hidden}
table{border-collapse:collapse;width:100%}td{border:1px solid #000;font-size:9pt;padding:3px;text-align:center}
.b{position:absolute;font-size:10pt}"""
# (번호, 이름, [(학년, 반, 번호)])  3번은 학년 중에 반을 옮김, 5번은 전입생
PEOPLE = [(1, "김가상", [(1, 1, 5), (2, 1, 1)]), (2, "이모의", [(1, 2, 7), (2, 1, 2)]), (3, "박연습", [(1, 1, 9), (1, 3, 30), (2, 1, 3)]),
          (4, "김가상", [(1, 2, 8), (2, 1, 4)]), (5, "최전입", [(2, 1, 5)])]
HEAD = ("<tr><td rowspan=2>번 호</td><td rowspan=2>성 명</td><td colspan=4>학 년 이 력</td></tr>"
        "<tr><td>학 년</td><td>반</td><td>번 호</td><td>담임성명</td></tr>")


def table(parts):
    out = "<table>" + HEAD
    for num, name, rows in parts:
        for i, (g, c, n) in enumerate(rows):
            out += "<tr>" + (f"<td rowspan={len(rows)}>{num}</td><td rowspan={len(rows)}>{name}</td>" if i == 0 else "")
            out += f"<td>{g}</td><td>{c}</td><td>{n}</td><td>담임{g}{c}</td></tr>"
    return out + "</table>"


def bold(x, y, text):          # 나이스처럼 굵은 글자를 같은 자리에 두 번 찍는다
    return f"<div class=b style='left:{x}mm;top:{y}mm'>{text}</div>" * 2


# 3번 학생이 쪽을 넘어간다: 번호·이름이 다음 쪽에 다시 적힌다
p3 = PEOPLE[2]
one = bold(250, 6, "2026.12.22.") + bold(110, 10, "학교생활기록부 학년이력") + bold(14, 16, "2학년 1반") + bold(240, 16, "사용자명 : 가상교사") + table(PEOPLE[:2] + [(3, p3[1], p3[2][:2])])
two = table([(3, p3[1], p3[2][2:])] + PEOPLE[3:])
src, pdf = HERE / "hakjeok.html", HERE / "hakjeok_sample.pdf"
src.write_text(f"<!doctype html><meta charset=utf-8><style>{CSS}</style><div class=page>{one}</div><div class=page>{two}</div>", encoding="utf-8")
subprocess.run(["node", str(HERE / "html2pdf.js"), str(src), str(pdf)], check=True)
src.unlink()
print("만듦:", pdf)
