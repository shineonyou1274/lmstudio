"""대학별 알아 두기: 캠퍼스·분교, 복수전공·다전공, 교직 이수, 계약학과·기업 연계, 자율전공·무전공.

자료는 admissions/univ_info.json 한 곳에만 둔다. 확인한 것만 넣고, 비어 있으면 화면에 '아직 자료 없음'으로 보인다.
  {"updated": "2026-12-25", "rows": [{"univ": "○○대", "kind": "campus", "what": "제목", "text": "설명",
                                      "tag": "분교", "year": "2028", "src": "출처(문서 이름·쪽)", "pane": "○○대"}]}
  꼭 있어야 하는 칸: univ, kind(아래 KINDS의 앞 이름), what, text, src. 나머지는 없어도 된다.
  src: 주소가 여럿이면 ' ; '로 나눈다. univ가 '공통'이면 모든 대학에 두루 해당하는 설명이다.
  "none": {"○○대": ["contract"]} 은 찾아보았으나 확인된 것이 없는 갈래. 아예 자료가 없는 것과 구분해 보인다('없다'고 단정하지 않는다).
  pane: 어느 대학 탭에 보일지. 분교는 이름만으로 본교 탭에 잇지 않으므로(합격선이 다르다) 본교 탭에 함께 보이려면 적는다.
넣은 뒤 확인: python3 univinfo.py   (빠진 칸과 모르는 갈래를 알려 준다)
"""
from __future__ import annotations

import html
import json
import re
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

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
        return _read(FILE, FILE.stat().st_mtime_ns)
    except FileNotFoundError:
        return {"updated": None, "rows": [], "none": {}}


@lru_cache(maxsize=2)
def _read(path, _mtime) -> dict:
    """대학 탭마다 부르므로 파일이 바뀔 때만 다시 읽는다."""
    d = json.loads(path.read_text(encoding="utf-8"))
    d["rows"] = [r for r in d["rows"] if not problems([r])]
    d.setdefault("none", {})
    return d


def pane(r) -> str | None:
    return r.get("pane") or alumni.pane_of(r["univ"])


def _tag(r):
    return f" <span class='pill'>{E(r['tag'])}</span>" if r.get("tag") else ""


def _link(u: str) -> str:
    """출처 주소를 짧은 이름의 링크로. 파일 이름에 한글이 있으면 그 이름을, 아니면 누리집 주소를 보인다."""
    if not re.match(r"https?://", u):
        return E(u)
    p = urlsplit(u)
    last = unquote(p.path.rstrip("/").rsplit("/", 1)[-1])
    name = re.sub(r"\.pdf$", "", last, flags=re.I).replace("_", " ") if re.search("[가-힣]", last) else p.netloc.removeprefix("www.")
    return f"<a href='{E(quote(u, safe=':/?&=%;+,!~@#$()*-._'))}' target='_blank' rel='noopener noreferrer'>{E(name)}</a>"


def _src(r):
    y = str(r.get("year") or "")
    return "출처: " + ", ".join(_link(u.strip()) for u in r["src"].split(" ; ")) + (f" · {E(y)} 기준" if y else "")


def pane_html(u: str) -> str:
    """대학 탭 안의 '알아 두기'. 갈래마다 접어 두고, 확인된 것이 없는 갈래와 자료가 아직 없는 갈래를 나누어 밝힌다."""
    return _card([r for r in load()["rows"] if pane(r) == u], u)


def _card(rows, u) -> str:
    d = load()
    if not rows:
        return ""
    body, none, wait = "", [], []
    for k, t in KINDS.items():
        xs = [r for r in rows if r["kind"] == k]
        if not xs:
            (none if k in d["none"].get(u, ()) else wait).append(t)
            continue
        lis = "".join(f"<li style='margin-top:6px'><b>{E(r['univ']) + ' · ' if r['univ'] != u else ''}{E(r['what'])}</b>{_tag(r)}<br>{E(r['text'])}"
                      f"<div class='src'>{_src(r)}</div></li>" for r in xs)
        body += (f"<details style='margin-top:8px'><summary style='cursor:pointer;font-size:14px'><b>{t}</b> <span class='sub'>{len(xs)}건</span></summary>"
                 f"<ul style='margin:4px 0 0;padding-left:18px;font-size:13.5px'>{lis}</ul></details>")
    tail = [f"찾아보았으나 확인된 것 없음: {' · '.join(none)}"] * bool(none) + [f"아직 자료 없음: {' · '.join(wait)}"] * bool(wait)
    return ("<div class='card adm' style='margin-top:12px'><h4>대학 알아 두기</h4>"
            "<p class='sub' style='margin:2px 0 0'>갈래를 누르면 펼쳐집니다. 해마다 바뀌므로 지원 전에 모집요강과 학칙을 다시 확인해 주세요.</p>" + body
            + "".join(f"<p class='sub' style='margin:6px 0 0'>{x}</p>" for x in tail) + "</div>")


def name_html(name: str, base) -> str:
    """자세한 탭이 없는 대학의 '알아 두기'(분교·탭이 없는 대학). base: 캠퍼스 이름을 학교 이름으로 바꾸는 함수."""
    return _card([r for r in load()["rows"] if base(r["univ"]) == name], name)


def table_html(picks=()) -> str:
    """대학 비교 카드의 '대학 정보' 보기: 한 갈래씩 골라 대학끼리 견준다. 관심 대학이 맨 위로 온다."""
    d = load()
    rows = sorted(d["rows"], key=lambda r: (pane(r) not in picks, r["univ"] != "공통"))
    first = next((k for k in KINDS if any(r["kind"] == k for r in rows)), "campus")
    trs = "".join(f"<tr data-kind='{r['kind']}' data-name='{E(r['univ'])}'{' class=pick' if pane(r) in picks else ''}><td class='l'><b>{E(r['univ'])}</b></td>"
                  f"<td class='l' style='white-space:normal;min-width:0'><b>{E(r['what'])}</b>{_tag(r)}<br>{E(r['text'])}<div class='na' style='font-size:11.5px'>{_src(r)}</div></td></tr>" for r in rows)
    opts = "".join(f"<option value='{k}'{' selected' if k == first else ''}>{t}</option>" for k, t in KINDS.items())
    return ("<p class='sub' style='margin:2px 0 8px'>대학마다 다른 점을 갈래별로 견줍니다. '공통'은 여러 대학에 두루 해당하는 설명입니다. 해마다 바뀔 수 있으니 지원 전에 모집요강과 학칙을 다시 확인해 주세요."
            + (f" 마지막으로 고친 날 {E(d['updated'])}." if d.get("updated") else "") + "</p>"
            "<div class='ifilter' style='display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px'>"
            f"<select data-f='kind' aria-label='갈래' style='width:auto;max-width:100%'>{opts}</select>"
            "<input type='search' data-f='name' aria-label='대학 이름' placeholder='대학 이름' style='max-width:170px;font:inherit;font-size:14px;padding:8px 12px;border:1px solid var(--line);border-radius:10px;background:var(--surface);color:var(--ink)'><span class='sub' id='icount' style='align-self:center'></span></div>"
            f"<div style='overflow:auto;max-height:560px'><table class='ucmp uinfo'><tr><th class='l'>대학</th><th class='l'>내용</th></tr>{trs}</table></div>"
            "<script>(function(){const k=document.querySelector('.ifilter [data-f=kind]'),n=document.querySelector('.ifilter [data-f=name]'),rs=[...document.querySelectorAll('.uinfo tr[data-kind]')];"
            "function go(){let c=0;rs.forEach(r=>{const ok=r.dataset.kind===k.value&&r.dataset.name.includes(n.value.trim());r.hidden=!ok;c+=ok;});"
            "const any=rs.some(r=>r.dataset.kind===k.value);document.getElementById('icount').textContent=any?c+'건':'아직 자료가 없습니다';}"
            "k.addEventListener('input',go);n.addEventListener('input',go);go();})();</script>")


if __name__ == "__main__":
    got = json.loads(FILE.read_text(encoding="utf-8"))["rows"]
    bad = problems(got)
    print("\n".join(bad) if bad else f"{len(got)}줄 모두 괜찮습니다.")
    sys.exit(bool(bad))
