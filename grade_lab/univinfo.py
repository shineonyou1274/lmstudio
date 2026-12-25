"""대학별 알아 두기: 캠퍼스·분교, 복수전공·다전공, 교직 이수, 계약학과·기업 연계, 자율전공·무전공.

자료는 admissions/univ_info.json 한 곳에만 둔다. 확인한 것만 넣고, 비어 있으면 화면에 '조사 중'으로 보인다.
  {"updated": "2026-12-25", "rows": [{"univ": "○○대", "kind": "campus", "what": "제목", "text": "설명",
                                      "tag": "분교", "year": "2028", "src": "출처(문서 이름·쪽)", "pane": "○○대"}]}
  꼭 있어야 하는 칸: univ, kind(아래 KINDS의 앞 이름), what, text, src. 나머지는 없어도 된다.
  pane: 어느 대학 탭에 보일지. 분교는 이름만으로 본교 탭에 잇지 않으므로(합격선이 다르다) 본교 탭에 함께 보이려면 적는다.
넣은 뒤 확인: python3 univinfo.py   (빠진 칸과 모르는 갈래를 알려 준다)
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import alumni

FILE = Path(__file__).parent / "admissions" / "univ_info.json"
E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731
KINDS = {"campus": "캠퍼스·분교", "double": "복수전공·다전공", "teacher": "교직 이수", "contract": "계약학과·기업 연계", "open": "자율전공·무전공"}
NEED = ("univ", "kind", "what", "text", "src")


def problems(rows) -> list[str]:
    """출처나 필요한 칸이 빠진 줄. 한 줄이라도 있으면 시험이 떨어진다(근거 없는 내용을 화면에 내지 않으려고)."""
    out = []
    for i, r in enumerate(rows, 1):
        miss = [k for k in NEED if not str(r.get(k) or "").strip()]
        if miss:
            out.append(f"{i}번째 줄({r.get('univ') or '대학 이름 없음'}): 빠진 칸 {', '.join(miss)}")
        elif r["kind"] not in KINDS:
            out.append(f"{i}번째 줄({r['univ']}): 모르는 갈래 {r['kind']}")
    return out


def load() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"updated": None, "rows": []}
    d["rows"] = [r for r in d["rows"] if not problems([r])]
    return d


def pane(r) -> str | None:
    return r.get("pane") or alumni.pane_of(r["univ"])


def _tag(r):
    return f" <span class='pill'>{E(r['tag'])}</span>" if r.get("tag") else ""


def _src(r):
    return f"출처: {E(r['src'])}" + (f" · {E(r['year'])}학년도" if r.get("year") else "")


def pane_html(u: str) -> str:
    """대학 탭 안의 '알아 두기'. 자료가 있는 갈래만 펼치고, 나머지는 조사 중이라고 한 줄로 밝힌다."""
    rows = [r for r in load()["rows"] if pane(r) == u]
    wait = [t for k, t in KINDS.items() if not any(r["kind"] == k for r in rows)]
    body = ""
    for k, t in KINDS.items():
        xs = [r for r in rows if r["kind"] == k]
        if xs:
            body += (f"<div style='margin-top:10px;font-size:13.5px'><b>{t}</b></div><ul style='margin:4px 0 0;padding-left:18px;font-size:13.5px'>"
                     + "".join(f"<li><b>{E(r['univ']) + ' ' if alumni.pane_of(r['univ']) != u or u in alumni.GROUP else ''}{E(r['what'])}</b>{_tag(r)} {E(r['text'])}"
                               f"<div class='src'>{_src(r)}</div></li>" for r in xs) + "</ul>")
    return (f"<div class='card adm' style='margin-top:12px'><h4>대학 알아 두기</h4>{body}"
            + (f"<p class='sub' style='margin:6px 0 0'>조사 중: {' · '.join(wait)}</p>" if wait else "") + "</div>")


def table_html(picks=()) -> str:
    """대학 비교 카드의 '대학 정보' 보기: 한 갈래씩 골라 대학끼리 견준다. 관심 대학이 맨 위로 온다."""
    d = load()
    rows = sorted(d["rows"], key=lambda r: pane(r) not in picks)
    first = next((k for k in KINDS if any(r["kind"] == k for r in rows)), "campus")
    trs = "".join(f"<tr data-kind='{r['kind']}' data-name='{E(r['univ'])}'{' class=pick' if pane(r) in picks else ''}><td class='l'><b>{E(r['univ'])}</b></td>"
                  f"<td class='l' style='white-space:normal;min-width:0'><b>{E(r['what'])}</b>{_tag(r)}<br>{E(r['text'])}<div class='na' style='font-size:11.5px'>{_src(r)}</div></td></tr>" for r in rows)
    opts = "".join(f"<option value='{k}'{' selected' if k == first else ''}>{t}</option>" for k, t in KINDS.items())
    return ("<p class='sub' style='margin:2px 0 8px'>대학마다 다른 점을 갈래별로 견줍니다. 출처를 확인한 내용만 싣습니다. 해마다 바뀔 수 있으니 지원 전에 모집요강과 학칙을 다시 확인해 주세요."
            + (f" 마지막으로 고친 날 {E(d['updated'])}." if d.get("updated") else "") + "</p>"
            "<div class='ifilter' style='display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px'>"
            f"<select data-f='kind' aria-label='갈래' style='width:auto;max-width:100%'>{opts}</select>"
            "<input type='search' data-f='name' aria-label='대학 이름' placeholder='대학 이름' style='max-width:170px;font:inherit;font-size:14px;padding:8px 12px;border:1px solid var(--line);border-radius:10px;background:var(--surface);color:var(--ink)'><span class='sub' id='icount' style='align-self:center'></span></div>"
            f"<div style='overflow:auto;max-height:560px'><table class='ucmp uinfo'><tr><th class='l'>대학</th><th class='l'>내용</th></tr>{trs}</table></div>"
            "<script>(function(){const k=document.querySelector('.ifilter [data-f=kind]'),n=document.querySelector('.ifilter [data-f=name]'),rs=[...document.querySelectorAll('.uinfo tr[data-kind]')];"
            "function go(){let c=0;rs.forEach(r=>{const ok=r.dataset.kind===k.value&&r.dataset.name.includes(n.value.trim());r.hidden=!ok;c+=ok;});"
            "const any=rs.some(r=>r.dataset.kind===k.value);document.getElementById('icount').textContent=any?c+'건':'아직 조사 중입니다';}"
            "k.addEventListener('input',go);n.addEventListener('input',go);go();})();</script>")


if __name__ == "__main__":
    got = json.loads(FILE.read_text(encoding="utf-8"))["rows"]
    bad = problems(got)
    print("\n".join(bad) if bad else f"{len(got)}줄 모두 괜찮습니다.")
    sys.exit(bool(bad))
