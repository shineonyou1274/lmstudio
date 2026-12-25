"""농어촌전형 모아 보기. 선생님이 정리한 엑셀(대학교·모집시기·전형유형·선발인원·반영비율·최저 적용여부)을 읽어 둔 것을 보여 준다.

지금 자료는 2027학년도 것이다. 2028은 모집요강이 나오면 같은 모양의 엑셀로 바꾼다:
  python3 rural.py 새파일.xlsx 2028      → admissions/rural.json을 새로 쓴다
최저 기준의 등급 합은 이 엑셀에 없다(적용하는지만 적혀 있다). 지원 자격은 학생마다 다르므로 판단하지 않는다.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

import alumni

FILE = Path(__file__).parent / "admissions" / "rural.json"
E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731
HEAD = {"분류": "group", "대학교": "univ", "지역": "region", "모집시기": "when", "선발인원": "n", "전형유형별전형요소반영비율": "how"}


def _t(v) -> str:
    return re.sub(r"\s+", " ", str(v)).strip() if v is not None else ""


def read_xlsx(path) -> list[dict]:
    """머리줄에서 칸을 찾고 줄마다 전형 하나를 읽는다. '구분' 칸이 둘이라 정원 안팎(내·외)은 값으로 찾는다."""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        h = next((i for i, r in enumerate(rows[:10]) if {"대학교", "모집시기"} <= {_t(c).replace(" ", "") for c in r}), None)
        if h is None:
            continue
        head = [_t(c).replace(" ", "") for c in rows[h]]
        col = {HEAD[c]: i for i, c in enumerate(head) if c in HEAD}
        kind = head.index("전형유형")                       # 유형(수능·교과·종합·실기), 바로 다음 칸이 전형 이름
        low = head.index("최저기준")
        quota = [i for i, c in enumerate(head) if c == "구분"][-1]
        out = []
        for r in rows[h + 1:]:
            if not _t(r[col["univ"]]) or not _t(r[col["when"]]):
                continue
            d = {k: _t(r[i]) for k, i in col.items()}
            d.update(n=int(float(d["n"])) if d["n"] else None, type=_t(r[kind]), name=_t(r[kind + 1]), extra=_t(r[quota]) == "외",
                     min={"1": True, "0": False}.get(_t(r[low]).removesuffix(".0")))
            out.append(d)
        return out
    raise ValueError("'대학교', '모집시기' 칸이 있는 시트를 찾지 못함")


def load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"year": None, "rows": []}


def _when(r):
    return "수시" if r["when"] == "수시" else f"정시 {r['when']}군"


def _min(r):
    if r["when"] != "수시":
        return "<span class='na'>해당 없음</span>"
    return {True: "<b>적용</b>", False: "없음", None: "<span class='na'>적혀 있지 않음</span>"}[r["min"]]


def pane_html(pane: str) -> str:
    """대학 탭 안의 농어촌전형."""
    d = load()
    rows = [r for r in d["rows"] if alumni.pane_of(r["univ"]) == pane]
    if not rows:
        return ""
    many = len({r["univ"] for r in rows}) > 1
    lis = "".join(f"<li><b>{E(_when(r))} · {E(r['type'])}</b> {E(r['univ']) + ' ' if many else ''}{E(r['name'])} · {r['n']}명 · {E(r['how'])}"
                  + (f" · 수능 최저 {_min(r)}" if r["when"] == "수시" else "") + "</li>" for r in rows)
    return (f"<div class='card adm' style='margin-top:12px'><h4>농어촌전형 <span class='pill'>{d['year']}학년도 자료</span></h4>"
            f"<ul style='margin:6px 0 0;padding-left:18px;font-size:13.5px'>{lis}</ul>"
            "<div class='src' style='margin-top:6px'>선생님이 정리한 농어촌전형 엑셀 · 2028 모집요강이 나오면 다시 확인 · 지원 자격은 학생마다 확인</div></div>")


def table_html(picks=()) -> str:
    """대학 비교 카드의 '농어촌' 보기: 모집시기·지역·이름으로 추려 본다. 관심 대학이 맨 위로 온다."""
    d = load()
    if not d["rows"]:
        return "<p class='sub'>농어촌전형 자료가 아직 없습니다.</p>"
    rows = sorted(d["rows"], key=lambda r: alumni.pane_of(r["univ"]) not in picks)
    trs = ""
    for r in rows:
        p = alumni.pane_of(r["univ"])
        kind = f"수시 {r['type']}" if r["when"] == "수시" else "정시"
        trs += (f"<tr data-kind='{E(kind)}' data-region='{E(r['region'])}' data-name='{E(r['univ'])}'{' class=pick' if p in picks else ''}>"
                f"<td class='l'><b>{E(r['univ'])}</b><br><span class='na' style='font-size:11.5px'>{E(r['region'])}</span></td>"
                f"<td>{E(_when(r))}<br>{E(r['type'])}</td><td class='l'>{E(r['name'])}<br><span class='na' style='font-size:11.5px'>{'정원 외' if r['extra'] else '정원 내'}</span></td>"
                f"<td>{r['n']}</td><td class='l'>{E(r['how'])}</td><td>{_min(r)}</td></tr>")
    opt = lambda xs: "".join(f"<option>{E(x)}</option>" for x in xs)  # noqa: E731
    regions = list(dict.fromkeys(r["region"] for r in d["rows"]))
    return (f"<p class='sub' style='margin:2px 0 8px'><b>{d['year']}학년도 자료</b>입니다. 2028도 비슷할 것으로 보고 미리 보는 표이며, 모집요강이 나오면 다시 확인해야 합니다. "
            "2028 시행계획은 <a href='/univ?sec=rural'>대학 자료의 농어촌</a>에서 볼 수 있습니다. 수능 최저는 적용하는지만 적혀 있고 등급 기준은 없습니다. 지원 자격(거주·재학 기간)은 학생마다 확인해 주세요. '(3)'은 1단계에서 모집인원의 3배수를 뽑는다는 뜻입니다.</p>"
            "<div class='rfilter' style='display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px'>"
            "<select data-f='kind' aria-label='모집시기'><option value=''>수시·정시 모두</option>" + opt(["수시 교과", "수시 종합", "수시 실기", "정시"]) + "</select>"
            "<select data-f='region' aria-label='지역'><option value=''>모든 지역</option>" + opt(regions) + "</select>"
            "<input type='search' data-f='name' aria-label='대학 이름' placeholder='대학 이름' style='max-width:170px'><span class='sub' id='rcount' style='align-self:center'></span></div>"
            "<div style='overflow:auto;max-height:560px'><table class='ucmp rural'><tr><th class='l'>대학</th><th>모집</th><th class='l'>전형</th><th>인원</th><th class='l'>반영 비율(%)</th><th>수능 최저</th></tr>"
            + trs + "</table></div><script>(function(){const fs=[...document.querySelectorAll('.rfilter [data-f]')],rs=[...document.querySelectorAll('.rural tr[data-kind]')];"
            "function go(){let n=0;rs.forEach(r=>{const ok=fs.every(f=>!f.value||(f.dataset.f==='name'?r.dataset.name.includes(f.value.trim()):r.dataset[f.dataset.f]===f.value));"
            "r.hidden=!ok;n+=ok;});document.getElementById('rcount').textContent=n+'개 전형';}"
            "fs.forEach(f=>f.addEventListener('input',go));go();})();</script>")


if __name__ == "__main__":
    if len(sys.argv) != 3 or not sys.argv[2].isdigit():
        sys.exit("쓰는 법: python3 rural.py 파일.xlsx 2028")
    got = read_xlsx(sys.argv[1])
    FILE.write_text(json.dumps({"year": int(sys.argv[2]), "source": "선생님이 정리한 농어촌전형 엑셀. 학교 안 참고용.", "rows": got}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{sys.argv[2]}학년도 농어촌전형 {len(got)}개를 저장했습니다.")
